"""P4-4：运行期内存扫描鉴权头格式（只读，不注入逻辑；输出脱敏）。"""
import json, re, time
import frida

OUT = r"D:\programss\REA\REA\exports\p4-auth-header-hits.jsonl"
PATTERNS = {
    "auth_ascii": "41 75 74 68 6f 72 69 7a 61 74 69 6f 6e",
    "auth_utf16": "00 41 00 75 00 74 00 68 00 6f 00 72 00 69 00 7a 00 61 00 74 00 69 00 6f 00 6e",
    "bearer": "42 65 61 72 65 72 20",
    "x_token": "58 2d 54 6f 6b 65 6e",
    "sign_type": "73 69 67 6e 5f 74 79 70 65",
    "device_id": "64 65 76 69 63 65 5f 69 64",
}
MAX_PER = 3

JS = r"""
const P = %P%;
const OUT = {};
for (const k in P) {
  let n = 0;
  try {
    Process.enumerateRanges("rw-").forEach(function (r) {
      if (n >= %MAX% || r.size > 700 * 1024 * 1024) return;
      try {
        Memory.scan(r.base, r.size, P[k], {
          onMatch(a) {
            if (n >= %MAX%) return "stop";
            n++;
            let s = null;
            try { s = a.sub(24).readUtf8String(220); } catch (e) {}
            send({ k: "hit", pat: k, addr: a.toString(), s: s });
          },
          onError() {}
        });
      } catch (e) {}
    });
  } catch (e) { send({ k: "err", pat: k, e: String(e) }); }
}
send({ k: "done" });
"""


def redact(s):
    if not s:
        return s
    s = re.sub(r"[A-Fa-f0-9]{32,}", "<HEX>", s)
    s = re.sub(r"[A-Za-z0-9+/_=-]{40,}", "<B64>", s)
    return s[:200]


def main():
    js = JS.replace("%P%", json.dumps(PATTERNS)).replace("%MAX%", str(MAX_PER))
    out = open(OUT, "w", encoding="utf-8")

    def on_msg(msg, _data):
        if msg["type"] != "send":
            return
        p = msg["payload"]
        if p.get("k") == "hit":
            p["s"] = redact(p.get("s"))
            print(p)
            out.write(json.dumps(p, ensure_ascii=False) + "\n")
        elif p.get("k") == "done":
            print("[done]")
        else:
            print(p)

    for proc in frida.get_local_device().enumerate_processes():
        if proc.name == "pixcake.exe":
            s = frida.attach(proc.pid)
            sc = s.create_script(js)
            sc.on("message", on_msg)
            sc.load()
            print("attached", proc.pid)
    time.sleep(25)
    out.close()
    print("->", OUT)


main()
