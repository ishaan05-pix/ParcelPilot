from __future__ import annotations

from typing import Any

from qdrant_client import QdrantClient
from qdrant_client.models import Distance, FieldCondition, Filter, MatchAny, MatchValue, PayloadSchemaType, PointStruct, VectorParams

from app.core.config import settings


class QdrantVectorStore:
    def __init__(self, url: str | None = None, api_key: str | None = None, collection_name: str | None = None):
        url = url or settings.qdrant_url
        if not url:
            raise RuntimeError("QDRANT_URL is required")
        self.collection_name = collection_name or settings.qdrant_collection
        if url == ":memory:":
            self.client = QdrantClient(":memory:")
        else:
            self.client = QdrantClient(url=url, api_key=api_key or settings.qdrant_api_key or None)

    def ensure_collection(self, vector_size: int) -> None:
        if not self.client.collection_exists(self.collection_name):
            self.client.create_collection(
                collection_name=self.collection_name,
                vectors_config=VectorParams(size=vector_size, distance=Distance.COSINE),
            )
        for field_name in ("visibility_accounts", "status"):
            self.client.create_payload_index(
                collection_name=self.collection_name,
                field_name=field_name,
                field_schema=PayloadSchemaType.KEYWORD,
            )

    def reset_collection(self) -> None:
        if self.client.collection_exists(self.collection_name):
            self.client.delete_collection(self.collection_name)

    def upsert(self, records: list[dict[str, Any]], vectors: list[list[float]]) -> None:
        if len(records) != len(vectors):
            raise ValueError("Qdrant records and vectors must have equal lengths")
        if not records:
            return
        self.ensure_collection(len(vectors[0]))
        points = [
            PointStruct(id=record["id"], vector=vector, payload=record["payload"])
            for record, vector in zip(records, vectors, strict=True)
        ]
        self.client.upsert(collection_name=self.collection_name, points=points, wait=True)

    def search(self, query_vector: list[float], account_id: str | None, include_historical: bool, limit: int) -> list[dict[str, Any]]:
        allowed_accounts = ["PUBLIC"] + ([account_id] if account_id else [])
        must = [FieldCondition(key="visibility_accounts", match=MatchAny(any=allowed_accounts))]
        must_not = [] if include_historical else [FieldCondition(key="status", match=MatchValue(value="DEPRECATED"))]
        response = self.client.query_points(
            collection_name=self.collection_name,
            query=query_vector,
            query_filter=Filter(must=must, must_not=must_not),
            limit=limit,
            with_payload=True,
        )
        return [
            {"score": point.score, **(point.payload or {})}
            for point in response.points
        ]
