"""
Ingestion pipeline: extract → normalize → tag → chunk → index.

Supports demo JSON exports and a real Slack export connector with idempotent
upsert into the persistent vector store.
"""

import json
import re
from pathlib import Path

from connectors.slack import SlackExportConnector
from retrieval import VectorStore, _stable_chunk_id

EXPORTS_DIR = Path(__file__).parent / "demo_exports"
CHUNK_SIZE = 280


# ---------------------------------------------------------------------------
# 1. Extract
# ---------------------------------------------------------------------------
def extract_slack(path=None):
    return SlackExportConnector().extract(path)


def extract_drive(path=None):
    path = path or EXPORTS_DIR / "drive_export.json"
    with open(path, encoding="utf-8") as f:
        rows = json.load(f)
    return [
        {
            "source": "drive",
            "source_id": row["file_id"],
            "title": row["name"],
            "text": row["text"],
            "date": row["modified"][:10],
            "metadata": row.get("metadata", {}),
        }
        for row in rows
    ]


def extract_email(path=None):
    path = path or EXPORTS_DIR / "email_export.json"
    with open(path, encoding="utf-8") as f:
        rows = json.load(f)
    return [
        {
            "source": "email",
            "source_id": row["message_id"],
            "title": row["subject"],
            "text": row["body"],
            "date": row["date"][:10],
            "metadata": row.get("metadata", {}),
        }
        for row in rows
    ]


def extract_all(slack_path=None):
    return extract_slack(slack_path) + extract_drive() + extract_email()


# ---------------------------------------------------------------------------
# 2. Normalize
# ---------------------------------------------------------------------------
def normalize(raw_docs):
    seen = set()
    normalized = []
    for doc in raw_docs:
        sid = doc["source_id"]
        if sid in seen:
            continue
        seen.add(sid)
        text = re.sub(r"\s+", " ", doc["text"]).strip()
        if text:
            normalized.append({**doc, "text": text})
    return normalized


# ---------------------------------------------------------------------------
# 3. Tag — stable ids derived from source_id for idempotent upsert
# ---------------------------------------------------------------------------
DOMAIN_KEYWORDS = {
    "sourcing": ["vendor", "supplier", "moq", "packaging", "quote", "lead time", "packright"],
    "legal": ["contract", "liability", "clause", "compliance", "legal", "dispute", "exclusivity"],
    "brand": ["sku", "flavor", "launch", "campaign", "repeat purchase", "discontinu", "survey"],
    "ops": ["customs", "delay", "process", "meeting", "sync", "bundl"],
}


def _infer_domain(text):
    t = text.lower()
    scores = {d: sum(1 for kw in kws if kw in t) for d, kws in DOMAIN_KEYWORDS.items()}
    best = max(scores, key=scores.get)
    return best if scores[best] > 0 else "ops"


def _infer_outcome(text):
    t = text.lower()
    if any(w in t for w in ["discontinu", "delay", "cracked", "halted", "negative", "8%"]):
        return "negative"
    if any(w in t for w in ["reliable", "success", "34%", "positive", "save 12"]):
        return "positive"
    return "policy"


def tag(docs):
    tagged = []
    for doc in docs:
        meta = doc.get("metadata") or {}
        tagged.append({
            "id": _stable_chunk_id(doc["source_id"], 0),
            "source": doc["source"],
            "source_id": doc["source_id"],
            "title": doc["title"],
            "text": doc["text"],
            "date": doc["date"],
            "brand": meta.get("brand", "Corporate"),
            "domain": meta.get("domain") or _infer_domain(doc["text"]),
            "outcome": meta.get("outcome") or _infer_outcome(doc["text"]),
        })
    return tagged


# ---------------------------------------------------------------------------
# 4. Chunk
# ---------------------------------------------------------------------------
def chunk(docs, chunk_size=CHUNK_SIZE):
    chunks = []
    for doc in docs:
        text = doc["text"]
        if len(text) <= chunk_size:
            chunks.append({**doc, "chunk_index": 0})
            continue
        parts = [text[i : i + chunk_size] for i in range(0, len(text), chunk_size)]
        for idx, part in enumerate(parts):
            chunks.append({
                **doc,
                "id": _stable_chunk_id(doc["source_id"], idx),
                "text": part,
                "chunk_index": idx,
            })
    return chunks


# ---------------------------------------------------------------------------
# 5. Index — idempotent upsert into persistent vector store
# ---------------------------------------------------------------------------
def index_chunks(chunks, store=None):
    store = store or VectorStore()
    stats = store.upsert(chunks)
    return store, stats


def run_ingestion(store=None, slack_path=None, reindex=False):
    """Run extract → normalize → tag → chunk → index. Idempotent by source_id."""
    store = store or VectorStore()
    raw = extract_all(slack_path=slack_path)
    normalized = normalize(raw)
    tagged = tag(normalized)
    chunks = chunk(tagged)

    if reindex:
        for doc in tagged:
            store.delete_by_source_id(doc["source_id"])

    store, upsert_stats = index_chunks(chunks, store)
    return store, {
        "extracted": len(raw),
        "normalized": len(normalized),
        "tagged": len(tagged),
        "chunks": len(chunks),
        "index_size": store.count(),
        **upsert_stats,
    }


def ingest_slack_export(path, store=None, reindex=True):
    """Ingest a single Slack export path (file or directory)."""
    store = store or VectorStore()
    raw = extract_slack(path)
    normalized = normalize(raw)
    tagged = tag(normalized)
    chunks = chunk(tagged)

    if reindex:
        for doc in tagged:
            store.delete_by_source_id(doc["source_id"])

    store, upsert_stats = index_chunks(chunks, store)
    return store, {
        "source": "slack",
        "path": str(path),
        "extracted": len(raw),
        "chunks": len(chunks),
        "index_size": store.count(),
        **upsert_stats,
    }
