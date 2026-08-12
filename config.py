"""
Rollout phase configuration (demo).

Set ROLLOUT_PHASE=pilot|expand in the environment.
"""

DOMAIN_KEYWORDS = {
    "sourcing": ["vendor", "supplier", "moq", "packaging", "quote", "lead time", "sourcing", "packright"],
    "legal": ["contract", "liability", "clause", "compliance", "legal", "dispute", "exclusivity"],
    "brand": ["sku", "flavor", "launch", "campaign", "repeat purchase", "discontinu", "survey"],
    "ops": ["customs", "delay", "process", "meeting", "sync", "bundl"],
}


def infer_domain(text: str) -> str:
    t = text.lower()
    scores = {d: sum(1 for kw in kws if kw in t) for d, kws in DOMAIN_KEYWORDS.items()}
    best = max(scores, key=scores.get)
    return best if scores[best] > 0 else "ops"


PHASES = {
    "pilot": {
        "label": "Pilot — one domain, all answers reviewed",
        "domains": ["sourcing"],
        "router": "keyword",
        "require_human_review": True,
        "llm_grounding": False,
        "auth_enforced": True,
    },
    "expand": {
        "label": "Expand — all domains, LLM router, selective review",
        "domains": ["sourcing", "legal", "brand", "ops"],
        "router": "llm",
        "require_human_review": False,
        "llm_grounding": True,
        "auth_enforced": True,
    },
}

DEFAULT_PHASE = "expand"


def get_phase(name=None):
    import os

    name = (name or os.environ.get("ROLLOUT_PHASE", DEFAULT_PHASE)).lower()
    if name not in PHASES:
        raise ValueError(f"Unknown phase '{name}'. Choose: {', '.join(PHASES)}")
    return name, {**PHASES[name], "name": name}
