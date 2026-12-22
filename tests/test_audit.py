import json

from sqlguard_mcp import config, server


def test_rejected_query_is_audited_with_trace_id(tmp_path, monkeypatch):
    log = tmp_path / "audit.jsonl"
    monkeypatch.setattr(config, "AUDIT_LOG", str(log))

    result = server.run_select("DELETE FROM SalesLT.Product", trace_id="run-42")

    record = json.loads(log.read_text())
    assert result.startswith("REJECTED")
    assert record["trace_id"] == "run-42"


def test_trace_id_is_optional(tmp_path, monkeypatch):
    log = tmp_path / "audit.jsonl"
    monkeypatch.setattr(config, "AUDIT_LOG", str(log))

    server.run_select("DELETE FROM SalesLT.Product")

    assert json.loads(log.read_text())["trace_id"] is None
