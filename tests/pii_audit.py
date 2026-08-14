"""T4.1: PII-аудит — ни одна единица ПД не попадает в LLM-контур и логи.

Проверки:
1. Для всех 50 примеров эталона маскированный текст не содержит PII.
2. Логи не содержат текстов/email (только статистика).
"""
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import mask as M  # noqa: E402
from src.config import ETALON_FILE, LOG_FILE  # noqa: E402


def audit_etalon() -> list:
    failures = []
    with ETALON_FILE.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for i, row in enumerate(rows, 1):
        masked = M.mask_pii(row["message"])
        if M.contains_pii(masked):
            failures.append(f"строка {i}: маскировка не сработала: {masked[:80]}")
    return failures


def audit_logs() -> list:
    failures = []
    if not LOG_FILE.exists():
        return ["лог отсутствует"]
    for line in LOG_FILE.read_text(encoding="utf-8").splitlines():
        low = line.lower()
        for bad in ("@", "заказ №", "тел ", "+7", " 8 9"):
            if bad in low:
                failures.append(f"лог содержит подозрительную строку: {line[:100]}")
                break
    return failures


def main() -> int:
    etalon_fail = audit_etalon()
    log_fail = audit_logs()
    print(f"PII-аудит эталона (50): {'OK' if not etalon_fail else 'FAIL: ' + '; '.join(etalon_fail[:5])}")
    print(f"PII-аудит логов: {'OK' if not log_fail else 'FAIL: ' + '; '.join(log_fail[:5])}")
    return 1 if (etalon_fail or log_fail) else 0


if __name__ == "__main__":
    sys.exit(main())