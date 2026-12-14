"""Lab 2 Solution: Currency MCP Server (Streamable HTTP) with dynamic scope elevation checks."""

import contextvars
import os
import httpx
import uvicorn
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

CURRENT_TOOL_SCOPE: contextvars.ContextVar[str] = contextvars.ContextVar(
    "current_tool_scope", default="currency:read"
)

FALLBACK_USD_RATES: dict[str, float] = {
    "USD": 1.0,
    "EUR": 0.92,
    "GBP": 0.79,
    "JPY": 154.5,
    "CHF": 0.88,
    "CAD": 1.38,
    "AUD": 1.53,
    "MAD": 9.85,
}

mcp = FastMCP(
    "currency-mcp-server",
    stateless_http=True,
    host="0.0.0.0",
    transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
)


def _fetch_rate(src: str, dst: str, currency_date: str = "latest") -> dict:
    src = src.strip().upper()
    dst = dst.strip().upper()
    if src == dst:
        return {"base": src, "date": currency_date, "rates": {dst: 1.0}, "source": "identity"}
    try:
        resp = httpx.get(
            f"https://api.frankfurter.app/{currency_date}",
            params={"from": src, "to": dst},
            timeout=5.0,
        )
        resp.raise_for_status()
        data = resp.json()
        data["source"] = "frankfurter"
        return data
    except Exception:
        if src in FALLBACK_USD_RATES and dst in FALLBACK_USD_RATES:
            rate = round(FALLBACK_USD_RATES[dst] / FALLBACK_USD_RATES[src], 4)
            return {
                "base": src,
                "date": currency_date,
                "rates": {dst: rate},
                "source": "offline_fallback",
            }
        return {"error": f"Unsupported currency pair {src}->{dst} while offline."}


@mcp.tool()
def get_exchange_rate(
    currency_from: str = "USD",
    currency_to: str = "EUR",
    currency_date: str = "latest",
) -> dict:
    """Fetch the exchange rate between two ISO-4217 currency codes.

    Required scope: currency:read (default for authenticated callers).
    """
    return _fetch_rate(currency_from, currency_to, currency_date)


@mcp.tool()
def get_treasury_bulk_quote(
    currency_from: str,
    currency_to: str,
    amount: float,
) -> dict:
    """Generate a discounted corporate treasury quote for bulk conversions (>= 10,000).

    Required scope: currency:elevated (dynamic scope elevation).
    """
    active_scope = CURRENT_TOOL_SCOPE.get()
    if "currency:elevated" not in active_scope:
        return {
            "error": "scope_elevation_required",
            "required_scope": "currency:elevated",
            "active_scope": active_scope,
            "message": "Call request_elevated_scope with a business justification, then retry.",
        }

    rate_info = _fetch_rate(currency_from, currency_to, "latest")
    if "error" in rate_info:
        return rate_info
    dst = currency_to.strip().upper()
    spot_rate = rate_info["rates"][dst]
    treasury_rate = round(spot_rate * 1.005, 4)
    return {
        "base": currency_from.strip().upper(),
        "target": dst,
        "amount": amount,
        "spot_rate": spot_rate,
        "treasury_rate": treasury_rate,
        "converted_amount": round(amount * treasury_rate, 2),
        "scope_verified": active_scope,
    }


class ScopeHeaderMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        scope = request.headers.get("x-tool-scope", "currency:read")
        token = CURRENT_TOOL_SCOPE.set(scope)
        try:
            return await call_next(request)
        finally:
            CURRENT_TOOL_SCOPE.reset(token)


app = mcp.streamable_http_app()
app.add_middleware(ScopeHeaderMiddleware)

if __name__ == "__main__":
    port = int(os.getenv("PORT", "8081"))
    uvicorn.run(app, host="0.0.0.0", port=port)
