"""Local-only inventory endpoints. Each application owns its registry."""
import json
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, RootModel, ValidationError
from starlette.concurrency import run_in_threadpool

from app.models.inventory import (
    Category, CostProfile, DatasetMetadata, InventorySnapshot, Product, ReturnRecord, SalesCohort,
)
from app.repositories.inventory import InventoryRepository
from app.repositories.registry import Conflict, DatasetStore, Registry
from app.api.errors import ErrorResponse
from app.services.dashboard import PortfolioDashboard, ProductDashboard, Workflow
from app.services.forecast import Forecast, forecast
from app.services.hazards import Fit
from app.services.exit_costs import Charges
from app.services.optimization import Decision, Optimizer, Portfolio
from app.services.analytics import Metrics, describe
from app.services.simulation import PortfolioSimulation, Simulation, SimulationInput, Simulator
from app.services.ingestion import FILES, ImportIssue, parse

MAX_BYTES = 2 * 1024 * 1024


class Upload(RootModel[dict[str, str]]):
    pass


class ImportResult(BaseModel):
    status: Literal["created", "unchanged"]
    metadata: DatasetMetadata
    counts: dict[str, int]


class Summary(BaseModel):
    metadata: DatasetMetadata
    metrics: Metrics


class Page(BaseModel):
    items: list[Product]
    total: int
    page: int
    page_size: int


class Detail(BaseModel):
    product: Product
    latest_snapshot: InventorySnapshot | None
    costs: CostProfile | None
    cohorts: tuple[SalesCohort, ...]
    returns: tuple[ReturnRecord, ...]
    metrics: Metrics


def unique_keys(pairs: list[tuple[str, object]]) -> dict:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate JSON key")
    return result


async def read_upload(request: Request) -> Upload:
    media = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if media != "application/json" or request.headers.get("content-encoding", "identity") != "identity":
        raise HTTPException(415, {"message": "expected uncompressed application/json"})
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > MAX_BYTES:
            raise HTTPException(413, {"message": "maximum request size is 2 MiB"})
        body.extend(chunk)
    try:
        payload = json.loads(body.decode("utf-8"), object_pairs_hook=unique_keys,
                             parse_constant=invalid_constant)
    except (ValueError, RecursionError):
        raise HTTPException(400, {"message": "invalid UTF-8 JSON or duplicate key"}) from None
    try:
        return Upload.model_validate(payload)
    except ValidationError:
        raise HTTPException(422, {"message": "expected a JSON map of filenames to CSV text"}) from None


def invalid_constant(_: str) -> None:
    raise ValueError("non-JSON constant")


BODY = {"requestBody": {"required": True, "content": {"application/json": {"schema": {
    "type": "object", "properties": {name: {"type": "string"} for name in sorted(FILES)},
    "required": sorted(FILES), "additionalProperties": False,
}}}}}


