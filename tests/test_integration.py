import os

import pytest

from sqlguard_mcp import config
from sqlguard_mcp.server import list_tables, run_select, validate_sql

pytestmark = pytest.mark.integration


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    if not os.getenv("SQLGUARD_PASSWORD"):
        pytest.skip("SQLGUARD_PASSWORD not set")
    monkeypatch.setattr(config, "AUDIT_LOG", str(tmp_path / "audit.jsonl"))


def test_valid_select_returns_rows():
    out = run_select("SELECT TOP 5 Name FROM SalesLT.Product")
    assert not out.startswith("ERROR")
    assert len(out.splitlines()) == 6  # header + 5 rows


def test_row_cap_is_applied():
    out = run_select("SELECT Name FROM SalesLT.Product")
    assert "truncated to 100 rows" in out


def test_guard_blocks_writes_before_the_database():
    out = run_select("DELETE FROM SalesLT.Product")
    assert out.startswith("REJECTED: Only SELECT")


def test_database_blocks_denied_column():
    out = run_select("SELECT EmailAddress FROM SalesLT.Customer")
    assert out.startswith("ERROR")
    assert "denied" in out.lower()


def test_list_tables_hides_other_schemas():
    out = list_tables()
    assert "SalesLT" in out
    assert "BuildVersion" not in out  # dbo.BuildVersion exists in AdventureWorksLT


def test_validate_sql_reports_reason():
    assert validate_sql("DELETE FROM SalesLT.Product").startswith("REJECTED")


def test_audit_log_is_written(tmp_path):
    run_select("SELECT TOP 1 Name FROM SalesLT.Product")
    assert (tmp_path / "audit.jsonl").read_text().count("\n") == 1