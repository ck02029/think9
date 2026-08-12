# Think9 Brain — Scoped Institutional Intelligence

[![Python Version](https://img.shields.io/badge/python-3.9%2B-blue)](https://www.python.org/)
[![Status](https://img.shields.io/badge/status-Demo%20only-orange)](#demo-vs-production)

> **This repo is demo code only.** It implements the *shape* of a production
> system — ingestion pipeline, persistent vector store, router, citation
> grounding, auth, review queue, monitoring, eval, and HTTP API — using fake
> exports and local ChromaDB. The Slack connector reads real export formats;
> Drive and email remain JSON fixtures.

A domain-scoped retrieval pipeline that answers cross-brand operational
queries without context contamination. Every direct answer cites source chunk ids.

---

## Demo vs Production

| | This repo (demo) | Production target |
|---|---|---|
| **Data** | JSON fixtures + Slack export connector | Slack Events API, Drive API, email API, vendor portals |
| **Ingestion** | 5-step pipeline, idempotent upsert by `source_id` | Managed ingest + PII redaction + chunking at scale |
| **Vector store** | ChromaDB + `all-MiniLM-L6-v2` on disk (`data/chroma/`) | pgvector, Pinecone, or managed Chroma at scale |
| **Router** | Keyword or Claude (`router.py`) | Fine-tuned LLM classifier |
| **Grounding** | Citation-required + optional LLM judge | LLM-as-judge + per-sentence citation audit |
| **Auth** | `X-User-Id` header / `DEMO_USER` env (`auth.py`) | SSO + permissions service |
| **API** | FastAPI (`api.py`) | Gateway + rate limits + audit logs |
| **Review queue** | In-memory list (`review_queue.py`) | Jira / Linear / Slack approval |
| **Monitoring** | Console + `/metrics` endpoint | Datadog / Grafana / audit logs |
| **Eval** | `eval_set.json` + `eval.py` (4 golden cases) | CI golden-set regression |

---

## Architecture

```mermaid
flowchart TD
    subgraph ingest [Ingestion]
        SC[connectors/slack.py] --> E1[Extract]
        DE[demo_exports/] --> E1
        E1 --> E2[Normalize] --> E3[Tag] --> E4[Chunk] --> E5[Index]
    end
    E5 --> VS[(ChromaDB<br/>data/chroma/)]

    subgraph entry [Entry points]
        CLI[main.py]
        API[api.py]
    end

    CLI --> Q[Query]
    API --> Q
    Q --> AUTH[Auth] --> R[Router] --> VS
    VS --> G[Generate] --> CIT[citations.py] --> GV[Grounding] --> V{Verdict}
    V --> Answer[Direct Answer]
    V --> RQ[Review Queue]
    V --> M[Monitoring]
```

See [architecture.md](architecture.md) for module-level detail, API spec, and rollout phases.

---

## Project Layout

```
├── demo_exports/          # Fake Slack, Drive, email exports
│   ├── slack_export.json
│   ├── drive_export.json
│   └── email_export.json
├── connectors/            # Source connectors
│   └── slack.py           # Slack JSON file or export directory
├── data/chroma/           # Persistent vector index (gitignored)
├── ingestion.py           # extract → normalize → tag → chunk → index
├── retrieval.py           # VectorStore (ChromaDB + embeddings)
├── citations.py           # Citation extraction and validation
├── router.py              # Keyword / LLM domain router
├── grounding.py           # Citation + LLM grounding check
├── auth.py                # Demo role-based access
├── review_queue.py        # In-memory escalation queue
├── monitoring.py          # Query metrics
├── pipeline.py            # Query orchestration
├── api.py                 # FastAPI HTTP server
├── config.py              # Rollout phases: pilot → expand → scale
├── eval.py                # Golden-set eval runner
├── eval_set.json          # Eval test cases
├── main.py                # CLI demo entry point
├── data.py                # Legacy seed docs (reference only)
├── requirements.txt
├── .env.example
└── architecture.md
```

---

## Quickstart

### Install

```bash
python3 -m venv venv
# Windows
.\venv\Scripts\Activate.ps1
# macOS / Linux
source venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
```

First run downloads the embedding model (`all-MiniLM-L6-v2`, ~90 MB) to the
HuggingFace cache. The vector index persists in `data/chroma/` across runs.

### Run demo (CLI)

```bash
# Full demo: ingestion trace + sample queries + review queue + metrics
python main.py

# Golden-set regression (4/4 expected)
python main.py --eval
# or
python eval.py
```

### Run API

```bash
python -m uvicorn api:app --reload --host 127.0.0.1 --port 8000
```

All authenticated endpoints require the `X-User-Id` header (see demo users below).

```bash
# Health check (no auth)
curl http://127.0.0.1:8000/health

# Query
curl -X POST http://127.0.0.1:8000/query \
  -H "Content-Type: application/json" \
  -H "X-User-Id: verdant_sourcing" \
  -d '{"query": "Should we sign PackRight Ltd as a packaging vendor?", "brand": "Verdant"}'

# Re-ingest demo exports (corporate_admin only)
curl -X POST http://127.0.0.1:8000/ingest \
  -H "Content-Type: application/json" \
  -H "X-User-Id: corporate_admin" \
  -d '{"reindex": true}'

# Ingest a Slack export file or directory
curl -X POST http://127.0.0.1:8000/ingest \
  -H "Content-Type: application/json" \
  -H "X-User-Id: corporate_admin" \
  -d '{"slack_path": "demo_exports/slack_export.json", "reindex": true}'
```

PowerShell equivalent:

```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:8000/query" -Method POST `
  -Headers @{"X-User-Id"="verdant_sourcing"; "Content-Type"="application/json"} `
  -Body '{"query":"Should we sign PackRight Ltd?","brand":"Verdant"}'
```

### Environment

| Variable | Default | Purpose |
|---|---|---|
| `ROLLOUT_PHASE` | `expand` | `pilot`, `expand`, or `scale` — see rollout phases below |
| `DEMO_USER` | `corporate_admin` | Default user for CLI runs — see `auth.py` |
| `ALLOW_CROSS_BRAND` | `true` | Include cross-brand results when no same-brand precedent |
| `VECTOR_STORE_PATH` | `data/chroma` | Persistent ChromaDB directory |
| `EMBEDDING_MODEL` | `all-MiniLM-L6-v2` | sentence-transformers model for embeddings |
| `ANTHROPIC_API_KEY` | — | Optional: LLM generation, router, grounding judge |
| `API_HOST` | `0.0.0.0` | API bind host |
| `API_PORT` | `8000` | API bind port |

---

## Ingestion pipeline

Implemented in `ingestion.py`. Runs automatically on startup (`main.py`, `api.py`).

| Step | What it does (demo) | Production equivalent |
|---|---|---|
| **Extract** | Slack via `connectors/slack.py` (JSON file or export dir); Drive/email from `demo_exports/` | Slack Events API, Drive API, Gmail/M365 API |
| **Normalize** | Clean whitespace, dedupe by `source_id` | HTML strip, thread merge, PII redaction |
| **Tag** | Assign `brand`, `domain`, `outcome` from metadata or keyword rules | Classifier + rules engine on ingest |
| **Chunk** | Split docs longer than 280 chars; stable id `{source_id}__c{n}` | Semantic chunking with parent doc links |
| **Index** | `VectorStore.upsert()` — ChromaDB on disk, idempotent by chunk id | Embed + upsert to pgvector / Pinecone |

### Slack export connector

`connectors/slack.py` supports two formats:

1. **Demo JSON** — flat array in `demo_exports/slack_export.json`
2. **Standard Slack export** — directory with channel folders and daily JSON files

```python
from ingestion import ingest_slack_export

store, stats = ingest_slack_export("path/to/slack-export/", reindex=True)
# stats: extracted, chunks, index_size, inserted, updated
```

Re-ingesting the same `source_id` replaces existing chunks (idempotent upsert).

---

## Query pipeline

Implemented across `pipeline.py`, `router.py`, `grounding.py`, `citations.py`, `auth.py`.

```
auth → route → retrieve → generate → cite check → grounding verify → review queue / answer
```

| Step | Module | Demo behavior |
|---|---|---|
| **Auth** | `auth.py` | Filter by user allowed brands/domains |
| **Route** | `router.py` | Keyword match, or Claude if `router=llm` in phase |
| **Retrieve** | `retrieval.py` | Embedding similarity + metadata filters; same-brand first |
| **Generate** | `pipeline.py` | Extractive with citations, or Claude (falls back if uncited) |
| **Cite** | `citations.py` | Require `[chunk_id]` markers referencing retrieved sources |
| **Ground** | `grounding.py` | Citation validation + optional LLM judge |
| **Review** | `review_queue.py` | Escalated answers queued in memory |
| **Monitor** | `monitoring.py` | Escalation rate, avg confidence |

### Citation format

Direct answers must cite sources using chunk ids:

```
Based on precedent:
[slack_2025-11-02T10_15_00Z_sourcing-nutriglow__c0|sourcing] NutriGlow negotiated packaging MOQ...
[slack_2025-10-18T14_22_00Z_sourcing-purecraft__c0|sourcing] PureCraft PackRight shipment had 8% cracked glass...
```

Grounding fails if no valid `[chunk_id]` from the retrieved sources appears in the draft.

---

## HTTP API

| Method | Path | Auth | Description |
|---|---|---|---|
| `GET` | `/health` | — | Status, phase, index size, demo users |
| `POST` | `/query` | `X-User-Id` | Run scoped RAG query |
| `POST` | `/ingest` | `corporate_admin` | Re-index demo exports or ingest Slack path |
| `GET` | `/metrics` | `corporate_admin` | Query metrics summary |
| `GET` | `/review-queue` | `corporate_admin` | Pending escalations |

### POST /query

```json
{
  "query": "Should we sign PackRight Ltd as a packaging vendor?",
  "brand": "Verdant"
}
```

Response includes `verdict`, `draft_answer`, `citations`, `sources`, and `confidence`.

Escalation triggers: legal domain, low confidence (< 0.15), missing citations, pilot phase.

---

## Rollout phases

Set `ROLLOUT_PHASE` in `.env`. Configured in `config.py`.

| Phase | When to use | Domains | Router | Review policy |
|---|---|---|---|---|
| **pilot** | First internal test | sourcing only | keyword | **All answers escalated** |
| **expand** | Broader test (default) | all four | LLM + fallback | legal + low confidence + uncited |
| **scale** | Full demo stack | all four | LLM + fallback | selective + monitoring + eval |

```bash
ROLLOUT_PHASE=pilot python main.py
python main.py                              # expand (default)
ROLLOUT_PHASE=scale python main.py --eval
```

---

## Demo users (auth)

| User | Brands | Domains | API access |
|---|---|---|---|
| `corporate_admin` | All | All | Full (ingest, metrics, review queue) |
| `nutriglow_ops` | NutriGlow | sourcing, brand, ops | Query only |
| `verdant_sourcing` | Verdant, NutriGlow, PureCraft | sourcing | Query only |

```bash
DEMO_USER=nutriglow_ops python main.py
```

---

## Eval set

`eval_set.json` defines golden queries. `eval.py` checks domains, source count,
escalation, and citation validity on direct answers.

```bash
python eval.py
# Eval [expand]: 4/4 passed
```

| Check | What it validates |
|---|---|
| `expected_domains` | Router picks at least one expected domain |
| `min_sources` | Retrieval returns enough precedent |
| `expect_escalate` | Legal/high-risk queries go to review |
| `require_citations` | Direct answers cite valid source chunk ids |

Use this as the template for a production CI eval pipeline.

---

## What's still missing (production)

Even after the recent upgrades, this remains a demo:

- No live Slack/Drive/email API connectors (Slack export file/dir only)
- No SSO, API keys, or audit logging
- No hybrid search or reranking
- Review queue doesn't integrate with Jira/Linear/Slack
- Eval set is tiny (4 cases) and not wired to CI
- No PII redaction or content moderation

See [architecture.md](architecture.md) for the full production target and module map.

---

## Production roadmap

| Demo module | Production replacement |
|---|---|
| `connectors/slack.py` | Slack Events API + incremental sync |
| `demo_exports/` | Drive API, email API, vendor portals |
| `ingestion.py` | Managed ingest service with PII redaction |
| `VectorStore` | pgvector / Pinecone with hybrid search |
| `citations.py` | Per-sentence citation audit in CI |
| `router.py` | Fine-tuned classifier with confidence threshold |
| `grounding.py` | LLM judge + hallucination detection |
| `auth.py` | SSO (Okta/Google) + brand/domain ACLs |
| `api.py` | API gateway, rate limits, structured audit logs |
| `review_queue.py` | Jira/Linear ticket or Slack approval bot |
| `monitoring.py` | OpenTelemetry → Datadog |
| `eval.py` | CI job on every deploy; block if pass rate drops |

### Suggested real-world rollout

1. **Pilot** — Slack export for one brand, sourcing domain only, human reviews every answer
2. **Expand** — add Drive + email, all domains, LLM router, citation grounding
3. **Scale** — live connectors, SSO auth, review queue integration, eval in CI

---

## Summary

**Demo:** `python main.py` or `uvicorn api:app` runs the full pipeline on fake
exports with persistent embeddings, citation-enforced answers, and role-based auth.

**Production:** same step boundaries, real connectors and infra at each layer.
This repo shows *where* each piece goes — not a deployable system.
