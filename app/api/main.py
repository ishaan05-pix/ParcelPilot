from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.graph import AgentEngine
from app.agent.providers import get_llm_provider
from app.core.config import settings
from app.core.logging import configure_logging
from app.core.security import AuthenticationError, UserContext, get_user_context
from app.data.db import Base, SessionLocal, engine, get_db
from app.data.ingest import ingest
from app.data.models import Account
from app.schemas.actions import ActionCancelRequest, ActionConfirmRequest
from app.schemas.chat import ChatRequest, ChatResponse
from app.services.action_service import cancel_action, confirm_action
from app.services.dashboard_service import build_dashboard
from app.retrieval.qdrant_store import QdrantVectorStore
from app.retrieval.service import QdrantDocumentRetriever


configure_logging()

llm_provider = None
document_retriever = None


def authenticated_user(user_id: str) -> UserContext:
    try:
        return get_user_context(user_id)
    except AuthenticationError as exc:
        raise HTTPException(status_code=401, detail="Authentication required") from exc


def startup() -> None:
    global llm_provider, document_retriever
    settings.validate_production_integrations()
    llm_provider = get_llm_provider()
    document_retriever = QdrantDocumentRetriever(llm_provider, QdrantVectorStore())
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        if db.scalar(select(Account)) is None:
            ingest(db=db)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    startup()
    yield


app = FastAPI(title="ParcelPilot AI Support Agent", version="1.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=list(settings.cors_origins), allow_methods=["*"], allow_headers=["*"])


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/chat", response_model=ChatResponse)
def chat(request: ChatRequest, db: Session = Depends(get_db)) -> ChatResponse:
    user = authenticated_user(request.user_id)
    if llm_provider is None or document_retriever is None:
        raise HTTPException(status_code=503, detail="Production AI integrations are not initialized")
    result = AgentEngine(db, user, llm_provider, document_retriever).handle(request.message)
    return ChatResponse(**result)


@app.get("/api/auth/users")
def users() -> list[dict]:
    return [{"user_id": x.user_id, "account_id": x.account_id, "role": x.role, "display_name": x.display_name} for x in [get_user_context("user-northstar-001"), get_user_context("user-lumenworks-001"), get_user_context("user-beacon-001"), get_user_context("user-support-001")]]


@app.post("/api/actions/{action_id}/confirm")
def confirm(action_id: str, request: ActionConfirmRequest, db: Session = Depends(get_db)) -> dict:
    try:
        result = confirm_action(db, action_id, authenticated_user(request.user_id))
        return {"status": "EXECUTED", "result": result}
    except PermissionError:
        raise HTTPException(status_code=403, detail="Action access denied")
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@app.post("/api/actions/{action_id}/cancel")
def cancel(action_id: str, request: ActionCancelRequest, db: Session = Depends(get_db)) -> dict[str, str]:
    try:
        cancel_action(db, action_id, authenticated_user(request.user_id))
        return {"status": "CANCELLED"}
    except PermissionError:
        raise HTTPException(status_code=403, detail="Action access denied")
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@app.get("/api/internal/dashboard")
def dashboard(user_id: str, db: Session = Depends(get_db)) -> dict:
    if not authenticated_user(user_id).is_internal:
        raise HTTPException(status_code=403, detail="Internal support role required")
    return build_dashboard(db)


# Resolve the frontend from the package location, not from DATASET_PATH, so pointing the
# dataset elsewhere does not silently remove the UI.
frontend_dir = Path(__file__).resolve().parents[2] / "frontend" / "static"
if frontend_dir.exists():
    app.mount("/static", StaticFiles(directory=frontend_dir), name="static")


@app.get("/{path:path}")
def frontend(path: str = ""):
    if path == "api" or path.startswith("api/"):
        raise HTTPException(status_code=404, detail="Not found")
    index = frontend_dir / "index.html"
    if index.exists():
        return FileResponse(index)
    raise HTTPException(status_code=404, detail="Frontend not found")
