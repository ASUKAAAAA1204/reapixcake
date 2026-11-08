"""P2-4：安全方案（不改内部代码）——钩 ReadFile，识别 effect.json，
在返回后按时间梯度轮询读缓冲附近内存，寻找 `{"Crop":` 开头的明文 JSON，并检测原地变化。"""
import json, sys, time
import frida

OUT = r"D:\programss\REA\REA\exports\p2-poll-capture.jsonl"
DURATION = float(sys.argv[1]) if len(sys.argv) > 1 else 240

JS = r"""
const K32 = Process.getModuleByName("kernel32.dll");
const pReadFile = K32.getExportByName("ReadFile");
const handles = new Map();
const FILTER = /effect\.json$/i;
const PATTERN = "7b 22 43 72 6f 70 22 3a";   // {"Crop":
const DELAYS = [0, 5, 20, 60, 150, 350, 700];
const seen = new Set();
let watched = 0;

Interceptor.attach(K32.getExportByName("CreateFileW"), {
  onEnter(args) { try { this.path = args[0].readUtf16String(); } catch(e) { this.path = ""; } },
  onLeave(ret) { try { if (!ret.isNull() && ret.toInt32() !== -1) handles.set(ret.toString(), this.path || ""); } catch(e) {} }
});

function scanOnce(tag, buf, n, path) {
  try {
    const first = buf.readByteArray(Math.min(n, 160));
    const hex = first ? Array.from(new Uint8Array(first)).map(x => x.toString(16).padStart(2,"0")).join("") : "";
    send({ k: "buf", tag: tag, p: path, n: n, hex: hex });
  } catch(e) { send({ k: "err", e: "bufread:" + e }); }
  const start = ptr(buf).sub(128 * 1024);
  const size = 384 * 1024;
  try {
    Memory.scan(start, size, PATTERN, {
      onMatch(address) {
        const key = address.toString();
        if (seen.has(key)) return;
        seen.add(key);
        let s = null;
        try { s = address.readUtf8String(600); } catch(e) {}
        send({ k: "hit", tag: tag, p: path, addr: key, s: s });
      },
      onError(r) {}
    });
  } catch(e) { send({ k: "err", e: "scan:" + e }); }
}

Interceptor.attach(pReadFile, {
  onEnter(args) { this.h = args[0].toString(); this.buf = args[1]; this.pn = args[3]; },
  onLeave(ret) {
    try {
      if (ret.toInt32() === 0) return;
      const path = handles.get(this.h) || "";
      if (!FILTER.test(path)) return;
      const n = this.pn.isNull() ? 0 : this.pn.readU32();
      if (n === 0) return;
      if (watched >= 25) return;
      watched++;
      const buf = this.buf, pp = path;
      send({ k: "read", p: path, n: n, buf: buf.toString() });
      DELAYS.forEach(function (d) { setTimeout(function () { scanOnce("t" + d, buf, n, pp); }, d); });
    } catch (e) { send({ k: "err", e: "leave:" + e }); }
  }
});
send({ k: "ready" });
"""

lines = open(OUT, "w", encoding="utf-8")
def on_message(msg, data):
    if msg["type"] != "send":
        print("script error:", msg.get("stack") or msg); return
    p = msg["payload"]
    print(json.dumps(p, ensure_ascii=False)[:400])
    lines.write(json.dumps(p, ensure_ascii=False) + "\n"); lines.flush()

t = None
for p in frida.get_local_device().enumerate_processes():
    if p.name == "pixcake.exe":
        t = p
if not t:
    print("pixcake.exe 未运行"); sys.exit(1)
s = frida.attach(t.pid)
sc = s.create_script(JS); sc.on("message", on_message); sc.load()
print("attached", t.pid)
time.sleep(DURATION)
lines.close()
print("done ->", OUT)
