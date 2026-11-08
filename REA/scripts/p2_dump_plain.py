import base64
import json
import os
import time

import frida

PATTERN = "7b 22 43 72 6f 70 22 3a 7b"
OUT = r"D:\programss\REA\REA\exports\effect-decrypted"

os.makedirs(OUT, exist_ok=True)

JS = r"""
const PATTERN = "%PATTERN%";
let sent = 0;
const MAX = 12;
Process.enumerateRanges("rw-").forEach(function (r) {
  if (r.size > 512 * 1024 * 1024) return;
  try {
    Memory.scan(r.base, r.size, PATTERN, {
      onMatch(address) {
        if (sent >= MAX) return "stop";
        try {
          const start = address;
          let chunk = null;
          try { chunk = start.readByteArray(1024 * 1024); }
          catch (e1) { try { chunk = start.readByteArray(256 * 1024); } catch (e2) {} }
          if (chunk) {
            sent++;
            send({ k: "json", addr: address.toString() }, chunk);
          }
        } catch (e) { send({ k: "err", e: String(e) }); }
      },
      onError(reason) {}
    });
  } catch (e) {}
});
send({ k: "done" });
"""


def brace_trim(s):
    depth = 0
    in_str = False
    esc = False
    for i, ch in enumerate(s):
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return s[: i + 1]
    return None


def on_message(msg, data):
    if msg["type"] != "send":
        return
    p = msg["payload"]
    if p.get("k") == "json":
        raw = bytes(data) if data else b""
        s = raw.decode("utf-8", "ignore")
        cut = brace_trim(s)
        if not cut or not cut.startswith("{"):
            print("skip (no balanced json)", p["addr"], len(s))
            return
        print(f"[json] {p['addr']} len={len(cut)} head={cut[:60]!r}")
        import hashlib
        h = hashlib.md5(cut.encode()).hexdigest()[:8]
        path = os.path.join(OUT, f"_mem-{len(cut)}-{h}.json")
        if os.path.exists(path):
            return
        with open(path, "w", encoding="utf-8") as f:
            f.write(cut)
        print("saved", path)
    elif p.get("k") == "err":
        print("err", p["e"])


js = JS.replace("%PATTERN%", PATTERN)
procs = [p for p in frida.get_local_device().enumerate_processes() if p.name == "pixcake.exe"]
for p in procs:
    try:
        session = frida.attach(p.pid)
        script = session.create_script(js)
        script.on("message", on_message)
        script.load()
        print("scanning", p.pid)
    except Exception as e:
        print("attach failed", p.pid, e)

time.sleep(50)
print("done")
