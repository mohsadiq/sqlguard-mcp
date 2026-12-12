import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError

BLOCKED_FUNCS = {"OPENROWSET", "OPENQUERY", "OPENDATASOURCE"}

class GuardError(ValueError):
    pass


def validate(sql: str, allowed_schemas: set[str]) -> str:
    if not sql or not sql.strip():
        raise GuardError("Empty query")
    try:
        stmts = [s for s in sqlglot.parse(sql, read="tsql") if s]
    except SqlglotError as e:
        raise GuardError(f"Could not parse SQL: {e}")
    if len(stmts) != 1:
        raise GuardError("Exactly one statement is allowed")
    stmt = stmts[0]
    if not isinstance(stmt, exp.Query):
        raise GuardError("Only SELECT queries are allowed")
    if stmt.find(exp.Into):
        raise GuardError("SELECT ... INTO is not allowed")

    for fn in stmt.find_all(exp.Anonymous):
        name = str(fn.name).upper()
        if name in BLOCKED_FUNCS or name.startswith("XP_"):
            raise GuardError(f"Function {fn.name} is not allowed")

    ctes = {c.alias.lower() for c in stmt.find_all(exp.CTE)}
    for t in stmt.find_all(exp.Table):
        if t.args.get("catalog"):
            raise GuardError("Cross-database references are not allowed")
        if not t.db:
            if t.name.lower() in ctes:
                continue
            raise GuardError(f"Table {t.name} must be schema-qualified")
        if allowed_schemas and t.db.lower() not in allowed_schemas:
            raise GuardError(f"Schema {t.db} is not allowed")
        for hint in t.args.get("hints") or []:
            for h in getattr(hint, "expressions", []):
                if str(h.name).upper() != "NOLOCK":
                    raise GuardError("Only NOLOCK table hints are allowed")
    return sql