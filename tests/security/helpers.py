import json

import httpx

MCP_PATH = "/mcp/"
_HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}


async def call_tool(
    client: httpx.AsyncClient, key: str | None, name: str, args: dict
) -> tuple[int, object]:
    """POST a JSON-RPC tools/call to the MCP endpoint. Returns (http_status, payload).

    payload: the 401 JSON body; for tool errors the JSON parsed from the error text;
    for successes the tool's structured result (list results unwrapped from {"result": ...}).
    """
    headers = dict(_HEADERS)
    if key is not None:
        headers["X-API-Key"] = key
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": name, "arguments": args},
    }
    resp = await client.post(MCP_PATH, headers=headers, content=json.dumps(body))
    if resp.status_code != 200:
        return resp.status_code, resp.json()
    result = resp.json()["result"]
    if result.get("isError"):
        text = result["content"][0]["text"]  # SDK prefixes "Error executing tool X: "
        return 200, json.loads(text[text.index("{") :])
    payload = result.get("structuredContent")
    if payload is None:
        payload = json.loads(result["content"][0]["text"])
    if isinstance(payload, dict) and set(payload) == {"result"}:
        payload = payload["result"]
    return 200, payload
