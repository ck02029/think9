# Think9 Brain Architecture

> **Demo code only.** Every production step exists as a demo module with fake
> exports, a real Slack export connector, persistent ChromaDB embeddings, and
> citation-enforced grounding. See README.md for quickstart and API usage.

---

## System overview

Think9 Brain is a **scoped RAG pipeline** for multi-brand operational knowledge.
It prevents context contamination by filtering retrieval on `brand` and `domain`
metadata, then verifies that every direct answer cites the retrieved sources.

Two entry points share the same pipeline:

- **CLI** — `main.py` for demos and eval
- **HTTP API** — `api.py` (FastAPI) for programmatic access

Both load `.env`, ingest on startup, and call `pipeline.run()`.

---

## Full system (production target)

```mermaid
flowchart TD
    subgraph sources [Data sources]
        SL[Slack API / export]
        DR[Drive API]
        EM[Email API]
    end

    subgraph ingest [Ingestion service]
        E1[Extract]
        E2[Normalize + PII redaction]
        E3[Tag classifier]
        E4[Semantic chunk]
        E5[Embed + upsert]
        E1 --> E2 --> E3 --> E4 --> E5
    end

    sources --> E1
    E5 --> VS[(Vector DB<br/>pgvector / Pinecone)]

    subgraph query [Query path]
        GW[API Gateway + SSO]
        AUTH[Permissions]
        R[Router]
        RET[Retrieve + rerank]
        GEN[Generate + cite]
        GV[Grounding audit]
        V{Verdict}
    end

    Q[User Query + Brand] --> GW --> AUTH --> R --> RET
    RET --> VS
    VS --> X{Same-brand precedent?}
    X -- no --> POL[Cross-brand policy]
    POL --> VS
    X -- yes --> GEN --> GV --> V
    V --> A[Direct Answer]
    V --> RQ[Review Queue → Jira/Slack]
    V --> M[Monitoring → Datadog]
```

---

## Demo system (what this repo runs)

```mermaid
flowchart TD
    subgraph demo_sources [Sources]
        D1[demo_exports/slack_export.json]
        D2[demo_exports/drive_export.json]
        D3[demo_exports/email_export.json]
        D4[Slack export directory]
    end

    subgraph demo_ingest [ingestion.py]
        SC[connectors/slack.py]
        D1 --> SC
        D4 --> SC
        D2 & D3 --> EXT[extract]
        SC --> EXT
        EXT --> NORM[normalize] --> TAG[tag] --> CHK[chunk] --> IDX[index]
    end

    IDX --> VS[VectorStore<br/>retrieval.py<br/>ChromaDB + MiniLM embeddings<br/>data/chroma/]

    subgraph entry [Entry points]
        CLI[main.py]
        API[api.py FastAPI]
    end

    CLI --> PIPE[pipeline.py]
    API --> AUTH_MW[X-User-Id middleware]
    AUTH_MW --> PIPE

    PIPE --> AUTH[auth.py]
    AUTH --> R[router.py]
    R --> VS
    VS --> GEN[generate]
    GEN --> CIT[citations.py]
    CIT --> GV[grounding.py]
    GV --> V{verify}
    V --> OUT[CLI output / JSON response]
    V --> RQ[review_queue.py]
    V --> MET[monitoring.py]
```

---

## Ingestion pipeline

| Step | Module | Demo implementation | Production target |
|---|---|---|---|
| **Extract** | `ingestion.py`, `connectors/slack.py` | Slack JSON file or export dir; Drive/email JSON fixtures | Slack Events API, Drive API, email API |
| **Normalize** | `ingestion.py` | Whitespace clean, dedupe by `source_id` | HTML strip, thread merge, PII redaction |
| **Tag** | `ingestion.py` | Metadata or keyword rules → `brand`, `domain`, `outcome` | Classifier + rules engine |
| **Chunk** | `ingestion.py` | Split at 280 chars; id `{source_id}__c{n}` | Semantic chunking with parent links |
| **Index** | `retrieval.py` | ChromaDB upsert with sentence-transformer embeddings | Managed vector DB at scale |

### Idempotent upsert

Chunk ids are **stable** — derived from `source_id` and chunk index:

```
slack_2025-11-02T10_15_00Z_sourcing-nutriglow__c0
drive_legal_001__c0
```

- `VectorStore.upsert()` replaces existing ids (insert or update)
- `VectorStore.delete_by_source_id()` removes stale chunks before re-index
- `run_ingestion(reindex=True)` clears and re-upserts all demo exports
- `ingest_slack_export(path)` ingests a single Slack source

### Slack connector formats

`connectors/slack.py` handles:

