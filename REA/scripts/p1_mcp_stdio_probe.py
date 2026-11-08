# -*- coding: utf-8 -*-
"""直接与本地 pixcake-mcp.exe 做 stdio JSON-RPC 握手，列出工具清单。"""
import json
import subprocess
import sys
import time

EXE = r"D:\programss\REA\像素蛋糕\pixcake_2\pixcake-mcp.exe"

msgs = [
    {"jsonrpc": "2.0", "id": 1, "method": "initialize",
     "params": {"protocolVersion": "2024-11-05", "capabilities": {},
                "clientInfo": {"name": "rea-probe", "version": "0.1"}}},
    {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}},
    {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
]

p = subprocess.Popen([EXE], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                     stderr=subprocess.PIPE, text=True, bufsize=1)
for m in msgs:
    p.stdin.write(json.dumps(m, ensure_ascii=False) + "\n")
    p.stdin.flush()
    time.sleep(0.6)

t0 = time.time()
out = []
while time.time() - t0 < 8:
    line = p.stdout.readline()
    if not line:
        break
    out.append(line.strip())
    if '"id": 2' in line or '"id":2' in line:
        break

p.terminate()
print("RESPONSES:", len(out))
for line in out:
    print(line[:4000])
print("STDERR:", p.stderr.read()[:2000] if p.stderr else "")
