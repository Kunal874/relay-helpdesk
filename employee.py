import psycopg
from mcp.server.fastmcp import FastMCP

server = FastMCP("People Hub")


@server.tool()
def leave_balance(employee_id: str) -> int:
    """Return remaining annual leave for the signed-in demo employee."""
    if employee_id != "E102":
        raise ValueError("Access denied")
    with psycopg.connect(connect_timeout=4) as db:
        row = db.execute("SELECT days FROM balances WHERE employee_id = %s",
                         (employee_id,)).fetchone()
        if not row:
            raise LookupError("No balance")
        return row[0]


if __name__ == "__main__":
    server.run(transport="stdio")