| Format | Example | Notes |
|---|---|---|
| Demo JSON array | `demo_exports/slack_export.json` | Flat list with `channel`, `ts`, `text`, `metadata` |
| Standard export dir | `slack-export/general/2025-01-15.json` | Skips `users.json`, `channels.json`; reads message arrays |

Normalized record shape:

```python
{
    "source": "slack",
    "source_id": "slack_{ts}_{channel}",
    "title": "#channel-name",
    "text": "...",
    "date": "YYYY-MM-DD",
    "metadata": {...}
}
```

---

## Query pipeline

| Step | Module | Demo implementation | Production target |
|---|---|---|---|
| **Auth** | `auth.py` | `X-User-Id` header or `DEMO_USER` env; brand/domain ACLs | SSO + permissions service |
| **Route** | `router.py` | Keyword match or Claude classifier | Fine-tuned router with confidence threshold |
| **Retrieve** | `retrieval.py` | Cosine similarity on embeddings + metadata filters | Hybrid search + reranking |
| **Generate** | `pipeline.py` | Extractive with citations, or Claude (fallback if uncited) | Structured prompts, mandatory citations |
| **Cite check** | `citations.py` | Parse `[chunk_id]` markers; validate against sources | Per-sentence citation audit |
| **Ground** | `grounding.py` | Citation required; optional LLM judge in expand/scale | Hallucination detection + audit trail |
| **Review** | `review_queue.py` | In-memory queue, printed at end / via API | Jira / Linear / Slack workflow |
| **Monitor** | `monitoring.py` | Counters; `/metrics` endpoint | OpenTelemetry → Datadog |
| **Eval** | `eval.py` | 4-case golden set with citation checks | CI regression gate |

### Retrieval strategy

1. Route query → one or more domains (`sourcing`, `legal`, `brand`, `ops`)
2. Search ChromaDB with domain filter
3. Prefer same-brand precedent (`same_brand_only=True`)
4. If empty and `ALLOW_CROSS_BRAND=true`, broaden to cross-brand within domain
5. Filter by user ACLs (`filter_sources`)
6. Dedupe and return top 4 by score

Scores are cosine similarity: `1 - chroma_distance`.

### Escalation rules

A query is escalated to the review queue when **any** of:

| Condition | Source |
|---|---|
| Pilot phase | `config.py` → `require_human_review: true` |
| Legal domain in route | `pipeline.py` → `HIGH_STAKES_DOMAINS` |
| Confidence < 0.15 | Top source similarity score |
| Missing citations | `citations.py` → no valid `[chunk_id]` in draft |
| Auth failure | User cannot access requested brand |
| No sources retrieved | Empty precedent |

---

## Citation system

Module: `citations.py`

### Format

Answers use inline chunk id markers:

```
[chunk_id|domain] claim text
```

Examples:

```
[slack_2025-11-02T10_15_00Z_sourcing-nutriglow__c0|sourcing] NutriGlow negotiated MOQ...
[drive_legal_001__c0|legal] Think9 standard vendor contracts require...
```

### Validation flow

1. `extract_citations(draft)` — regex parse all `[id]` or `[id|domain]` markers
2. `validate_citations(draft, sources)` — check cited ids exist in retrieved sources
3. `verify_grounding()` — fail if zero valid citations
4. LLM path (expand/scale) — LLM judge **and** citation check must both pass

Extractive fallback (`format_cited_answer`) always produces valid citations.
LLM drafts that omit citations fall back to extractive.

---

## HTTP API

Module: `api.py` (FastAPI)

### Lifecycle

1. `load_dotenv()` on import
2. `lifespan` hook runs `run_ingestion()` → populates ChromaDB
3. Shared `VectorStore`, `Metrics`, `ReviewQueue` instances serve all requests

### Endpoints

| Method | Path | Auth | Handler |
|---|---|---|---|
| `GET` | `/health` | None | Phase, index size, demo users |
| `POST` | `/query` | `X-User-Id` | `pipeline.run()` → JSON response |
| `POST` | `/ingest` | `corporate_admin` | `run_ingestion()` or `ingest_slack_export()` |
| `GET` | `/metrics` | `corporate_admin` | `Metrics.summary()` |
| `GET` | `/review-queue` | `corporate_admin` | Pending escalations |

### Auth middleware

`require_user` dependency reads `X-User-Id` header and resolves via `auth.get_user()`.
Unknown users → `401`. Admin-only routes → `403` for non-admin users.

---

## Rollout phases

Configured in `config.py`, selected via `ROLLOUT_PHASE` env var.

| Phase | Domains | Router | Human review | LLM grounding | Auth |
|---|---|---|---|---|---|
| **pilot** | sourcing only | keyword | all answers escalated | off | enforced |
| **expand** | all four | LLM (+ keyword fallback) | legal + low confidence + uncited | on | enforced |
| **scale** | all four | LLM (+ keyword fallback) | selective | on | enforced |

