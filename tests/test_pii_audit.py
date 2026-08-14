"""PII-аудит как pytest: маскировка эталона + чистые логи."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tests.pii_audit import audit_etalon, audit_logs  # noqa: E402


def test_etalon_masked():
    failures = audit_etalon()
    assert not failures, failures[:5]


def test_logs_clean():
    failures = audit_logs()
    assert not failures, failures[:5]