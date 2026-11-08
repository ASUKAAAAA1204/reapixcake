"""P2-4：扫描进程内存中成形的 effect 明文 JSON（`{"Crop":{` 起始），提取完整对象并与密文长度配对。"""
import json, sys, time, re
import frida

OUT = r"D:\programss\REA\REA\exports\p2-plain-dump.jsonl"
PATTERN = "7b 22 43 72 6f 70 22 3a 7b"   # {"Crop":{
DURATION = float(sys.argv[1]) if len(sys.argv) > 1 else 60
MAXHITS = 400

JS = r"""
const PATTERN = "%PATTERN%";
let sent = 0;
Process.enumerateRanges("rw-").forEach(function (r) {
  if (r.size > 400 * 1024 * 1024) return;
  try {
    Memory.scan(r.base, r.size, PATTERN, {
      onMatch(address) {
        if (sent >= %MAXHITS%) return "stop";
        sent++;
        let buf = null;
        try { buf = address.readByteArray(2048); } catch (e) { }
        send({ k: "hit", addr: address.toString(), buf: buf ? Array.from(new Uint8Array(buf)) : null });
      },
      onError(reason) {}
    });
  } catch (e) { }
});
send({ k: "done", n: sent });
"""

def extract(data):
    """从起始位置做花括号匹配，返回完整 JSON 字符串或 None。"""
    if not data or data[0] != 0x7b:
        return None
    depth = 0
    i = 0
    in_str = False
    esc = False
    while i < len(data):
        c = data[i]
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
                        s = bytes(data[:i+1]).decode("utf-8")
                        json.loads(s)
                        return s
                    except Exception:
                        return None
        i += 1
    return None

seen = set()
out = open(OUT, "w", encoding="utf-8")
found = []

def on_message(msg, data):
    if msg["type"] != "send":
        return
    p = msg["payload"]
    if p.get("k") == "hit":
        s = extract(p.get("buf"))
        if s and s not in seen:
            seen.add(s)
            found.append(s)
            out.write(json.dumps({"addr": p["addr"], "s": s}, ensure_ascii=False) + "\n")
            out.flush()
            print(f"[plain] {p['addr']} len={len(s)} head={s[:70]!r}")
    elif p.get("k") == "done":
        print(f"[scan_done] hits={p.get('n')}")

script_js = JS.replace("%PATTERN%", PATTERN).replace("%MAXHITS%", str(MAXHITS))
procs = [p for p in frida.get_local_device().enumerate_processes() if p.name in ("pixcake.exe", "pix-worker.exe")]
for p in procs:
    try:
        s = frida.attach(p.pid)
        sc = s.create_script(script_js)
        sc.on("message", on_message)
        sc.load()
        print("scanning", p.name, p.pid)
    except Exception as e:
        print("attach failed", p.pid, e)

time.sleep(DURATION)
out.close()
print(f"[总计] 去重明文 {len(found)} 条，落盘 {OUT}")
