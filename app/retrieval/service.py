from __future__ import annotations

import hashlib
from typing import Any, Protocol

from app.data.models import Document
from app.retrieval.qdrant_store import QdrantVectorStore


class EmbeddingProvider(Protocol):
    def embed(self, inputs: list[str]) -> list[list[float]]:
        ...


class DocumentRetriever(Protocol):
    def search(self, query: str, account_id: str | None, include_historical: bool, limit: int) -> list[dict[str, Any]]:
        ...


class QdrantDocumentRetriever:
    def __init__(self, embedder: EmbeddingProvider, vector_store: QdrantVectorStore):
        self.embedder = embedder
        self.vector_store = vector_store

    def search(self, query: str, account_id: str | None, include_historical: bool, limit: int) -> list[dict[str, Any]]:
        vector = self.embedder.embed([query])[0]
        return self.vector_store.search(vector, account_id, include_historical, limit)


def qdrant_records(documents: list[Document]) -> tuple[list[dict[str, Any]], list[str]]:
    records: list[dict[str, Any]] = []
    texts: list[str] = []
    for document in documents:
        visibility = [document.account_id] if document.account_id else ["PUBLIC"]
        for chunk in document.chunks:
            digest = hashlib.sha256(f"{document.document_id}:{chunk.chunk_index}".encode()).hexdigest()
            point_id = int(digest[:15], 16)
            records.append({
                "id": point_id,
                "payload": {
                    "document_id": document.document_id,
                    "filename": document.filename,
                    "document_type": document.document_type,
                    "status": document.status,
                    "effective_date": document.effective_date.isoformat() if document.effective_date else None,
                    "account_id": document.account_id,
                    "authority_level": document.authority_level,
                    "visibility_accounts": visibility,
                    "chunk_index": chunk.chunk_index,
                    "excerpt": chunk.text[:1200],
                },
            })
            texts.append(chunk.text)
    return records, texts