def dataset_router(store: DatasetStore | None = None) -> APIRouter:
    registry = store if store is not None else Registry()
    router = APIRouter(prefix="/api/v1/datasets", tags=["inventory"],
                       responses={status: {"model": ErrorResponse}
                                  for status in (400, 404, 409, 413, 415, 422, 503)})

    def lookup(dataset_id: str) -> InventoryRepository:
        try:
            return registry.get(dataset_id)
        except KeyError:
            raise HTTPException(404, {"message": "unknown dataset"}) from None

    def require_product(repo: InventoryRepository, sku: str) -> Product:
        try:
            return repo.product(sku)
        except KeyError:
            raise HTTPException(404, {"message": "unknown SKU"}) from None

    @router.post("/import", openapi_extra=BODY, responses={201: {"model": ImportResult}})
    async def import_dataset(response: Response, upload: Annotated[Upload, Depends(read_upload)]) -> ImportResult:
        try:
            dataset = await run_in_threadpool(parse, upload.root)
            entry, created = await run_in_threadpool(registry.publish, dataset)
        except ImportIssue as exc:
            raise HTTPException(422, exc.detail) from None
        except Conflict as exc:
            raise HTTPException(409, {"message": str(exc)}) from None
        response.status_code = 201 if created else 200
        return ImportResult(status="created" if created else "unchanged",
                            metadata=entry.repository.metadata, counts=entry.counts)

    @router.get("")
    def datasets() -> list[DatasetMetadata]:
        return [entry.repository.metadata for entry in registry.entries()]

    @router.get("/{dataset_id}/summary")
    def summary(dataset_id: str) -> Summary:
        repo = lookup(dataset_id)
        return Summary(metadata=repo.metadata, metrics=describe(repo))

    @router.get("/{dataset_id}/products")
    def products(dataset_id: str, page: Annotated[int, Query(ge=1)] = 1,
                 page_size: Annotated[int, Query(ge=1, le=100)] = 25,
                 search: str = "", category: Category | None = None,
                 listing_status: Literal["active", "paused", "closed"] | None = None) -> Page:
        needle = search.strip().casefold()
        items = [p for p in lookup(dataset_id).products()
                 if (not category or p.category == category)
                 and (not listing_status or p.listing_status == listing_status)
                 and (needle in p.sku.casefold() or needle in p.name.casefold())]
        start = (page - 1) * page_size
        return Page(items=items[start:start + page_size], total=len(items),
                    page=page, page_size=page_size)

    @router.get("/{dataset_id}/products/{sku}")
    def detail(dataset_id: str, sku: str) -> Detail:
        repo = lookup(dataset_id)
        product = require_product(repo, sku)
        snapshots = repo.snapshots(sku)
        return Detail(product=product, latest_snapshot=snapshots[-1] if snapshots else None,
                      costs=repo.cost(sku), cohorts=repo.cohorts(sku), returns=repo.returns(sku),
                      metrics=describe(repo, sku))

    def project(dataset_id: str, horizon: int, sku: str | None = None) -> Forecast:
        repo = lookup(dataset_id)
        if sku is not None:
            require_product(repo, sku)
        cutoff = repo.metadata.reference_date
        if (date.max - cutoff).days < horizon:
            raise HTTPException(422, {"message": "forecast exceeds supported calendar"})
        return forecast(Fit(repo, cutoff), horizon, sku)

    @router.get("/{dataset_id}/forecast")
    def portfolio_forecast(dataset_id: str, horizon: Annotated[int, Query(ge=1, le=180)] = 90) -> Forecast:
        return project(dataset_id, horizon)

    @router.get("/{dataset_id}/products/{sku}/forecast")
    def product_forecast(dataset_id: str, sku: str,
                         horizon: Annotated[int, Query(ge=1, le=180)] = 90) -> Forecast:
        return project(dataset_id, horizon, sku)

    def optimizer(dataset_id: str, horizon: Annotated[int, Query(ge=1, le=180)] = 90,
                  extra_holding: Annotated[str | None, Query(max_length=32)] = None,
                  disposal: Annotated[str | None, Query(max_length=32)] = None) -> Optimizer:
        repo = lookup(dataset_id)
        if (date.max - repo.metadata.reference_date).days < horizon:
            raise HTTPException(422, {"message": "optimization exceeds supported calendar"})
        try:
            charges = Charges(extra_holding=extra_holding, disposal=disposal)
        except ValidationError as exc:
            field = exc.errors(include_input=False)[0]["loc"][0]
            raise HTTPException(422, {"field": field, "message": "expected nonnegative amount"}) from None
        return Optimizer(repo, horizon, charges)

    @router.get("/{dataset_id}/optimization")
    def portfolio_exit(engine: Annotated[Optimizer, Depends(optimizer)]) -> Portfolio:
        return engine.portfolio()

    @router.get("/{dataset_id}/products/{sku}/optimization")
    def product_exit(sku: str, engine: Annotated[Optimizer, Depends(optimizer)]) -> Decision:
        require_product(engine.repo, sku)
        return engine.decide(sku)

    def simulator(dataset_id: str, inputs: SimulationInput) -> Simulator:
        try:
            return Simulator(lookup(dataset_id), inputs)
        except ValueError as exc:
            raise HTTPException(422, {"message": str(exc)}) from None

    @router.post("/{dataset_id}/simulate")
    def simulate_portfolio(simulation: Annotated[Simulator, Depends(simulator)]) -> PortfolioSimulation:
        return simulation.portfolio()

    @router.post("/{dataset_id}/products/{sku}/simulate")
    def simulate_product(sku: str, simulation: Annotated[Simulator, Depends(simulator)]) -> Simulation:
        require_product(simulation.engine.repo, sku)
        return simulation.run(sku)

    def dashboard_product(engine: Optimizer | Simulator, sku: str) -> ProductDashboard:
        workflow = Workflow(engine)
        require_product(workflow.repo, sku)
        return workflow.product(sku)

    @router.get("/{dataset_id}/dashboard")
    def dashboard(engine: Annotated[Optimizer, Depends(optimizer)]) -> PortfolioDashboard:
        return Workflow(engine).portfolio()

    @router.get("/{dataset_id}/products/{sku}/dashboard")
    def sku_dashboard(sku: str, engine: Annotated[Optimizer, Depends(optimizer)]) -> ProductDashboard:
        return dashboard_product(engine, sku)

    @router.post("/{dataset_id}/dashboard")
    def dashboard_simulation(simulation: Annotated[Simulator, Depends(simulator)]) -> PortfolioDashboard:
        return Workflow(simulation).portfolio()

    @router.post("/{dataset_id}/products/{sku}/dashboard")
    def sku_dashboard_simulation(sku: str, simulation: Annotated[Simulator, Depends(simulator)]) -> ProductDashboard:
        return dashboard_product(simulation, sku)

    return router
