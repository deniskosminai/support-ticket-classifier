import csv
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.config import ETALON_FILE
from src.orchestrator import classify_message

rows = list(csv.DictReader(open(ETALON_FILE, encoding="utf-8")))
out = []
for r in rows:
    p = classify_message(r["message"])
    crit_miss = r["priority"] in ("critical", "high") and p["priority"] not in ("critical", "high")
    if p["category"] != r["category"] or crit_miss:
        out.append({
            "msg": r["message"][:90], "gold_cat": r["category"], "gold_pr": r["priority"],
            "pred_cat": p["category"], "pred_pr": p["priority"], "src": p["source"],
            "crit_miss": crit_miss,
        })
    time.sleep(4.0)

with open(os.path.join(os.environ["TEMP"], "misses.json"), "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=1)
print("misses:", len(out))