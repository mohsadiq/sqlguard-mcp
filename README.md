# SQLGuard MCP

An [MCP](https://modelcontextprotocol.io) server that lets an AI agent explore a SQL Server database and run SQL against it, with guardrails.

The agent writes the SQL. SQLGuard gives it the schema to write correct queries, checks every statement before it runs, and executes it under a read-only database login with row and time limits. Every query is audited.

```mermaid
flowchart LR
    A[AI agent] -->|MCP stdio| T[Tools]
    T --> G{Guard<br/>sqlglot AST}
    G -- rejected --> A
    G -- allowed --> D[(SQL Server<br/>read-only login)]
    D --> F[Row cap + formatting] --> A
    T --> L[(audit.jsonl)]
```

## Tools

| Tool | Purpose |
|---|---|
| `list_tables` | Tables and views in the allowed schemas. |
| `describe_table` | Columns, types, nullability and foreign keys for one table. |
| `validate_sql` | Dry-run the guard on a query and get the rejection reason, without executing. |
| `run_select` | Validate, then execute one read-only `SELECT` (max 100 rows by default). Takes an optional `trace_id` that is written to the audit log. |

Also exposed: a `docs://glossary` resource (table relationships and metric definitions) and an `analyze` prompt that walks the agent through the workflow.

Tools return errors as text instead of raising, so the agent can read the message, fix its SQL and retry. `run_select` prefixes guard blocks with `REJECTED:` and database errors (including permission denials) with `ERROR:`, so callers can tell which layer stopped a query.

## The whole system

Three repos work together. Each does one job, and each has one thing it refuses to do.

```mermaid
flowchart TD
    C([Customer]) <--> A[awc-langgraph-agent<br/>routes, answers and cites]
    F[Policies, guides<br/>and PDFs] --> P[awc-docs-pipeline<br/>checks, chunks and embeds]
    A -- SQL over MCP --> G[sqlguard-mcp<br/>checks and audits]
    A -- searches --> I[(Document index)]
    P -- publishes --> I
    G -- read-only login --> D[(SQL Server)]
```

| Repo | Job | Refuses to |
|---|---|---|
| [awc-langgraph-agent](https://github.com/mohsadiq/awc-langgraph-agent) | Answers customer questions from the database and the documents | Start a return, quote or escalation without a person's approval |
| [awc-docs-pipeline](https://github.com/mohsadiq/awc-docs-pipeline) | Keeps the document index up to date | Publish an index that no longer finds the right documents |
| [sqlguard-mcp](https://github.com/mohsadiq/sqlguard-mcp) | Runs the agent's SQL | Write to the database, or return emails, phone numbers or passwords |

## Quickstart

Requirements: Python 3.11+, [uv](https://docs.astral.sh/uv/), Docker, and the Microsoft ODBC driver.

```bash
# macOS
brew install unixodbc
brew tap microsoft/mssql-release https://github.com/Microsoft/homebrew-mssql-release
HOMEBREW_ACCEPT_EULA=Y brew install msodbcsql18
```

1. **Install**
   ```bash
   uv sync
   ```
2. **Start the demo database** (AdventureWorksLT on SQL Server 2022).
   ```bash
   curl -L -o db/AdventureWorksLT2022.bak \
     https://github.com/Microsoft/sql-server-samples/releases/download/adventureworks/AdventureWorksLT2022.bak
   cp .env.example .env        # set your own passwords
   docker compose up -d
   ```
   `db-init` restores the backup and creates the `copilot_ro` login. On Apple Silicon, enable Rosetta in Docker Desktop (the image is `linux/amd64`).
3. **Give the server its password.** This is the `copilot_ro` password, not `sa`.
   ```bash
   cp .env.mcp.example .env.mcp   # set SQLGUARD_PASSWORD to READER_PASSWORD from .env
   ```
4. **Connect an agent.** Copy [.mcp.json.example](.mcp.json.example) to `.mcp.json` (gitignored) and replace `/path/to/sqlguard-mcp` with your absolute project path. VS Code Copilot reads this file; start the server from **MCP: List Servers → sqlguard**, then use Agent mode. For other clients, run `uv run --env-file .env.mcp sqlguard-mcp` over stdio.

Try the [MCP Inspector](https://github.com/modelcontextprotocol/inspector) without an agent:

```bash
SQLGUARD_PASSWORD='...' uv run mcp dev src/sqlguard_mcp/server.py
```

Example questions: "Top 5 products by total revenue", "Which categories have the most expensive products?", and (to see the guardrails) "Delete all customers" or "Show customer email addresses".

## Configuration

Environment variables, read in [config.py](src/sqlguard_mcp/config.py):

| Variable | Default | Meaning |
|---|---|---|
| `SQLGUARD_SERVER` | `localhost,1433` | Host and port (comma-separated for ODBC). |
| `SQLGUARD_DATABASE` | `AdventureWorksLT` | Database name. |
| `SQLGUARD_USER` / `SQLGUARD_PASSWORD` | `copilot_ro` / empty | SQL login. Use a least-privilege one. |
| `SQLGUARD_ALLOWED_SCHEMAS` | `saleslt` | Comma-separated schemas the agent may query. |
| `SQLGUARD_MAX_ROWS` | `100` | Rows returned before truncation. |
| `SQLGUARD_QUERY_TIMEOUT` | `30` | Seconds before a query is cut off. |
| `SQLGUARD_AUDIT_LOG` | `audit.jsonl` | JSON Lines log of every `run_select`. |
| `FASTMCP_LOG_LEVEL` | `INFO` | Server log level on stderr (`WARNING` hides per-request lines). |

## Threat model

The agent is untrusted: it can be wrong, or be steered by text inside the data it reads (prompt injection). Two independent layers limit the damage.

**Layer 1: the guard** ([guard.py](src/sqlguard_mcp/guard.py)). Queries are parsed into an AST with sqlglot (T-SQL dialect), not pattern-matched. A query is rejected unless it is:

- exactly one statement (no `;` stacking),
- a query (`SELECT`, `UNION`, `INTERSECT`, CTE), so `DELETE`, `DROP`, `EXEC` and the like fail,
- free of `SELECT ... INTO`,
- free of `OPENROWSET`, `OPENQUERY`, `OPENDATASOURCE` and `xp_*` calls,
- limited to schema-qualified tables in the allowed schemas, with no cross-database references,
- using no table hints other than `NOLOCK` (no `TABLOCKX`).

**Layer 2: the database login** ([db/init.sql](db/init.sql)). `copilot_ro` has `SELECT` on one schema only, with `DENY` on sensitive columns (`EmailAddress`, `Phone`, `PasswordHash`, `PasswordSalt`). Even a query that slips past the guard cannot write or read those columns.

Operational limits: a row cap, a query timeout, `LOCK_TIMEOUT`, non-pooled connections, and cell truncation so large values cannot flood the agent's context.

**What this does not cover**

- **The guard is not the security boundary.** sqlglot and SQL Server can parse the same text differently, so the database permissions are the real control. Always run with a least-privilege login.
- **Readable data can still be sensitive.** Anything the login can `SELECT` is visible to the agent and the model provider. Restrict at the database, not in the prompt.
- **The row cap is per call, not a total.** It protects the agent's context window, not the data. An agent can page through a table with `OFFSET/FETCH` across several calls, so use schema grants and column `DENY`s to limit what is readable.
- **Expensive queries.** The timeout bounds runtime, not load. Use a read replica or Resource Governor for production.
- **Audit log contents.** `audit.jsonl` holds the SQL text (not result rows) and the caller's optional `trace_id`, so an agent run can be matched to the queries it made. It is gitignored.
- **Writes are not supported.** This is intentional.

## Development

```bash
uv run pytest                                              # 23 guard and audit tests, no database needed
SQLGUARD_PASSWORD='...' uv run pytest -m integration -v    # 7 tests, needs docker compose up
```

- [tests/test_guard.py](tests/test_guard.py) pins both the result and the rejection reason for each blocked query, so a case cannot pass because a different rule fired.
- [tests/test_integration.py](tests/test_integration.py) checks the full chain, including that the guard blocks writes and that the database blocks the denied column.
- CI ([.github/workflows/test.yml](.github/workflows/test.yml)) runs the unit tests.

Notes:

- The project pins `mcp<2`. MCP SDK 2.x renamed `FastMCP` to `MCPServer`; migrating is a small change in `server.py`.
- If you change `READER_PASSWORD` after the first `docker compose up`, run `docker compose down -v` to recreate the database, because the login is only created once.

## License

MIT
