"""Synchronous bridge from the LangGraph nodes to the FastMCP server.

Each call starts the local MCP server over stdio, performs a protocol-level
tool call, and closes the session cleanly. No direct Python function imports
are used for MCP tools in the agent workflow.
"""

import asyncio
import json
import os
import sys
from typing import Any, Dict

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


REPOSITORY_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MCP_SERVER_SCRIPT = os.path.join(
    REPOSITORY_ROOT, "mcp_server", "tunisovereign_mcp.py"
)


async def _call_mcp_tool_async(
    tool_name: str, arguments: Dict[str, Any]
) -> Dict[str, Any]:
    """Open an MCP stdio session, invoke one tool, and return its structured data."""
    server_parameters = StdioServerParameters(
        command=sys.executable,
        args=[MCP_SERVER_SCRIPT],
        env=os.environ.copy(),
    )

    async with stdio_client(server_parameters) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()
            result = await session.call_tool(tool_name, arguments)

    if result.isError:
        messages = [
            block.text
            for block in result.content
            if getattr(block, "text", None)
        ]
        raise RuntimeError(
            f"MCP tool '{tool_name}' failed: "
            + ("; ".join(messages) or "unknown MCP server error")
        )

    structured_content = getattr(result, "structuredContent", None)
    if isinstance(structured_content, dict):
        return structured_content

    text_blocks = [
        block.text for block in result.content if getattr(block, "text", None)
    ]
    if len(text_blocks) == 1:
        try:
            decoded = json.loads(text_blocks[0])
            if isinstance(decoded, dict):
                return decoded
        except json.JSONDecodeError:
            pass

    raise RuntimeError(
        f"MCP tool '{tool_name}' returned no structured dictionary result."
    )


def call_mcp_tool(tool_name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
    """Synchronous entry point for LangGraph's synchronous node functions."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(_call_mcp_tool_async(tool_name, arguments))

    raise RuntimeError(
        "call_mcp_tool() cannot run inside an active asyncio event loop. "
        "Use the asynchronous MCP client from an async workflow instead."
    )
