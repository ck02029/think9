"""
Demo eval runner — golden Q&A regression checks against eval_set.json.
"""

import json
import os
from pathlib import Path

from auth import get_user
from citations import validate_citations
from config import get_phase
from ingestion import run_ingestion
from pipeline import run

EVAL_FILE = Path(__file__).parent / "eval_set.json"


def _domains_match(actual, expected):
    return any(d in actual for d in expected)


def run_eval(phase_name=None):
    if os.environ.get("ALLOW_CROSS_BRAND", "").lower() not in ("1", "true", "yes"):
        os.environ["ALLOW_CROSS_BRAND"] = "true"

    store, _ = run_ingestion(reindex=True)
    _, phase = get_phase(phase_name)

    with open(EVAL_FILE, encoding="utf-8") as f:
        cases = json.load(f)

    passed = 0
    results = []

    for case in cases:
        user = get_user(case.get("user", "corporate_admin"))
        result = run(store, case["query"], brand=case.get("brand"), user=user, phase=phase["name"])

        checks = []
        if "expected_domains" in case:
            ok = _domains_match(result["domains"], case["expected_domains"])
            checks.append(("domains", ok))
        if "min_sources" in case:
            ok = len(result["sources"]) >= case["min_sources"]
            checks.append(("min_sources", ok))
        if case.get("expect_escalate"):
            ok = result["verdict"] == "escalate"
            checks.append(("escalate", ok))
        if case.get("require_citations") and result["verdict"] == "direct_answer":
            ok, _, _ = validate_citations(result["draft_answer"], result["sources"])
            checks.append(("citations", ok))

        case_pass = all(ok for _, ok in checks) if checks else True
        if case_pass:
            passed += 1

        results.append({
            "query": case["query"],
            "passed": case_pass,
            "checks": checks,
            "actual_domains": result["domains"],
            "verdict": result["verdict"],
            "citations": result.get("citations", []),
        })

    return {
        "phase": phase["name"],
        "passed": passed,
        "total": len(cases),
        "pass_rate": round(passed / len(cases), 2) if cases else 0.0,
        "results": results,
    }


if __name__ == "__main__":
    summary = run_eval()
    print(f"Eval [{summary['phase']}]: {summary['passed']}/{summary['total']} passed")
    for r in summary["results"]:
        status = "PASS" if r["passed"] else "FAIL"
        print(f"  [{status}] {r['query'][:50]}... domains={r['actual_domains']} verdict={r['verdict']} citations={r['citations']}")