Phase affects: allowed domains, router method, grounding mode, and escalation policy.

---

## Repo mapping

| File | Role |
|---|---|
| [main.py](main.py) | CLI demo: ingestion trace, sample queries, queue, metrics |
| [api.py](api.py) | FastAPI server: query, ingest, health, metrics, review queue |
| [ingestion.py](ingestion.py) | Extract → normalize → tag → chunk → index |
| [connectors/slack.py](connectors/slack.py) | Slack JSON file or export directory connector |
| [retrieval.py](retrieval.py) | `VectorStore` — persistent ChromaDB + embeddings |
| [citations.py](citations.py) | Citation extraction, validation, extractive formatting |
| [pipeline.py](pipeline.py) | Query orchestration: auth → route → retrieve → generate → verify |
| [router.py](router.py) | Domain classifier (keyword or LLM) |
| [grounding.py](grounding.py) | Citation + optional LLM grounding verification |
| [auth.py](auth.py) | Demo users, brand/domain ACLs |
| [review_queue.py](review_queue.py) | In-memory escalation queue |
| [monitoring.py](monitoring.py) | Query metrics (count, escalation rate, avg confidence) |
| [config.py](config.py) | Rollout phase settings |
| [eval.py](eval.py) | Golden-set eval runner |
| [eval_set.json](eval_set.json) | 4 test cases with domain, citation, escalation checks |
| [demo_exports/](demo_exports/) | Fake Slack, Drive, email fixtures |
| [data.py](data.py) | Legacy seed docs (reference only, not used by pipeline) |

---

## Data model

### Chunk document (stored in ChromaDB)

```python
{
    "id": "slack_2025-11-02T10_15_00Z_sourcing-nutriglow__c0",
    "source": "slack",           # slack | drive | email
    "source_id": "slack_2025-11-02T10:15:00Z_sourcing-nutriglow",
    "title": "#sourcing-nutriglow",
    "text": "NutriGlow negotiated packaging MOQ...",
    "date": "2025-11-02",
    "brand": "NutriGlow",
    "domain": "sourcing",        # sourcing | legal | brand | ops
    "outcome": "positive",       # positive | negative | policy
    "chunk_index": 0,
    "score": 0.399               # query-time only
}
```

### Query result

```python
{
    "query": "...",
    "brand": "Verdant",
    "user": "verdant_sourcing",
    "phase": "expand",
    "domains": ["sourcing"],
    "router_method": "keyword_fallback",
    "sources": [...],
    "draft_answer": "Based on precedent:\n[chunk_id|domain] ...",
    "citations": ["chunk_id_1", "chunk_id_2"],
    "verdict": "direct_answer",  # or "escalate"
    "reason": "grounded, sufficient confidence",
    "confidence": 0.399,
    "grounding_method": "citation"
}
```

---

## Demo users

| User ID | Brands | Domains | Permissions |
|---|---|---|---|
| `corporate_admin` | Corporate, Verdant, NutriGlow, PureCraft | all four | query, ingest, metrics, review queue |
| `nutriglow_ops` | NutriGlow | sourcing, brand, ops | query only |
| `verdant_sourcing` | Verdant, NutriGlow, PureCraft | sourcing | query only |

---

## Eval framework

`eval_set.json` — 4 golden queries covering:

| Case | Tests |
|---|---|
| PackRight vendor (Verdant) | Cross-brand sourcing retrieval + citations |
| Liability clause (Corporate) | Legal domain routing + escalation |
| Flavor launch (NutriGlow) | Brand domain + citations |
| Packaging bundling (Corporate) | Multi-domain routing + citations |

Checks per case: `expected_domains`, `min_sources`, `expect_escalate`, `require_citations`.

Run: `python eval.py` — expect **4/4 passed**.

---

## Production gaps (honest assessment)

What this demo has vs what production still needs:

| Area | Demo status | Still needed |
|---|---|---|
| Vector store | ChromaDB on disk, local embeddings | Managed DB, hybrid search, reranking |
| Connectors | Slack export file/dir | Live API sync, Drive, email, webhooks |
| Auth | Header-based demo users | SSO, API keys, audit log per query |
| Grounding | Citation regex + optional LLM | Per-sentence audit, hallucination scoring |
| Review queue | In-memory list | Jira/Linear/Slack integration |
| Monitoring | Counters | Distributed tracing, dashboards, alerting |
| Eval | 4 manual cases | CI pipeline, answer quality scoring, regression gates |
| Security | None | PII redaction, content moderation, rate limits |

The module boundaries in this repo are the intended production seams — swap
implementations without changing the pipeline flow.
