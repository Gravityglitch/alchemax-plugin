"""HTTP API wrapper for alchemax-plugin MCP server."""

import asyncio
import json
import subprocess
import sys
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse

app = FastAPI(title="alchemax-plugin API")


# Load tools from server
def load_tools() -> dict[str, Any]:
    """Load available tools from MCP server."""
    tools = {}

    # Import and execute the tool registration code
    from alchemax_plugin import server as mcp_server

    return mcp_server.tools


@app.get("/")
def root():
    """API health check."""
    return {"status": "ok", "service": "alchemax-plugin"}


@app.get("/tools")
def list_tools():
    """List available tools."""
    tools = load_tools()
    return {
        "tools": list(tools.keys()),
        "count": len(tools),
    }


@app.post("/call/{tool_name}")
def call_tool(tool_name: str, arguments: dict[str, Any] = None):
    """Call a tool with arguments."""
    if arguments is None:
        arguments = {}

    try:
        from alchemax_plugin import server as mcp_server

        if tool_name not in mcp_server.tools:
            raise HTTPException(status_code=404, detail=f"Tool {tool_name} not found")

        # Get the function and call it
        func = getattr(mcp_server, tool_name, None)
        if not func:
            raise HTTPException(status_code=404, detail=f"Tool function {tool_name} not found")

        result = func(**arguments)
        return result
    except HTTPException:
        raise
    except Exception as e:
        return JSONResponse(
            status_code=500,
            content={"success": False, "error": str(e)},
        )


@app.get("/health")
def health():
    """Health check endpoint."""
    return {"status": "healthy"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=int(sys.argv[1] if len(sys.argv) > 1 else 8000))
