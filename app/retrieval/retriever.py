from __future__ import annotations

from sqlalchemy.orm import Session

from app.retrieval.service import DocumentRetriever


def search_documents(
    db: Session,
    query: str,
    account_id: str | None = None,
    include_historical: bool = False,
    limit: int = 5,
    retriever: DocumentRetriever | None = None,
) -> list[dict]:
    if retriever is None:
        raise RuntimeError("A Qdrant document retriever is required")
    results = retriever.search(query, account_id, include_historical, limit)
    return [
        {
            "document_id": result["document_id"], "filename": result["filename"],
            "document_type": result["document_type"], "status": result["status"],
            "effective_date": result.get("effective_date"), "account_id": result.get("account_id"),
            "authority_level": result["authority_level"],
            "applicability": "account-specific" if result.get("account_id") else "general",
            "citation": f"{result['filename']} ({result['status']}, authority {result['authority_level']})",
            "excerpt": result.get("excerpt", ""), "score": round(float(result.get("score", 0)), 4),
            "chunk_index": result.get("chunk_index"),
        }
        for result in results
    ]
