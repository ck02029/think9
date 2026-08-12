"""
Scoped RAG pipeline with citation-enforced answers.

Flow: auth → route → retrieve → generate → grounding verify → review queue
"""

import os

from auth import can_access_brand, filter_domains, filter_sources, get_user
from citations import format_cited_answer, validate_citations
from config import get_phase
from grounding import verify_grounding
from monitoring import Metrics
from review_queue import ReviewQueue
from router import route

HIGH_STAKES_DOMAINS = {"legal"}
CONFIDENCE_THRESHOLD = 0.15


def _allow_cross_brand(query, brand):
    if os.environ.get("ALLOW_CROSS_BRAND", "").lower() in ("1", "true", "yes"):
        return True
    import sys

    if not sys.stdin.isatty():
        return True
    try:
        resp = input(
            f"No {brand}-specific precedent found for '{query}'. "
            f"Include cross-brand results? [y/N]: "
        ).strip().lower()
    except Exception:
        resp = "n"
    return resp in ("y", "yes")


def retrieve(store, query, brand, domains, user):
    per_domain_k = max(2, 4 // len(domains))

    if brand:
        sources = store.query(
            query, domains=domains, brand=brand, same_brand_only=True,
            top_k=per_domain_k * len(domains),
        )
        if not sources and _allow_cross_brand(query, brand):
            sources = store.query(query, domains=domains, brand=brand, top_k=per_domain_k * len(domains))
    else:
        sources = store.query(query, domains=domains, top_k=per_domain_k * len(domains))

    if user:
        sources = filter_sources(sources, user)

    seen = {}
    for s in sources:
        if s["id"] not in seen or s["score"] > seen[s["id"]]["score"]:
            seen[s["id"]] = s
    return sorted(seen.values(), key=lambda x: x["score"], reverse=True)[:4]


def _extractive_draft(query, sources):
    return format_cited_answer(sources)


def _llm_draft(query, sources):
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        return _extractive_draft(query, sources)

    try:
        import anthropic

        client = anthropic.Anthropic(api_key=api_key)
        context = "\n\n".join(
            f"[{s['id']} | {s['domain']} | {s['brand']} | outcome: {s['outcome']}] "
            f"{s['title']}: {s['text']}"
            for s in sources
        )
        prompt = (
            "Answer the internal question using ONLY the context below.\n"
            "REQUIRED: cite every claim with source ids in [chunk_id] format.\n"
            "Do not invent facts. Be concise.\n\n"
            f"Context:\n{context}\n\nQuestion: {query}"
        )
        resp = client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=400,
            messages=[{"role": "user", "content": prompt}],
        )
        draft = resp.content[0].text
        valid, _, _ = validate_citations(draft, sources)
        if not valid:
            return _extractive_draft(query, sources)
        return draft
    except Exception as e:
        return _extractive_draft(query, sources) + f"\n[LLM fallback: {e}]"


def generate_answer(query, sources):
    return _llm_draft(query, sources)


def verify(draft, sources, domains, phase):
    if not sources:
        return {"verdict": "escalate", "reason": "No precedent retrieved.", "confidence": 0.0}

    confidence = sources[0]["score"]
    grounded, grounding_method, grounding_detail = verify_grounding(
        draft, sources, use_llm=phase.get("llm_grounding", False),
    )
    high_stakes = bool(set(domains) & HIGH_STAKES_DOMAINS)

    escalate = (
        phase.get("require_human_review", False)
        or high_stakes
        or confidence < CONFIDENCE_THRESHOLD
        or not grounded
    )

    reason = []
    if phase.get("require_human_review"):
        reason.append("pilot phase — all answers reviewed")
    if high_stakes:
        reason.append("high-stakes domain (legal)")
    if confidence < CONFIDENCE_THRESHOLD:
        reason.append(f"low confidence ({confidence})")
    if not grounded:
        detail = f" ({grounding_detail})" if grounding_detail else ""
        reason.append(f"not grounded [{grounding_method}]{detail}")

    return {
        "verdict": "escalate" if escalate else "direct_answer",
        "reason": ", ".join(reason) if reason else "grounded, sufficient confidence",
        "confidence": confidence,
        "grounding_method": grounding_method,
        "citations": validate_citations(draft, sources)[1],
    }


def run(store, query, brand=None, user=None, phase=None, review_queue=None, metrics=None):
    phase_name, phase = get_phase(phase)
    user = user or get_user()

    if brand and phase.get("auth_enforced") and not can_access_brand(brand, user):
        return {
            "query": query,
            "brand": brand,
            "phase": phase_name,
            "user": user["id"],
            "verdict": "escalate",
            "reason": f"user '{user['id']}' cannot access brand '{brand}'",
            "domains": [],
            "sources": [],
            "draft_answer": "",
            "confidence": 0.0,
            "citations": [],
        }

    domains, router_method = route(query, phase)
    if phase.get("auth_enforced"):
        domains = filter_domains(domains, user)

    sources = retrieve(store, query, brand, domains, user if phase.get("auth_enforced") else None)
    draft = generate_answer(query, sources)
    verdict = verify(draft, sources, domains, phase)

    result = {
        "query": query,
        "brand": brand,
        "phase": phase_name,
        "user": user["id"],
        "domains": domains,
        "router_method": router_method,
        "sources": sources,
        "draft_answer": draft,
        "verdict": verdict["verdict"],
        "reason": verdict["reason"],
        "confidence": verdict["confidence"],
        "grounding_method": verdict.get("grounding_method"),
        "citations": verdict.get("citations", []),
    }

    if metrics:
        metrics.record(result)

    if review_queue and result["verdict"] == "escalate":
        review_queue.enqueue({
            "query": query,
            "brand": brand,
            "user": user["id"],
            "reason": result["reason"],
            "draft_answer": draft,
            "sources": [s["id"] for s in sources],
        })

    return result
