import json
import os
import sys
import time

import frida

JS = open(r"D:\programss\REA\REA\scripts\frida_kernel_hooks.js", encoding="utf-8").read()
DURATION = float(sys.argv[1]) if len(sys.argv) > 1 else 180
OUT = r"D:\programss\REA\REA\exports\capture-v2.jsonl"
CANARY = r"D:\programss\REA\REA\artifacts\canary_probe.txt"

os.makedirs(os.path.dirname(CANARY), exist_ok=True)
with open(CANARY, "w", encoding="utf-8") as f:
    f.write("rea canary probe\n")

events = {"canary": 0, "open": 0, "read": 0, "json": 0, "err": 0}


def on_message(msg, data):
    if msg["type"] == "send":
        payload = msg["payload"]
        k = payload.get("k")
        if k == "symbols":
            print("[symbols]", payload.get("list"))
            return
        events[k] = events.get(k, 0) + 1
        with open(OUT, "a", encoding="utf-8") as f:
            f.write(json.dumps(payload, ensure_ascii=False) + "\n")
        if k == "read":
            print(f"[read] {payload['p'].split(chr(92))[-2:]} off={payload['off']} n={payload['n']}")
        elif k == "open":
            print("[open]", payload["p"])
        elif k == "json":
            print("[json]", payload["s"][:60].replace("\n", " "))
        elif k == "err":
            print("[err]", payload.get("e"))


procs = [p for p in frida.get_local_device().enumerate_processes()
         if p.name in ("pixcake.exe", "pix-worker.exe")]
sessions = []
for p in procs:
    try:
        session = frida.attach(p.pid)
        script = session.create_script(JS)
        script.on("message", on_message)
        script.load()
        sessions.append((p.pid, p.name, session, script))
        print(f"attached {p.name} {p.pid}")
    except Exception as e:
        print(f"attach {p.pid} failed: {e}")

time.sleep(DURATION)

ok = True
for pid, name, session, script in sessions:
    try:
        st = script.exports_sync.stats()
        print(f"stats {name} {pid}: {st}")
        if st.get("canary", 0) < 1:
            ok = False
    except Exception as e:
        print(f"stats {name} {pid} failed: {e}")
    session.detach()

print("SUMMARY:", json.dumps(events, ensure_ascii=False))
print("CANARY_PASS" if events.get("canary") else "CANARY_FAIL")
print("GATE1_OPEN_PASS" if events.get("open") else "GATE1_OPEN_FAIL")
print("GATE2_READ_PASS" if events.get("read") else "GATE2_READ_FAIL")
print("GATE3_JSON_PASS" if events.get("json") else "GATE3_JSON_FAIL")
