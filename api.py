"""
HTTP API for Think9 Brain — query and ingestion endpoints with auth middleware.
"""

import os
from contextlib import asynccontextmanager
from typing import Optional

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from auth import DEMO_USERS, get_user
from config import get_phase
from ingestion import ingest_slack_export, run_ingestion
from monitoring import Metrics
from pipeline import run
from retrieval import VectorStore
from review_queue import ReviewQueue

load_dotenv()

_store = None
_metrics = Metrics()
_review_queue = ReviewQueue()


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _store
    _store, stats = run_ingestion()
    app.state.ingestion_stats = stats
    yield


app = FastAPI(
    title="Think9 Brain API",
    description="Scoped institutional intelligence — demo API",
    version="0.2.0",
    lifespan=lifespan,
)


def get_store() -> VectorStore:
    if _store is None:
        raise HTTPException(status_code=503, detail="Vector store not initialized")
    return _store


def require_user(x_user_id: str = Header(..., alias="X-User-Id")):
    """Auth middleware — maps X-User-Id header to demo user permissions."""
    try:
        return get_user(x_user_id)
    except ValueError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc


class QueryRequest(BaseModel):
    query: str = Field(..., min_length=3)
    brand: Optional[str] = None


class QueryResponse(BaseModel):
    query: str
    brand: Optional[str]
    user: str
    phase: str
    domains: list[str]
    verdict: str
    reason: str
    confidence: float
    draft_answer: str
    citations: list[str]
    sources: list[dict]
    router_method: Optional[str] = None


class IngestRequest(BaseModel):
    slack_path: Optional[str] = Field(None, description="Path to Slack JSON file or export directory")
    reindex: bool = True


class IngestResponse(BaseModel):
    extracted: int
    chunks: int
    index_size: int
    inserted: int
    updated: int
    path: Optional[str] = None


@app.get("/health")
def health():
    phase_name, phase = get_phase()
    store = get_store()
    return {
        "status": "ok",
        "phase": phase_name,
        "index_size": store.count(),
        "demo_users": list(DEMO_USERS),
    }


@app.post("/query", response_model=QueryResponse)
def query_endpoint(body: QueryRequest, user=Depends(require_user)):
    phase_name, _ = get_phase()
    result = run(
        get_store(),
        body.query,
        brand=body.brand,
        user=user,
        phase=phase_name,
        review_queue=_review_queue,
        metrics=_metrics,
    )
    return QueryResponse(
        query=result["query"],
        brand=result.get("brand"),
        user=result["user"],
        phase=result["phase"],
        domains=result["domains"],
        verdict=result["verdict"],
        reason=result["reason"],
        confidence=result["confidence"],
        draft_answer=result["draft_answer"],
        citations=result.get("citations", []),
        sources=[
            {
                "id": s["id"],
                "source": s["source"],
                "domain": s["domain"],
                "brand": s["brand"],
                "outcome": s["outcome"],
                "score": s["score"],
            }
            for s in result["sources"]
        ],
        router_method=result.get("router_method"),
    )


@app.post("/ingest", response_model=IngestResponse)
def ingest_endpoint(body: IngestRequest, user=Depends(require_user)):
    if user["id"] != "corporate_admin":
        raise HTTPException(status_code=403, detail="Only corporate_admin may trigger ingestion")

    global _store
    store = get_store()

    if body.slack_path:
        store, stats = ingest_slack_export(body.slack_path, store=store, reindex=body.reindex)
    else:
        store, stats = run_ingestion(store=store, reindex=body.reindex)

    _store = store
    return IngestResponse(
        extracted=stats.get("extracted", stats.get("chunks", 0)),
        chunks=stats["chunks"],
        index_size=stats["index_size"],
        inserted=stats.get("inserted", 0),
        updated=stats.get("updated", 0),
        path=stats.get("path"),
    )


@app.get("/metrics")
def metrics_endpoint(user=Depends(require_user)):
    if user["id"] != "corporate_admin":
        raise HTTPException(status_code=403, detail="Only corporate_admin may view metrics")
    return _metrics.summary()


@app.get("/review-queue")
def review_queue_endpoint(user=Depends(require_user)):
    if user["id"] != "corporate_admin":
        raise HTTPException(status_code=403, detail="Only corporate_admin may view review queue")
    return {"pending": _review_queue.pending(), "count": _review_queue.count()}
