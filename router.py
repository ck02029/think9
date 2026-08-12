"""
Demo query router — keyword fallback with optional LLM classification.
"""

import json
import os

DOMAIN_KEYWORDS = {
    "sourcing": ["vendor", "supplier", "moq", "packaging", "quote", "lead time", "sourcing", "packright"],
    "legal": ["contract", "liability", "clause", "compliance", "legal", "dispute", "exclusivity"],
    "brand": ["sku", "flavor", "launch", "campaign", "repeat purchase", "discontinu", "survey"],
    "ops": ["customs", "delay", "process", "meeting", "sync", "bundl"],
}


def _keyword_route(query, allowed_domains):
    q = query.lower()
    matches = []
    for domain in allowed_domains:
        keywords = DOMAIN_KEYWORDS.get(domain, [])
        hits = sum(1 for kw in keywords if kw in q)
        if hits > 0:
            matches.append((domain, hits))
    matches.sort(key=lambda x: x[1], reverse=True)
    return [d for d, _ in matches] or ([allowed_domains[0]] if allowed_domains else ["ops"])


def _llm_route(query, allowed_domains):
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        domains = _keyword_route(query, allowed_domains)
        return domains, "keyword_fallback"

    try:
        import anthropic

        client = anthropic.Anthropic(api_key=api_key)
        prompt = (
            f"Classify this internal business question into one or more domains "
            f"from this list only: {allowed_domains}. "
            f"Return JSON: {{\"domains\": [\"...\"]}}\n\nQuestion: {query}"
        )
        resp = client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=100,
            messages=[{"role": "user", "content": prompt}],
        )
        text = resp.content[0].text.strip()
        start, end = text.find("{"), text.rfind("}") + 1
        parsed = json.loads(text[start:end])
        domains = [d for d in parsed.get("domains", []) if d in allowed_domains]
        if domains:
            return domains, "llm"
    except Exception:
        pass

    return _keyword_route(query, allowed_domains), "keyword_fallback"


def route(query, phase):
    allowed = phase["domains"]
    if phase.get("router") == "llm":
        domains, method = _llm_route(query, allowed)
    else:
        domains, method = _keyword_route(query, allowed), "keyword"
    return domains, method
