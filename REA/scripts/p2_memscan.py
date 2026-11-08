import json
import sys
import time

import frida

PATTERNS = {
    "AlgoVersion": "41 6c 67 6f 56 65 72 73 69 6f 6e",
    "EffectParams": "45 66 66 65 63 74 50 61 72 61 6d 73",
    "effectName": "65 66 66 65 63 74 4e 61 6d 65",
}

JS = r"""
const PATTERNS = %PATTERNS%;
let hitsSent = 0;
const MAX_HITS = 6;

function dump(addr, before, len) {
  try {
    const start = addr.sub(before);
    const bytes = start.readByteArray(len);
    return Array.from(new Uint8Array(bytes));
  } catch (e) { return null; }
}

for (const name in PATTERNS) {
  const pat = PATTERNS[name];
  Process.enumerateRanges("rw-").forEach(function (r) {
    if (r.size > 512 * 1024 * 1024) return;
    try {
      Memory.scan(r.base, r.size, pat, {
        onMatch(address) {
          if (hitsSent >= MAX_HITS) return "stop";
          hitsSent++;
          send({ k: "hit", pat: name, addr: address.toString(), bytes: dump(address, 96, 768) });
        },
        onError(reason) {}
      });
    } catch (e) {}
  });
}
send({ k: "scan_done" });
"""


def on_message(msg, data):
    if msg["type"] != "send":
        return
    p = msg["payload"]
    if p.get("k") == "hit":
        print(f"[hit] {p['pat']} @ {p['addr']}")
        b = p.get("bytes") or []
        print("  hex:", " ".join(f"{x:02x}" for x in b[:160]))
        txt = "".join(chr(x) if 32 <= x < 127 else "." for x in b)
        print("  txt:", txt[:400])
        with open(r"D:\programss\REA\REA\exports\memscan-hits.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")
    elif p.get("k") == "scan_done":
        print("[scan_done]")


pats = "{" + ",".join(f'"{k}":"{v}"' for k, v in PATTERNS.items()) + "}"
js = JS.replace("%PATTERNS%", pats)

procs = [p for p in frida.get_local_device().enumerate_processes()
         if p.name in ("pixcake.exe", "pix-worker.exe")]
for p in procs:
    try:
        session = frida.attach(p.pid)
        script = session.create_script(js)
        script.on("message", on_message)
        script.load()
        print("scanning", p.name, p.pid)
    except Exception as e:
        print("attach failed", p.pid, e)

time.sleep(45)
print("done")
