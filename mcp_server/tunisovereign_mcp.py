"""PCT Inventory MCP server (PharmaSovereign-TN).

Data: mock by default, Django database when MCP_DATA_SOURCE=db (see inventory.py)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:  # so that it also runs as a script (MCP Inspector)
    sys.path.insert(0, str(ROOT))

from mcp.server.fastmcp import FastMCP  # noqa: E402

from mcp_server import inventory  # noqa: E402

mcp = FastMCP("PCTInventoryMCP")


@mcp.resource("pct://medicines/critical-shortages")
def critical_shortages() -> list[dict]:
    """Medicines whose stock is below the minimum runway in some governorate."""
    return inventory.critical_shortages()


@mcp.resource("pct://governorate/{gov}/stock-policy")
def stock_policy(gov: str) -> dict:
    """Stock and cold-chain policy for one governorate."""
    return {"governorate": gov, **inventory.POLICY, "daily_use": inventory.daily_use(gov)}


@mcp.tool()
def query_national_stock(gtin: str) -> dict:
    """Stock per governorate for a given GTIN."""
    stock, source = inventory.load_stock()
    by_gov = stock.get(gtin)
    if not by_gov:
        return {"gtin": gtin, "found": False, "stock": {}, "source": source}
    return {"gtin": gtin, "found": True, "stock": by_gov,
            "total": sum(by_gov.values()), "source": source}


@mcp.tool()
def plan_emergency_rebalancing(gtin: str, from_gov: str, qty: int) -> dict:
    """Deterministic transfer plan: quantity <= available surplus of from_gov."""
    stock, source = inventory.load_stock()
    by_gov = stock.get(gtin)
    if not by_gov or from_gov not in by_gov:
        return {"ok": False, "reason": "unknown gtin or governorate", "source": source}
    others = [g for g in by_gov if g != from_gov]
    if not others:
        return {"ok": False, "reason": "no other governorate holds this gtin", "source": source}
    reserve = inventory.daily_use(from_gov) * inventory.POLICY["min_runway_days"]
    surplus = max(0, by_gov[from_gov] - reserve)
    approved = min(qty, surplus)
    to_gov = min(others, key=lambda g: by_gov[g] / inventory.daily_use(g))
    return {"ok": approved > 0, "gtin": gtin, "from_gov": from_gov, "to_gov": to_gov,
            "requested": qty, "approved": approved, "surplus": surplus, "source": source}


if __name__ == "__main__":
    mcp.run()