"""T1.3: метрики на эталоне (accuracy, recall по категориям, critical accuracy,
needs_review доля, fallback доля, latency). Сравнение с golden.csv."""
import csv
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.config import ETALON_FILE  # noqa: E402
from src import orchestrator  # noqa: E402

CRITICAL_PRIORITIES = {"critical", "high"}


def load_golden(path: Path) -> list:
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def run(path: Path = ETALON_FILE, use_llm: bool = True, pace_sec: float = 4.5) -> dict:
    """Метрики на эталоне. pace_sec — пауза между запросами (free tier Gemini: 15 RPM)."""
    golden = load_golden(path)
    results = []
    times = []
    fallback_count = 0

    for idx, row in enumerate(golden):
        t0 = time.monotonic()
        pred = orchestrator.classify_message(row["message"])
        times.append(time.monotonic() - t0)
        if pred["source"] == "rules":
            fallback_count += 1
        results.append({"golden": row, "pred": pred})
        if use_llm and idx < len(golden) - 1:
            time.sleep(pace_sec)

    n = len(results)
    correct = sum(1 for r in results if r["pred"]["category"] == r["golden"]["category"])
    accuracy = correct / n

    per_cat = {}
    cats = sorted({r["golden"]["category"] for r in results})
    for c in cats:
        gold = [r for r in results if r["golden"]["category"] == c]
        hit = sum(1 for r in gold if r["pred"]["category"] == c)
        per_cat[c] = round(hit / len(gold), 3)

    crit_gold = [r for r in results if r["golden"]["priority"] in CRITICAL_PRIORITIES]
    crit_hit = sum(1 for r in crit_gold if r["pred"]["priority"] in CRITICAL_PRIORITIES)
    crit_acc = crit_hit / len(crit_gold) if crit_gold else 0.0

    needs_review = sum(1 for r in results if r["pred"]["needs_review"])
    llm_count = sum(1 for r in results if r["pred"]["source"] == "llm")

    p95 = sorted(times)[int(0.95 * (n - 1))] if n else 0.0

    return {
        "n": n,
        "accuracy": round(accuracy, 4),
        "recall_by_category": per_cat,
        "critical_gold": len(crit_gold),
        "critical_accuracy": round(crit_acc, 4),
        "needs_review_count": needs_review,
        "needs_review_pct": round(100 * needs_review / n, 2),
        "fallback_count": fallback_count,
        "fallback_pct": round(100 * fallback_count / n, 2),
        "llm_count": llm_count,
        "latency_avg_s": round(sum(times) / n, 2),
        "latency_p95_s": round(p95, 2),
        "mode": "llm+rules" if use_llm else "rules-only",
    }


if __name__ == "__main__":
    report = run()
    print("== Метрики на эталоне ==")
    for k, v in report.items():
        if k == "recall_by_category":
            print(f"recall_by_category: {v}")
        else:
            print(f"{k}: {v}")
    ok = report["accuracy"] >= 0.85 and report["critical_accuracy"] >= 0.95 and report["needs_review_pct"] <= 10
    print(f"KPI: {'OK (K1>=85, K2>=95, K3<=10)' if ok else 'FAIL'}")
    sys.exit(0 if ok else 1)