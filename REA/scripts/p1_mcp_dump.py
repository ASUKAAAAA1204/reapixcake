#!/usr/bin/env python3
"""P1-1: dump pixcake-mcp MCP tool schema over stdio (newline-delimited JSON-RPC)."""
import json
import os
import subprocess
import threading
import queue
import sys

EXE = r"D:\programss\REA\像素蛋糕\pixcake_2\pixcake-mcp.exe"
OUT_DIR = r"D:\programss\REA\REA\exports"
STDERR_LOG = os.path.join(OUT_DIR, "mcp-stderr.log")
SCHEMA_OUT = os.path.join(OUT_DIR, "mcp-schema.json")

os.makedirs(OUT_DIR, exist_ok=True)

proc = subprocess.Popen(
    [EXE],
    stdin=subprocess.PIPE,
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
    cwd=os.path.dirname(EXE),
    bufsize=0,
)

msgs = queue.Queue()
buffer = []


def reader():
    for raw in iter(proc.stdout.readline, b""):
        line = raw.decode("utf-8", "replace").strip()
        if not line:
            continue
        buffer.append(line)
        joined = "\n".join(buffer)
        try:
            obj = json.loads(joined)
        except Exception:
            continue
        buffer.clear()
        msgs.put(obj)


def err_reader():
    with open(STDERR_LOG, "w", encoding="utf-8") as f:
        for raw in iter(proc.stderr.readline, b""):
            f.write(raw.decode("utf-8", "replace"))
            f.flush()


threading.Thread(target=reader, daemon=True).start()
threading.Thread(target=err_reader, daemon=True).start()


def send(obj):
    data = json.dumps(obj, ensure_ascii=False) + "\n"
    proc.stdin.write(data.encode("utf-8"))
    proc.stdin.flush()


def recv(timeout=15):
    try:
        return msgs.get(timeout=timeout)
    except queue.Empty:
        return None


def rpc(method, params=None, rid=1, timeout=20):
    body = {"jsonrpc": "2.0", "id": rid, "method": method}
    if params is not None:
        body["params"] = params
    send(body)
    deadline = time.time() + timeout
    while time.time() < deadline:
        m = recv(timeout=2)
        if m is None:
            continue
        if m.get("id") == rid:
            return m
    return None


import time  # noqa: E402  (kept after helpers for clarity)

init = rpc(
    "initialize",
    {
        "protocolVersion": "2024-11-05",
        "capabilities": {},
        "clientInfo": {"name": "rea-probe", "version": "1.0"},
    },
    rid=1,
)
send({"jsonrpc": "2.0", "method": "notifications/initialized"})

all_tools = []
cursor = None
rid = 2
raw_responses = []
while True:
    params = {"cursor": cursor} if cursor else {}
    resp = rpc("tools/list", params, rid=rid)
    rid += 1
    if resp is None:
        print("tools/list failed or timed out", file=sys.stderr)
        break
    raw_responses.append(resp)
    if resp.get("error"):
        print("tools/list error: " + json.dumps(resp["error"], ensure_ascii=False), file=sys.stderr)
        break
    result = resp.get("result") or {}
    all_tools.extend(result.get("tools") or [])
    cursor = result.get("nextCursor")
    if not cursor:
        break

payload = {
    "initialize_response": init,
    "tool_count": len(all_tools),
    "tools": all_tools,
    "raw_tools_list_responses": raw_responses,
}
with open(SCHEMA_OUT, "w", encoding="utf-8") as f:
    json.dump(payload, f, ensure_ascii=False, indent=2)

print(f"tool_count={len(all_tools)} -> {SCHEMA_OUT}")
print("names: " + ", ".join(t.get("name", "?") for t in all_tools))

proc.stdin.close()
try:
    proc.wait(timeout=5)
except Exception:
    proc.kill()
