import json
import time

from . import config


def log(
    tool: str,
    sql: str,
    rows: int | None,
    ms: int,
    error: str | None = None,
    trace_id: str | None = None,
):
    record = {
        "ts": time.time(),
        "trace_id": trace_id,
        "tool": tool,
        "sql": sql,
        "rows": rows,
        "ms": ms,
        "error": error,
    }
    with open(config.AUDIT_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(record) + "\n")