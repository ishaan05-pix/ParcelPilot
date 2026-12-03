from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

import pandas as pd
from pypdf import PdfReader
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.core.config import Settings, settings
from app.data.db import Base, engine
from app.data.models import Account, DatasetMeta, Document, DocumentChunk, Order, Ticket
from app.agent.providers import MistralProvider
from app.retrieval.qdrant_store import QdrantVectorStore
from app.retrieval.service import qdrant_records


def parse_dt(value: object) -> datetime | None:
    if value is None or (isinstance(value, str) and not value.strip()) or value is pd.NaT or str(value) == "NaT" or pd.isna(value):
        return None
    parsed = pd.to_datetime(value)
    if pd.isna(parsed):
        return None
    return parsed.to_pydatetime().replace(tzinfo=None)


def parse_bool(value: object) -> bool | None:
    """Parse a tri-state flag. Blank/unrecognised values are unknown (None), never False.

    The sheets are read with ``fillna("")``, so a missing fault flag arrives as "". Treating that
    as False would turn "carrier fault unknown" into "carrier not at fault" and produce a confident
    "not eligible" answer where the SOP says not to decide.
    """
    if value is None or value is pd.NaT or str(value) == "NaT" or pd.isna(value):
        return None
    if isinstance(value, bool):
        return value
    normalized = str(value).strip().lower()
    if normalized in {"true", "1", "yes", "y"}:
        return True
    if normalized in {"false", "0", "no", "n"}:
        return False
    return None


def _clean(value: object) -> str | None:
    if value is None or value is pd.NaT or str(value) == "NaT" or pd.isna(value):
        return None
    return str(value).strip()


def load_snapshot(workbook: Path) -> str:
    readme = pd.read_excel(workbook, sheet_name="README", header=None)
    for _, row in readme.iterrows():
        if str(row.iloc[0]).strip().lower() == "dataset snapshot":
            return str(row.iloc[1]).strip()
    raise ValueError("README sheet does not contain a Dataset snapshot row")


def validate_workbook(workbook: Path) -> None:
    if not workbook.exists():
        raise FileNotFoundError(f"Dataset workbook not found: {workbook}")
    book = pd.ExcelFile(workbook)
    required_sheets = {"README", "accounts", "orders", "tickets"}
    missing = required_sheets - set(book.sheet_names)
    if missing:
        raise ValueError(f"Workbook missing required sheets: {sorted(missing)}")
    required_columns = {
        "accounts": {"account_id", "account_name", "plan", "status", "contract_file"},
        "orders": {"order_id", "account_id", "status", "booked_at", "shipment_fee_inr"},
        "tickets": {"ticket_id", "account_id", "created_at", "status", "subject", "description"},
    }
    for sheet, columns in required_columns.items():
        actual = set(pd.read_excel(workbook, sheet_name=sheet).columns)
        if columns - actual:
            raise ValueError(f"Sheet {sheet} missing columns: {sorted(columns - actual)}")


def document_metadata(filename: str, account_by_contract: dict[str, str] | None = None) -> dict[str, object]:
    if filename.startswith("01_"):
        return {"document_type": "support_policy", "status": "CURRENT", "effective_date": datetime(2026, 5, 1), "authority_level": 90}
    if filename.startswith("02_"):
        return {"document_type": "support_policy", "status": "DEPRECATED", "effective_date": datetime(2025, 1, 1), "authority_level": 0}
    if filename.startswith("03_"):
        return {"document_type": "cancellation_service_credit_sop", "status": "CURRENT", "effective_date": datetime(2026, 6, 15), "authority_level": 90}
    if filename.startswith("04_"):
        return {"document_type": "product_operations", "status": "CURRENT", "effective_date": datetime(2026, 8, 14), "authority_level": 80}
    if filename.startswith("05_"):
        account_id = (account_by_contract or {}).get(filename)
        if not account_id:
            raise ValueError(f"Agreement {filename} is not referenced by an account")
        return {"document_type": "customer_agreement", "status": "ACTIVE", "effective_date": datetime(2026, 1, 1), "account_id": account_id, "authority_level": 100}
    if filename.startswith("06_"):
        account_id = (account_by_contract or {}).get(filename)
        if not account_id:
            raise ValueError(f"Agreement {filename} is not referenced by an account")
        return {"document_type": "customer_agreement", "status": "ACTIVE", "effective_date": datetime(2026, 3, 1), "account_id": account_id, "authority_level": 100}
    raise ValueError(f"Unrecognised source document: {filename}")


def extract_pdf_text(path: Path) -> str:
    return "\n".join((page.extract_text() or "") for page in PdfReader(str(path)).pages).strip()


