import time

from mcp.server.fastmcp import FastMCP

from sqlguard_mcp import audit, config, db
from sqlguard_mcp.guard import GuardError, validate

mcp = FastMCP(
    "sqlguard",
    log_level=config.LOG_LEVEL,
    instructions=(
        "Read-only SQL Server access. Before writing SQL, call list_tables and "
        "describe_table to confirm table and column names, and read the docs://glossary "
        "resource for joins and metric definitions. Use schema-qualified tables, TOP, and "
        "one SELECT per call. Never SELECT * from SalesLT.Customer."
    ),
)


@mcp.tool()
def list_tables() -> str:
    """List the tables and views the agent is allowed to query."""
    cols, rows = db.query(
        "SELECT TABLE_SCHEMA, TABLE_NAME, TABLE_TYPE FROM INFORMATION_SCHEMA.TABLES "
        "ORDER BY TABLE_SCHEMA, TABLE_NAME"
    )
    rows = [r for r in rows if r[0].lower() in config.ALLOWED_SCHEMAS]
    return db.format_rows(cols, rows)


@mcp.tool()
def describe_table(table_name: str, schema: str = "SalesLT") -> str:
    """Show a table's columns, types, nullability and foreign keys. Call before writing SQL."""
    if schema.lower() not in config.ALLOWED_SCHEMAS:
        return f"Schema {schema} is not allowed"
    cols, rows = db.query(
        "SELECT COLUMN_NAME, DATA_TYPE, CHARACTER_MAXIMUM_LENGTH, IS_NULLABLE "
        "FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA = ? AND TABLE_NAME = ? "
        "ORDER BY ORDINAL_POSITION",
        (schema, table_name),
    )
    out = db.format_rows(cols, rows)
    fcols, frows = db.query(
        "SELECT cp.name AS [column], "
        "OBJECT_SCHEMA_NAME(fk.referenced_object_id) + '.' + OBJECT_NAME(fk.referenced_object_id) AS references_table "
        "FROM sys.foreign_key_columns fkc "
        "JOIN sys.foreign_keys fk ON fk.object_id = fkc.constraint_object_id "
        "JOIN sys.columns cp ON cp.object_id = fkc.parent_object_id AND cp.column_id = fkc.parent_column_id "
        "WHERE fkc.parent_object_id = OBJECT_ID(?)",
        (f"{schema}.{table_name}",),
    )
    return out + "\n\nForeign keys:\n" + db.format_rows(fcols, frows)


@mcp.tool()
def validate_sql(sql: str) -> str:
    """Check a query against the safety rules without running it."""
    try:
        validate(sql, config.ALLOWED_SCHEMAS)
        return "OK"
    except GuardError as e:
        return f"REJECTED: {e}"


@mcp.tool()
def run_select(sql: str, trace_id: str = "") -> str:
    """Run ONE read-only T-SQL SELECT. Use TOP and schema-qualified tables (SalesLT.Product). Max 100 rows. Call describe_table first if unsure of column names. trace_id is optional: callers can pass their own run ID so the audit line can be matched to it."""
    start = time.time()
    trace = trace_id[:64] or None

    def elapsed() -> int:
        return int((time.time() - start) * 1000)

    try:
        validate(sql, config.ALLOWED_SCHEMAS)
        cols, rows = db.query(sql, max_rows=config.MAX_ROWS)
        audit.log("run_select", sql, min(len(rows), config.MAX_ROWS), elapsed(), trace_id=trace)
        return db.format_rows(cols, rows, config.MAX_ROWS)
    except GuardError as e:
        audit.log("run_select", sql, None, elapsed(), str(e), trace_id=trace)
        return f"REJECTED: {e}"
    except Exception as e:
        audit.log("run_select", sql, None, elapsed(), str(e), trace_id=trace)
        return f"ERROR: {e}"


@mcp.prompt()
def analyze(question: str) -> str:
    """Answer a data question using the database."""
    return (
        "Call list_tables and describe_table first, then write ONE T-SQL SELECT with TOP, "
        "using schema-qualified tables, and call run_select. Never attempt writes. "
        f"Question: {question}"
    )


@mcp.resource("docs://glossary")
def glossary() -> str:
    """Notes on the tables and how they join."""
    return """AdventureWorksLT (schema SalesLT)

Tables and joins
- Product(ProductID, Name, ProductNumber, Color, StandardCost, ListPrice, Size, Weight, ProductCategoryID, ProductModelID)
  - ProductCategoryID -> ProductCategory(ProductCategoryID, ParentProductCategoryID, Name)
  - ProductModelID -> ProductModel(ProductModelID, Name)
- SalesOrderHeader(SalesOrderID, OrderDate, CustomerID, ShipToAddressID, BillToAddressID, SubTotal, TaxAmt, Freight, TotalDue)
  - CustomerID -> Customer(CustomerID, FirstName, LastName, CompanyName, SalesPerson)
- SalesOrderDetail(SalesOrderID, SalesOrderDetailID, ProductID, OrderQty, UnitPrice, UnitPriceDiscount, LineTotal)
  - SalesOrderID -> SalesOrderHeader, ProductID -> Product
- CustomerAddress(CustomerID, AddressID, AddressType) links Customer to Address(AddressID, City, StateProvince, CountryRegion, PostalCode)

Definitions
- Revenue = SUM(SalesOrderDetail.LineTotal)
- Order value = SalesOrderHeader.TotalDue (includes tax and freight)
- Customer name = FirstName + ' ' + LastName (CompanyName is the business)

Restricted
- Customer.EmailAddress, Phone, PasswordHash and PasswordSalt are blocked by the database login.
  Never SELECT * from Customer; list the columns you need.

Rules
- One SELECT per call, with TOP, and tables schema-qualified (SalesLT.Product).
"""

def main():
    mcp.run()


if __name__ == "__main__":
    main()