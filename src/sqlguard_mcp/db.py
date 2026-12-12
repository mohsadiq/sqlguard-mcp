from contextlib import closing

import pyodbc

from . import config

# A pooled connection closed with unread rows (fetchmany) stays "busy" for its next user.
pyodbc.pooling = False


def get_conn() -> pyodbc.Connection:
    conn = pyodbc.connect(
        "DRIVER={ODBC Driver 18 for SQL Server};"
        f"SERVER={config.SERVER};DATABASE={config.DATABASE};"
        f"UID={config.USER};PWD={config.PASSWORD};"
        "Encrypt=yes;TrustServerCertificate=yes;",
        timeout=10,
        autocommit=True,
    )
    conn.timeout = config.QUERY_TIMEOUT
    conn.execute("SET LOCK_TIMEOUT 5000")
    return conn


def query(sql: str, params=(), max_rows: int | None = None):
    with closing(get_conn()) as c:
        cur = c.execute(sql, *params)
        cols = [d[0] for d in cur.description]
        rows = cur.fetchmany(max_rows + 1) if max_rows else cur.fetchall()
    return cols, rows


def format_rows(cols, rows, max_rows: int | None = None) -> str:
    def cell(v):
        return str(v).replace("|", "\\|").replace("\n", " ")[:200]

    truncated = max_rows is not None and len(rows) > max_rows
    shown = rows[:max_rows] if max_rows else rows
    lines = [" | ".join(cols)]
    lines += [" | ".join(cell(v) for v in r) for r in shown] or ["(no rows)"]
    if truncated:
        lines.append(f"... truncated to {max_rows} rows")
    return "\n".join(lines)