"""
Grounding verification — citation-required checks + optional LLM judge.
"""

import json
import os

from citations import validate_citations


def _citation_grounded(draft, sources):
    valid, cited_ids, detail = validate_citations(draft, sources, min_citations=1)
    return valid, cited_ids, detail


def _llm_grounded(draft, sources):
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key or not sources:
        valid, cited_ids, detail = _citation_grounded(draft, sources)
        return valid, "citation_fallback", detail

    try:
        import anthropic

        client = anthropic.Anthropic(api_key=api_key)
        context = "\n".join(f"[{s['id']}] {s['text']}" for s in sources)
        prompt = (
            "Is the draft answer fully supported by the sources AND does it cite source ids "
            'in [id] format? Reply JSON only: {"grounded": true/false, "reason": "..."}\n\n'
            f"Sources:\n{context}\n\nDraft:\n{draft}"
        )
        resp = client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=120,
            messages=[{"role": "user", "content": prompt}],
        )
        text = resp.content[0].text.strip()
        start, end = text.find("{"), text.rfind("}") + 1
        parsed = json.loads(text[start:end])
        llm_ok = bool(parsed.get("grounded", False))
        cite_ok, _, cite_detail = _citation_grounded(draft, sources)
        grounded = llm_ok and cite_ok
        reason = parsed.get("reason", "llm judge")
        if not cite_ok:
            reason = f"{reason}; {cite_detail}"
        return grounded, "llm+citation", reason
    except Exception as exc:
        valid, _, detail = _citation_grounded(draft, sources)
        return valid, "citation_fallback", f"{detail} (llm error: {exc})"


def verify_grounding(draft, sources, use_llm=False):
    if use_llm:
        grounded, method, detail = _llm_grounded(draft, sources)
        return grounded, method, detail if isinstance(detail, str) else ""

    valid, cited_ids, detail = _citation_grounded(draft, sources)
    return valid, "citation", detail
