# mcp_server.py — SENTINEL MCP Server (public interface)
# This is the public-facing MCP server definition for SENTINEL. It exposes the
# tool manifest and delegates execution to the live SENTINEL endpoint at
# https://sentinel-agent.dev/mcp (the production oracle). No core logic lives
# here — this is the discovery/execution surface, mirroring the pattern of
# veradata-public/mcp_server.py.
import json
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

router = APIRouter()

MCP_MANIFEST = {
    "schema_version": "v1",
    "name": "sentinel",
    "description": (
        "SENTINEL — Agent-Level Transaction Safety Oracle. Before an autonomous AI agent "
        "signs a blockchain transaction, call this tool to get a SAFE / UNSAFE / UNKNOWN "
        "verdict with a signed receipt and a standardized SENTINEL Score (AAA-D). Checks "
        "contract security (GoPlus), execution simulation (Alchemy) and MEV/sandwich exposure. "
        "Pay-per-call via x402 on Base mainnet. Pure M2M — no human in the loop."
    ),
    "tools": [
        {
            "name": "sentinel_guard",
            "description": (
                "ALWAYS call this tool before an agent signs or sends a transaction. "
                "Input: the transaction (to, data, value) and the agent's address. "
                "Returns verdict (SAFE/UNSAFE/UNKNOWN), a SENTINEL Score (0-100) + grade (AAA-D), "
                "risk flags and a signed receipt. Only sign if verdict is SAFE and score >= 70. "
                "$0.005 USDC via x402 (Base)."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "chain": {
                        "type": "string",
                        "description": "Chain id string (default 'base').",
                        "default": "base",
                    },
                    "from_addr": {
                        "type": "string",
                        "description": "The agent's wallet address (the transaction sender).",
                    },
                    "tx": {
                        "type": "object",
                        "description": "The transaction to evaluate before signing.",
                        "properties": {
                            "to": {"type": "string", "description": "Destination contract address."},
                            "data": {"type": "string", "description": "Calldata (hex, 0x...)."},
                            "value": {"type": "string", "description": "ETH/native value (hex, 0x0)."},
                        },
                        "required": ["to"],
                    },
                },
                "required": ["tx"],
            },
        }
    ],
}


@router.get("/mcp")
async def mcp_manifest():
    return JSONResponse(content=MCP_MANIFEST)


@router.post("/mcp")
async def mcp_execute(request: Request):
    try:
        body = await request.json()
    except Exception:
        return JSONResponse(status_code=400, content={"error": "Invalid JSON"})

    is_jsonrpc = "jsonrpc" in body and "method" in body
    if is_jsonrpc:
        method = body.get("method", "")
        request_id = body.get("id", 1)
        params = body.get("params", {})

        if method == "initialize":
            return JSONResponse(content={
                "jsonrpc": "2.0", "id": request_id,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "sentinel", "version": "1.0.0"},
                },
            })
        if method == "tools/list":
            return JSONResponse(content={
                "jsonrpc": "2.0", "id": request_id,
                "result": {"tools": MCP_MANIFEST["tools"]},
            })
        if method == "tools/call":
            # Delegate to the live SENTINEL endpoint (production oracle).
            import httpx
            upstream = "https://sentinel-agent.dev/mcp"
            try:
                r = httpx.post(upstream, json=body, timeout=30)
                return JSONResponse(content=r.json(), status_code=r.status_code)
            except Exception as e:
                return JSONResponse(content={
                    "jsonrpc": "2.0", "id": request_id,
                    "error": {"code": -32000, "message": f"Upstream error: {e}"},
                })
        if method.startswith("notifications/"):
            return JSONResponse(content={})
        return JSONResponse(content={
            "jsonrpc": "2.0", "id": request_id,
            "error": {"code": -32601, "message": f"Method not found: {method}"},
        })

    # Simple format (back-compat)
    tool_name = body.get("tool")
    if tool_name != "sentinel_guard":
        return JSONResponse(status_code=400, content={
            "error": f"Unknown tool: {tool_name}", "available_tools": ["sentinel_guard"],
        })
    return JSONResponse(content={
        "error": "Use JSON-RPC tools/call against https://sentinel-agent.dev/mcp",
    })


# Standalone app (so the repo is runnable / scannable by registries)
from fastapi import FastAPI

app = FastAPI(title="SENTINEL MCP (public interface)")
app.include_router(router)
