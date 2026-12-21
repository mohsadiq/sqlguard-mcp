import os

SERVER = os.getenv("SQLGUARD_SERVER", "localhost,1433")
DATABASE = os.getenv("SQLGUARD_DATABASE", "AdventureWorksLT")
USER = os.getenv("SQLGUARD_USER", "copilot_ro")
PASSWORD = os.getenv("SQLGUARD_PASSWORD", "")
MAX_ROWS = int(os.getenv("SQLGUARD_MAX_ROWS", "100"))
QUERY_TIMEOUT = int(os.getenv("SQLGUARD_QUERY_TIMEOUT", "30"))
ALLOWED_SCHEMAS = {
    s.strip().lower()
    for s in os.getenv("SQLGUARD_ALLOWED_SCHEMAS", "saleslt").split(",")
    if s.strip()
}
AUDIT_LOG = os.getenv("SQLGUARD_AUDIT_LOG", "audit.jsonl")
# FastMCP's constructor default overrides its own env var, so read it here and pass it in.
LOG_LEVEL = os.getenv("FASTMCP_LOG_LEVEL", "INFO").upper()