"""
Demo monitoring — record query metrics for the decision trace.
"""

from collections import Counter


class Metrics:
    def __init__(self):
        self.queries = []
        self._verdicts = Counter()

    def record(self, result):
        self.queries.append(result)
        self._verdicts[result["verdict"]] += 1

    def summary(self):
        total = len(self.queries)
        escalated = self._verdicts.get("escalate", 0)
        return {
            "total_queries": total,
            "direct_answers": self._verdicts.get("direct_answer", 0),
            "escalated": escalated,
            "escalation_rate": round(escalated / total, 2) if total else 0.0,
            "avg_confidence": round(
                sum(q["confidence"] for q in self.queries) / total, 3
            ) if total else 0.0,
        }
