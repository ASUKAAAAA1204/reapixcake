"""P2-4：内存中 `"roi":[` 命中扫描，向前回溯到 JSON 起点，提取完整 effect 明文。"""
import json, sys, time
import frida

OUT = r"D:\programss\REA\REA\exports\p2-roi-hits.jsonl"
DURATION = float(sys.argv[1]) if len(sys.argv) > 1 else 45
PATTERN = "22 72 6f 69 22 3a 5b"   # "roi":[

JS = r"""
let sent = 0;
Process.enumerateRanges("rw-").forEach(function (r) {
  if (r.size > 300 * 1024 * 1024) return;
  try {
    Memory.scan(r.base, r.size, "%P%", {
      onMatch(address) {
        if (sent >= 600) return "stop";
        sent++;
        let buf = null;
        try { buf = address.sub(512).readByteArray(1600); } catch (e) {}
        send({ k: "hit", addr: address.toString(), buf: buf ? Array.from(new Uint8Array(buf)) : null });
      },
      onError(reason) {}
    });
  } catch (e) {}
});
"""

seen = set()
out = open(OUT, "w", encoding="utf-8")
def extract(core):
    """core 为以命中点为中心的数据，找最后一个 '{"Crop":{' 起点并做括号匹配。"""
    start = core.rfind(b'{"Crop":{')
    if start < 0:
        start = core.rfind(b'{"')
    if start < 0:
        return None
    data = core[start:]
    depth = 0
    in_str = esc = False
    for i, c in enumerate(data):
        if in_str:
            if esc:
                esc = False
            elif c == 0x5c:
                esc = True
            elif c == 0x22:
                in_str = False
        else:
            if c == 0x22:
                in_str = True
            elif c == 0x7b:
                depth += 1
            elif c == 0x7d:
                depth -= 1
                if depth == 0:
                    try:
                        s = data[:i+1].decode("utf-8")
                        json.loads(s)
                        return s
                    except Exception:
                        return None
    return None

def on_message(msg, data):
    if msg["type"] != "send":
        return
    p = msg["payload"]
    b = p.get("buf")
    if not b:
        return
    s = extract(bytes(b))
    if s and s not in seen:
        seen.add(s)
        out.write(json.dumps({"addr": p["addr"], "s": s}, ensure_ascii=False) + "\n")
        out.flush()
        print(f"[plain] len={len(s)} {s[:90]!r}")

for p in frida.get_local_device().enumerate_processes():
    if p.name in ("pixcake.exe", "pix-worker.exe"):
        try:
            s = frida.attach(p.pid)
            sc = s.create_script(JS.replace("%P%", PATTERN))
            sc.on("message", on_message)
            sc.load()
            print("attached", p.name, p.pid)
        except Exception as e:
            print("attach failed", p.pid, e)

time.sleep(DURATION)
out.close()
print(f"[总计] {len(seen)} -> {OUT}")
