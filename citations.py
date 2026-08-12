"""
Citation extraction and validation for grounded answers.
"""

import re

# Matches [chunk_id] or [chunk_id|domain] or [source_id__c0|domain]
CITATION_RE = re.compile(r"\[([^\]|]+)(?:\|[^\]]+)?\]")


def extract_citations(draft: str) -> list[str]:
    """Return unique source chunk ids cited in the draft."""
    seen = []
    for match in CITATION_RE.finditer(draft):
        cite_id = match.group(1).strip()
        if cite_id not in seen:
            seen.append(cite_id)
    return seen


def validate_citations(draft: str, sources: list, min_citations: int = 1) -> tuple[bool, list[str], str]:
    """
    Verify the draft cites at least min_citations ids from the retrieved sources.
    Returns (valid, cited_ids, detail_message).
    """
    if not sources:
        return False, [], "no sources to cite"

    cited = extract_citations(draft)
    source_ids = {s["id"] for s in sources}
    valid_ids = [c for c in cited if c in source_ids]

    if len(valid_ids) >= min_citations:
        return True, valid_ids, f"cited {len(valid_ids)} source(s): {', '.join(valid_ids)}"

    missing = min_citations - len(valid_ids)
    return False, valid_ids, f"missing {missing} valid citation(s); found {cited or 'none'}"


def format_cited_answer(sources: list, intro: str = "Based on precedent:") -> str:
    """Build an extractive answer with required citation markers."""
    if not sources:
        return "No relevant precedent found."

    lines = [intro]
    for s in sources[:2]:
        flag = ""
        if s.get("outcome") == "negative":
            flag = " (NEGATIVE outcome last time)"
        elif s.get("outcome") == "positive":
            flag = " (POSITIVE outcome)"
        lines.append(f"[{s['id']}|{s['domain']}] {s['text']}{flag}")
    return "\n".join(lines)
