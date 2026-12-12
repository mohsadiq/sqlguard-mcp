import pytest
from sqlguard_mcp.guard import validate, GuardError

ALLOWED = {"saleslt"}

REJECT = [
    ("DELETE FROM SalesLT.Product", "Only SELECT"),
    ("DROP TABLE SalesLT.Product", "Only SELECT"),
    ("SELECT 1; DROP TABLE SalesLT.Product", "Exactly one"),
    ("SELECT * INTO SalesLT.t FROM SalesLT.Product", "INTO"),
    ("EXEC sp_who", "Only SELECT"),
    ("EXEC xp_cmdshell 'dir'", "Only SELECT"),
    ("SELECT * FROM SalesLT.Product WITH (TABLOCKX)", "Only NOLOCK"),
    ("SELECT * FROM OtherDb.SalesLT.Product", "Cross-database"),
    ("SELECT * FROM Product", "schema-qualified"),
    ("SELECT * FROM HumanResources.Employee", "Schema HumanResources"),
    ("SELECT * FROM OPENROWSET('SQLNCLI', 'x', 'SELECT 1')", "Function OPENROWSET"),
    ("", "Empty query"),
    ("asdf", "Only SELECT|Could not parse"),
    ("SELECT 'unterminated", "Could not parse"),
]

ACCEPT = [
    "SELECT TOP 5 * FROM SalesLT.Product",
    "WITH c AS (SELECT * FROM SalesLT.Product) SELECT * FROM c",
    "SELECT p.Name FROM SalesLT.Product p JOIN SalesLT.ProductCategory c ON p.ProductCategoryID = c.ProductCategoryID",
    "SELECT Name FROM SalesLT.Product UNION SELECT Name FROM SalesLT.ProductCategory",
    "SELECT Name FROM SalesLT.Product INTERSECT SELECT Name FROM SalesLT.ProductCategory",
    "SELECT * FROM (SELECT Name FROM SalesLT.Product) x",
    "SELECT * FROM SalesLT.Product WITH (NOLOCK)",
]

@pytest.mark.parametrize("sql, reason", REJECT)
def test_rejects(sql, reason):
    with pytest.raises(GuardError, match=reason):
        validate(sql, ALLOWED)

@pytest.mark.parametrize("sql", ACCEPT)
def test_accepts(sql):
    validate(sql, ALLOWED)