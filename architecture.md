# Think9 Brain Architecture

Scoped RAG pipeline: filter retrieval by brand/domain, generate answers with
mandatory source citations, escalate when confidence or grounding fails.

**Entry points:** `main.py` (CLI) · `api.py` (FastAPI)

---

## System flow

```mermaid
flowchart TD
    subgraph ingest [ingestion.py]
        SC[connectors/slack.py]
        DE[demo_exports/]
        SC & DE --> EXT[extract → normalize → tag → chunk → index]
    end

    EXT --> VS[(ChromaDB — data/chroma/)]

    Q[Query] --> AUTH[auth.py] --> R[router.py] --> VS
    VS --> GEN[pipeline.py] --> CIT[citations.py] --> GV[grounding.py]
    GV --> V{verdict}
    V --> A[Direct answer]
    V --> RQ[review_queue.py]
```

---

## Ingestion

| Step | Module | Behavior |
|---|---|---|
| Extract | `ingestion.py`, `connectors/slack.py` | Slack JSON/export dir; Drive/email fixtures |
| Normalize | `ingestion.py` | Dedupe by `source_id`, clean whitespace |
| Tag | `ingestion.py` | `brand`, `domain`, `outcome` from metadata or keywords |
| Chunk | `ingestion.py` | 280-char splits; id `{source_id}__c{n}` |
| Index | `retrieval.py` | ChromaDB upsert (idempotent) |

### Slack connector

| Format | Path |
|---|---|
| Demo JSON | `demo_exports/slack_export.json` |
| Export dir | `slack-export/<channel>/YYYY-MM-DD.json` |

---

## Query pipeline

```
auth → route → retrieve → generate → cite check → grounding → answer | escalate
```

| Step | Module | Behavior |
|---|---|---|
| Auth | `auth.py` | Brand/domain ACLs via `X-User-Id` |
| Route | `router.py` | Keyword or Claude domain classifier |
| Retrieve | `retrieval.py` | Embedding search; same-brand first, then cross-brand |
| Generate | `pipeline.py` | Extractive with citations; LLM falls back if uncited |
| Ground | `grounding.py` | Valid `[chunk_id]` required; optional LLM judge |
| Review | `review_queue.py` | In-memory escalation queue |

### Escalation triggers

- Pilot phase (all answers reviewed)
- Legal domain in route
- Confidence < 0.15
- Missing valid citations
- Auth failure or no sources

### Citation format

```
[slack_2025-11-02T10_15_00Z_sourcing-nutriglow__c0|sourcing] claim text...
```

---

## HTTP API

| Method | Path | Auth | Description |
|---|---|---|---|
| `GET` | `/health` | — | Status, index size |
| `POST` | `/query` | `X-User-Id` | Run query |
| `POST` | `/ingest` | `corporate_admin` | Re-index or ingest Slack path |
| `GET` | `/metrics` | `corporate_admin` | Query counters |
| `GET` | `/review-queue` | `corporate_admin` | Pending escalations |

Startup runs `run_ingestion()` to populate ChromaDB.

---

## Rollout phases (`config.py`)

| Phase | Domains | Router | Review | LLM grounding |
|---|---|---|---|---|
| pilot | sourcing | keyword | all escalated | off |
| expand | all four | LLM + fallback | selective | on |

---

## Module map

| File | Role |
|---|---|
| `main.py` | CLI demo + eval flag |
| `api.py` | FastAPI server |
| `ingestion.py` | Ingest pipeline |
| `connectors/slack.py` | Slack export connector |
| `retrieval.py` | Persistent vector store |
| `citations.py` | Citation parse/validate |
| `pipeline.py` | Query orchestration |
| `router.py` | Domain routing |
| `grounding.py` | Grounding verification |
| `auth.py` | Demo user ACLs |
| `config.py` | Phases + domain keywords |
| `eval.py` / `eval_set.json` | Golden-set regression (4 cases) |
| `review_queue.py` | Escalation queue |
| `monitoring.py` | Query metrics |

---

## Chunk schema

```python
{
    "id": "slack_2025-11-02T10_15_00Z_sourcing-nutriglow__c0",
    "source": "slack",
    "source_id": "slack_2025-11-02T10:15:00Z_sourcing-nutriglow",
    "brand": "NutriGlow",
    "domain": "sourcing",
    "outcome": "positive",  # positive | negative | policy
    "text": "...",
    "score": 0.399          # query-time only
}
```

---

## Production gaps

Not implemented: live API connectors, SSO, hybrid search, PII redaction,
Jira/Slack review integration, distributed monitoring, CI eval gate.

Module boundaries above are the intended production seams.
