"""
Demo runner for the Think9 Brain scoped RAG pipeline.

Demo code only — simulates production steps with fake exports and in-memory
stores. See README.md for what each step maps to in production.

Run:
  python main.py              # demo queries
  python main.py --eval       # golden-set regression
  python eval.py              # eval only

Env:
  ROLLOUT_PHASE=pilot|expand|scale
  DEMO_USER=corporate_admin|nutriglow_ops|verdant_sourcing
  ALLOW_CROSS_BRAND=true
  ANTHROPIC_API_KEY=...       # optional: LLM router, generation, grounding
"""

import argparse
import os

from dotenv import load_dotenv

load_dotenv()

from config import get_phase
from eval import run_eval
from ingestion import run_ingestion
from monitoring import Metrics
from pipeline import run
from review_queue import ReviewQueue

SAMPLE_QUERIES = [
    {"query": "Should we sign PackRight Ltd as a packaging vendor?", "brand": "Verdant", "user": "verdant_sourcing"},
    {"query": "What's our standard liability clause for vendor contracts?", "brand": "Corporate", "user": "corporate_admin"},
    {"query": "Should we launch a new flavor based on survey scores alone?", "brand": "NutriGlow", "user": "nutriglow_ops"},
    {"query": "Are any brands sourcing similar packaging that we could bundle?", "brand": "Corporate", "user": "corporate_admin"},
]


def print_ingestion(stats, store):
    print("=" * 78)
    print("INGESTION PIPELINE (extract -> normalize -> tag -> chunk -> index)")
    print("-" * 78)
    print(f"  extracted:  {stats['extracted']} raw records (Slack + Drive + email demo exports)")
    print(f"  normalized: {stats['normalized']} after dedupe")
    print(f"  tagged:     {stats['tagged']} with brand/domain/outcome")
    print(f"  chunks:     {stats['chunks']} indexed into vector store")
    print(f"  index size: {stats.get('index_size', store.count())} documents")
    if "inserted" in stats:
        print(f"  upsert:     {stats['inserted']} new, {stats.get('updated', 0)} updated")
    print()


def print_result(result):
    print("=" * 78)
    print(f"QUERY: {result['query']}  [brand: {result['brand']}]  [user: {result['user']}]")
    print(f"PHASE: {result['phase']}  |  router: {result.get('router_method', 'n/a')}")
    print("-" * 78)
    print(f"[Router] domains -> {result['domains']}")

    for s in result["sources"]:
        print(
            f"   source: {s['id']} | {s['source']} | {s['domain']} | {s['brand']} | "
            f"outcome={s['outcome']} | score={s['score']}"
        )
    if not result["sources"]:
        print("   (no sources retrieved)")

    print(f"\n[Draft] confidence={result['confidence']}  grounding={result.get('grounding_method')}")
    print(f"   {result['draft_answer']}")

    print(f"\n[Verifier] verdict = {result['verdict'].upper()}  ({result['reason']})")

    print("\n--- FINAL OUTPUT TO USER ---")
    if result["verdict"] == "direct_answer":
        print(result["draft_answer"])
        print(f"(sources: {[s['id'] for s in result['sources']]})")
    else:
        print("Routed to human review queue.")
        print(f"Draft for reviewer: {result['draft_answer']}")
    print()


def print_review_queue(queue):
    pending = queue.pending()
    print("=" * 78)
    print(f"REVIEW QUEUE ({len(pending)} pending)")
    print("-" * 78)
    for item in pending:
        print(f"  {item['id']} | {item['brand']} | {item['reason']}")
    print()


def print_metrics(metrics):
    s = metrics.summary()
    print("=" * 78)
    print("MONITORING SUMMARY")
    print("-" * 78)
    print(f"  total queries:    {s['total_queries']}")
    print(f"  direct answers:   {s['direct_answers']}")
    print(f"  escalated:        {s['escalated']}")
    print(f"  escalation rate:  {s['escalation_rate']}")
    print(f"  avg confidence:   {s['avg_confidence']}")
    print()


def main():
    parser = argparse.ArgumentParser(description="Think9 Brain demo")
    parser.add_argument("--eval", action="store_true", help="Run golden-set eval instead of demo queries")
    args = parser.parse_args()

    phase_name, phase = get_phase()
    print(f"Think9 Brain — DEMO ONLY | phase: {phase_name} ({phase['label']})\n")

    store, stats = run_ingestion(reindex=True)
    print_ingestion(stats, store)

    if args.eval:
        summary = run_eval(phase_name)
        print(f"EVAL [{summary['phase']}]: {summary['passed']}/{summary['total']} passed ({summary['pass_rate']})")
        for r in summary["results"]:
            status = "PASS" if r["passed"] else "FAIL"
            print(f"  [{status}] {r['query'][:55]}...")
        return

    if os.environ.get("ALLOW_CROSS_BRAND", "").lower() not in ("1", "true", "yes"):
        os.environ["ALLOW_CROSS_BRAND"] = "true"

    metrics = Metrics()
    review_queue = ReviewQueue()

    for item in SAMPLE_QUERIES:
        from auth import get_user
        user = get_user(item.get("user"))
        result = run(
            store, item["query"], brand=item["brand"], user=user,
            phase=phase_name, review_queue=review_queue, metrics=metrics,
        )
        print_result(result)

    print_review_queue(review_queue)
    print_metrics(metrics)


if __name__ == "__main__":
    main()
