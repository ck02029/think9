"""
Rollout phase configuration (demo).

Set ROLLOUT_PHASE=pilot|expand|scale in the environment.
Each phase turns on more production-style behavior while staying demo-only.
"""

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
    "scale": {
        "label": "Scale — full demo stack + monitoring + eval",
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
