#!/usr/bin/env python3
"""P1-4: connect to CEF DevTools (CDP) and probe the embedded web page."""
import json
import time
import urllib.request
from websockets.sync.client import connect

ENDPOINT = "http://127.0.0.1:9004/json"
OUT = r"D:\programss\REA\REA\exports\cdp-probe.json"


def get_targets():
    with urllib.request.urlopen(ENDPOINT, timeout=5) as r:
        return json.loads(r.read().decode("utf-8"))


def main():
    targets = get_targets()
    page = next((t for t in targets if t.get("type") == "page" and t.get("url", "").startswith("http")), targets[0])

    result = {"target": page, "evaluations": {}}
    with connect(page["webSocketDebuggerUrl"], open_timeout=8, close_timeout=3, max_size=None) as ws:
        state = {"rid": 0}

        def call(method, params=None, timeout=10):
            state["rid"] += 1
            rid = state["rid"]
            ws.send(json.dumps({"id": rid, "method": method, "params": params or {}}))
            deadline = time.time() + timeout
            while time.time() < deadline:
                try:
                    msg = json.loads(ws.recv(timeout=2))
                except TimeoutError:
                    continue
                if msg.get("id") == rid:
                    return msg
            return None

        call("Runtime.enable")
        call("Page.enable")

        exprs = {
            "location": "location.href",
            "title": "document.title",
            "qt_globals": "JSON.stringify(Object.keys(window).filter(k=>/qt|bridge|channel|rpc|call/i.test(k)))",
            "qt_type": "typeof window.qt",
            "qt_keys": "window.qt ? JSON.stringify(Object.keys(window.qt)) : 'no qt'",
            "callbridge_type": "typeof window.CallBridge",
            "callbridge_keys": "window.CallBridge ? JSON.stringify(Object.keys(window.CallBridge).slice(0,80)) : 'no CallBridge'",
            "webchannel_transport": "window.qt && window.qt.webChannelTransport ? JSON.stringify(Object.keys(window.qt.webChannelTransport)) : 'none'",
            "local_storage_keys": "JSON.stringify(Object.keys(localStorage).slice(0,50))",
            "scripts": "JSON.stringify(Array.from(document.scripts).map(s=>s.src).filter(Boolean))",
        }
        for name, expr in exprs.items():
            r = call("Runtime.evaluate", {"expression": expr, "returnByValue": True})
            try:
                val = r["result"]["result"].get("value")
            except Exception:
                val = r
            result["evaluations"][name] = val

    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(json.dumps(result["evaluations"], ensure_ascii=False, indent=2)[:3000])


if __name__ == "__main__":
    main()
