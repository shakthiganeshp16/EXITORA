"""Keep legacy detail fields while providing one safe error envelope."""
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException

from app.repositories.registry import StorageUnavailable


class ErrorResponse(BaseModel):
    code: str
    detail: dict | list


def failure(status: int, detail: dict | list, headers=None) -> JSONResponse:
    codes = {400: "invalid_request", 404: "not_found", 409: "conflict",
             413: "too_large", 415: "unsupported_media", 422: "validation_error",
             503: "storage_unavailable"}
    body = ErrorResponse(code=codes.get(status, "http_error"), detail=detail)
    return JSONResponse(body.model_dump(mode="json"), status_code=status, headers=headers)


def install_errors(api: FastAPI) -> None:
    @api.exception_handler(HTTPException)
    async def http_error(_: Request, exc: HTTPException):
        detail = exc.detail if isinstance(exc.detail, dict) else {"message": str(exc.detail)}
        return failure(exc.status_code, detail, exc.headers)

    @api.exception_handler(RequestValidationError)
    async def invalid(_: Request, exc: RequestValidationError):
        return failure(422, [{k: e[k] for k in ("loc", "msg", "type")} for e in exc.errors()])

    @api.exception_handler(StorageUnavailable)
    async def unavailable(_: Request, exc: StorageUnavailable):
        return failure(503, {"message": "Dataset storage unavailable"})
