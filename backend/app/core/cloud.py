"""Trust authorizer context only on the API Gateway HTTP API v2 integration."""
from collections.abc import Callable
from typing import Protocol
from urllib.parse import urlsplit

import boto3
from botocore.exceptions import BotoCoreError, ClientError
from fastapi import HTTPException, Request

from app.core.config import Settings
from app.repositories.dynamo import DynamoStore
from app.repositories.registry import DatasetStore, StorageUnavailable
from app.repositories.sources import S3Sources


class CloudFactory(Protocol):
    def __call__(self, settings: Settings, seller: str) -> DatasetStore: ...


def cloud_store(settings: Settings, seller: str) -> DatasetStore:
    try:
        session = boto3.Session(region_name="ap-south-1")
        table = session.resource("dynamodb").Table(settings.table_name)
        archive = S3Sources(session.client("s3"), settings.bucket_name)
        return DynamoStore(table, seller, archive)
    except (BotoCoreError, ClientError) as exc:
        raise StorageUnavailable() from exc


def resolver(settings: Settings, factory: CloudFactory) -> Callable[[Request], DatasetStore]:
    required = (settings.table_name, settings.bucket_name, settings.jwt_client, settings.jwt_issuer)
    if settings.app_env != "production" or not all(v and v.strip() for v in required):
        raise ValueError("AWS mode requires production, table, bucket, issuer and client")
    for origin in settings.allowed_origins:
        parts = urlsplit(origin)
        if (parts.scheme != "https" or not parts.hostname or parts.username or "*" in origin
                or origin != f"https://{parts.netloc}"):
            raise ValueError("AWS CORS requires exact HTTPS origins")

    def resolve(request: Request) -> DatasetStore:
        event = request.scope.get("aws.event", {})
        claims = event
        for key in ("requestContext", "authorizer", "jwt", "claims"):
            if not isinstance(claims, dict):
                raise HTTPException(401, {"message": "Gateway authentication required"})
            claims = claims.get(key)
        if event.get("version") != "2.0" or not isinstance(claims, dict):
            raise HTTPException(401, {"message": "Gateway authentication required"})
        seller = claims.get("sub")
        if (not isinstance(seller, str) or not seller.strip()
                or claims.get("iss") != settings.jwt_issuer
                or claims.get("token_use") != "access"
                or claims.get("client_id") != settings.jwt_client):
            raise HTTPException(403, {"message": "Invalid seller claims"})
        return factory(settings, seller)

    return resolve
