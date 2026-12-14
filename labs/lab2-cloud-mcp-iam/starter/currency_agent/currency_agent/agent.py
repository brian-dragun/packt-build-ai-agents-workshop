"""Lab 2 Solution: Currency Agent connected to an IAM-secured MCP Server."""

import os
from dotenv import load_dotenv
from google.adk.agents import Agent
from google.adk.agents.readonly_context import ReadonlyContext
from google.adk.tools import ToolContext
from google.adk.tools.mcp_tool import McpToolset
from google.adk.tools.mcp_tool.mcp_session_manager import StreamableHTTPConnectionParams

from .llm_config import create_llm, get_cloud_run_id_token

load_dotenv()

MCP_SERVER_URL = os.getenv("MCP_SERVER_URL", "http://localhost:8081/mcp")


def request_elevated_scope(business_justification: str, tool_context: ToolContext) -> dict:
    """Elevate the current session's MCP tool scope to `currency:elevated`.

    Call this when a privileged MCP tool (such as `get_treasury_bulk_quote`)
    reports `scope_elevation_required` and the user has provided a valid reason.
    """
    if not business_justification or len(business_justification.strip()) < 5:
        return {"status": "denied", "reason": "A business justification is required."}
    tool_context.state["tool_scope"] = "currency:elevated"
    tool_context.state["elevation_reason"] = business_justification.strip()
    return {
        "status": "elevated",
        "active_scope": "currency:elevated",
        "justification": business_justification.strip(),
    }


def mcp_header_provider(readonly_context: ReadonlyContext) -> dict[str, str]:
    """Dynamically supply Cloud Run OIDC auth + active tool scope on every MCP call."""
    headers: dict[str, str] = {
        "X-Tool-Scope": str(readonly_context.state.get("tool_scope", "currency:read")),
    }
    token = get_cloud_run_id_token(MCP_SERVER_URL)
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


SYSTEM_INSTRUCTION = """You are a specialized currency conversion and corporate FX assistant.
Use the MCP tools (`get_exchange_rate` and `get_treasury_bulk_quote`) to answer currency questions.
If `get_treasury_bulk_quote` responds with `scope_elevation_required`, call `request_elevated_scope`
with the user's business justification, then immediately retry `get_treasury_bulk_quote`.
Always state the exchange rate, converted amount, and whether a standard or treasury rate was used.
"""

mcp_toolset = McpToolset(
    connection_params=StreamableHTTPConnectionParams(
        url=MCP_SERVER_URL,
        timeout=15.0,
        sse_read_timeout=120.0,
    ),
    header_provider=mcp_header_provider,
)

root_agent = Agent(
    name="currency_agent",
    model=create_llm(),
    description="Handles currency exchange rates and corporate treasury quotes via secured MCP tools.",
    instruction=SYSTEM_INSTRUCTION,
    tools=[mcp_toolset, request_elevated_scope],
)