def chunk_text(text: str, size: int = 900, overlap: int = 120) -> list[str]:
    words = re.split(r"\s+", text.strip())
    chunks: list[str] = []
    start = 0
    while start < len(words):
        end = min(len(words), start + size)
        chunks.append(" ".join(words[start:end]))
        if end == len(words):
            break
        start = max(end - overlap, start + 1)
    return chunks


EMBED_BATCH_SIZE = 16


def embed_in_batches(embedder: object, texts: list[str], batch_size: int = EMBED_BATCH_SIZE) -> list[list[float]]:
    """Embed in bounded batches so a larger document pack does not exceed the provider's per-request limit."""
    vectors: list[list[float]] = []
    for start in range(0, len(texts), batch_size):
        vectors.extend(embedder.embed(texts[start:start + batch_size]))
    return vectors


def ingest(
    workbook: Path | None = None,
    documents_dir: Path | None = None,
    db: Session | None = None,
    embedder: object | None = None,
    vector_store: QdrantVectorStore | None = None,
) -> str:
    workbook = workbook or settings.dataset_path
    documents_dir = documents_dir or settings.documents_path
    validate_workbook(workbook)
    owned_session = db is None
    if owned_session:
        Base.metadata.create_all(engine)
        db = Session(engine)
    assert db is not None
    try:
        accounts_df = pd.read_excel(workbook, sheet_name="accounts").fillna("")
        orders_df = pd.read_excel(workbook, sheet_name="orders").fillna("")
        tickets_df = pd.read_excel(workbook, sheet_name="tickets").fillna("")
        account_ids = set(accounts_df["account_id"].astype(str))
        if not set(orders_df["account_id"].astype(str)).issubset(account_ids):
            raise ValueError("Orders reference unknown account IDs")
        if not set(tickets_df["account_id"].astype(str)).issubset(account_ids):
            raise ValueError("Tickets reference unknown account IDs")
        account_by_contract = {
            str(row.contract_file): str(row.account_id)
            for _, row in accounts_df.iterrows()
            if str(row.contract_file).strip()
        }
        for model in (DocumentChunk, Document, Order, Ticket, Account, DatasetMeta):
            db.execute(delete(model))
        for _, row in accounts_df.iterrows():
            db.add(Account(
                account_id=str(row.account_id), account_name=str(row.account_name), plan=str(row.plan),
                status=str(row.status), csm=_clean(row.csm) or None, contract_file=_clean(row.contract_file) or None,
                premium_support=parse_bool(row.premium_support) or False, notes=_clean(row.notes),
            ))
        for _, row in orders_df.iterrows():
            db.add(Order(
                order_id=str(row.order_id), account_id=str(row.account_id), carrier=str(row.carrier),
                status=str(row.status), booked_at=parse_dt(row.booked_at),
                pickup_window_start=parse_dt(row.pickup_window_start), pickup_window_end=parse_dt(row.pickup_window_end),
                pickup_actual_at=parse_dt(row.pickup_actual_at), shipment_fee_inr=float(row.shipment_fee_inr),
                carrier_fault=parse_bool(row.carrier_fault), customer_fault=parse_bool(row.customer_fault),
                cancellation_requested_at=parse_dt(row.cancellation_requested_at), notes=_clean(row.notes),
            ))
        for _, row in tickets_df.iterrows():
            db.add(Ticket(
                ticket_id=str(row.ticket_id), account_id=str(row.account_id), created_at=parse_dt(row.created_at),
                status=str(row.status), subject=str(row.subject), description=str(row.description),
                channel=str(row.channel), assigned_to=_clean(row.assigned_to),
                last_customer_message_at=parse_dt(row.last_customer_message_at),
                historical_resolution=_clean(row.historical_resolution),
            ))
        snapshot = settings.snapshot_override or load_snapshot(workbook)
        db.add(DatasetMeta(key="snapshot_time", value=snapshot))
        for path in sorted(documents_dir.glob("*.pdf")):
            meta = document_metadata(path.name, account_by_contract)
            content = extract_pdf_text(path)
            document_id = path.stem.lower()
            doc = Document(document_id=document_id, filename=path.name, content=content, **meta)
            db.add(doc)
            for index, text in enumerate(chunk_text(content)):
                db.add(DocumentChunk(document_id=document_id, chunk_index=index, text=text))
        db.flush()
        embedder = embedder or MistralProvider()
        vector_store = vector_store or QdrantVectorStore()
        documents = list(db.query(Document).all())
        records, texts = qdrant_records(documents)
        vectors = embed_in_batches(embedder, texts)
        vector_store.reset_collection()
        vector_store.upsert(records, vectors)
        db.commit()
        return snapshot
    except Exception:
        db.rollback()
        raise
    finally:
        if owned_session:
            db.close()
