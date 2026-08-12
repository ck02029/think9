# Think9 Brain — Scoped Institutional Intelligence

[![Python Version](https://img.shields.io/badge/python-3.9%2B-blue)](https://www.python.org/)
[![Status](https://img.shields.io/badge/status-Demo%20only-orange)](#demo-vs-production)

Demo RAG pipeline for multi-brand operational queries. Ingests Slack/Drive/email
exports, indexes into persistent ChromaDB embeddings, and returns citation-backed
answers via CLI or FastAPI.

See [architecture.md](architecture.md) for module detail and API spec.

---

## Quickstart

```bash
python -m venv venv
.\venv\Scripts\Activate.ps1          # Windows
pip install -r requirements.txt
cp .env.example .env

python main.py                       # CLI demo
python eval.py                       # regression (4/4 expected)
python -m uvicorn api:app --reload   # API on :8000
```

First run downloads the embedding model (~90 MB). Index persists in `data/chroma/`.

### API

All endpoints except `/health` require `X-User-Id` header.

```bash
curl http://127.0.0.1:8000/health

curl -X POST http://127.0.0.1:8000/query \
  -H "Content-Type: application/json" \
  -H "X-User-Id: verdant_sourcing" \
  -d '{"query": "Should we sign PackRight Ltd?", "brand": "Verdant"}'
```

---

## Project layout

```
├── demo_exports/       # Slack, Drive, email fixtures
├── connectors/slack.py # Slack JSON file or export directory
├── data/chroma/        # Persistent vector index (gitignored)
├── ingestion.py        # extract → normalize → tag → chunk → index
├── retrieval.py        # ChromaDB + embeddings
├── citations.py        # Citation validation
├── pipeline.py         # Query orchestration
├── api.py              # FastAPI server
├── main.py             # CLI demo
├── eval.py             # Golden-set regression
└── config.py           # Phases + domain keywords
```

---

## Environment

| Variable | Default | Purpose |
|---|---|---|
| `ROLLOUT_PHASE` | `expand` | `pilot` or `expand` |
| `DEMO_USER` | `corporate_admin` | Default CLI user |
| `ALLOW_CROSS_BRAND` | `true` | Cross-brand retrieval when no same-brand precedent |
| `VECTOR_STORE_PATH` | `data/chroma` | ChromaDB directory |
| `EMBEDDING_MODEL` | `all-MiniLM-L6-v2` | Embedding model |
| `ANTHROPIC_API_KEY` | — | Optional LLM router/generation/grounding |

---

## Demo users

| User | Brands | Domains |
|---|---|---|
| `corporate_admin` | All | All (+ ingest/metrics API) |
| `nutriglow_ops` | NutriGlow | sourcing, brand, ops |
| `verdant_sourcing` | Verdant, NutriGlow, PureCraft | sourcing |

---

## Demo vs production

| Layer | Demo | Production |
|---|---|---|
| Data | JSON fixtures + Slack export dir | Live API connectors |
| Index | ChromaDB + MiniLM on disk | Managed vector DB + hybrid search |
| Grounding | Citation-required | Per-sentence audit |
| Auth | `X-User-Id` header | SSO + ACL service |
| Review | In-memory queue | Jira / Slack workflow |

---

## Rollout phases

| Phase | Domains | Review policy |
|---|---|---|
| **pilot** | sourcing only | All answers escalated |
| **expand** | all four | Legal + low confidence + missing citations |

```bash
ROLLOUT_PHASE=pilot python main.py
```
