import json
import sys
import time

import frida

JS = open(r"D:\programss\REA\REA\scripts\frida_hooks.js", encoding="utf-8").read()
DURATION = float(sys.argv[1]) if len(sys.argv) > 1 else 120
OUT = r"D:\programss\REA\REA\exports\runtime-capture.jsonl"


def on_message(msg, data):
    if msg["type"] == "send":
        payload = msg["payload"]
        if payload.get("k") == "json":
            with open(OUT, "a", encoding="utf-8") as f:
                f.write(json.dumps(payload, ensure_ascii=False) + "\n")
            print("[json]", payload.get("s", "")[:80].replace("\n", " "))
        elif payload.get("k") in ("open", "read", "name"):
            with open(OUT, "a", encoding="utf-8") as f:
                f.write(json.dumps(payload, ensure_ascii=False) + "\n")
            print("[" + payload["k"] + "]", payload.get("p"), payload.get("n", ""))
        elif payload.get("k") == "err":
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
for pid, name, session, script in sessions:
    try:
        print(f"stats {name} {pid}:", script.exports_sync.stats())
    except Exception:
        pass
    session.detach()
print("done")
