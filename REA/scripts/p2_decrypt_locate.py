"""P2-4：定位 effect.json 解密函数——ReadFile 返回后取调用栈 + 邻近内存扫描抓明文。"""
import json, sys, time
import frida

OUT = r"D:\programss\REA\REA\exports\p2-decrypt-locate.jsonl"
DURATION = float(sys.argv[1]) if len(sys.argv) > 1 else 45

JS = r"""
const K32 = Process.getModuleByName("kernel32.dll");
const pReadFile = K32.getExportByName("ReadFile");
const handles = new Map();
let nBacktrace = 0, nScan = 0;
const FILTER = /effect\.json$/i;

Interceptor.attach(Process.getModuleByName("kernel32.dll").getExportByName("CreateFileW"), {
  onEnter(args) { try { this.path = args[0].readUtf16String(); } catch (e) { this.path = ""; } },
  onLeave(ret) { try { if (!ret.isNull() && ret.toInt32() !== -1) handles.set(ret.toString(), this.path || ""); } catch (e) {} }
});

Interceptor.attach(pReadFile, {
  onEnter(args) { this.h = args[0].toString(); this.buf = args[1]; this.pn = args[3]; },
  onLeave(ret) {
    try {
      if (ret.toInt32() === 0) return;
      const path = handles.get(this.h) || "";
      if (!FILTER.test(path)) return;
      const n = this.pn.isNull() ? 0 : this.pn.readU32();
      if (nBacktrace < 24) {
        nBacktrace++;
        const frames = Thread.backtrace(this.context, Backtracer.ACCURATE).slice(0, 10).map(function (a) {
          const m = Process.findModuleByAddress(a);
          return m ? (m.name + "+0x" + a.sub(m.base).toString(16)) : a.toString();
        });
        send({ k: "bt", p: path, n: n, frames: frames, buf: this.buf.toString() });
      }
      if (nScan < 8) {
        nScan++;
        const bufp = this.buf;
        const start = ptr(bufp).sub(2 * 1024 * 1024);
        const size = 6 * 1024 * 1024;
        setTimeout(function () {
          try {
            Memory.scan(start, size, "7b 22 43 72 6f 70 22 3a", {
              onMatch(address) {
                let s = null;
                try { s = address.readUtf8String(400); } catch (e) {}
                send({ k: "near", p: path, addr: address.toString(), s: s });
              },
              onError(r) {}
            });
          } catch (e) { send({ k: "err", e: String(e) }); }
        }, 1);
      }
    } catch (e) { send({ k: "err", e: "leave:" + e }); }
  }
});
send({ k: "ready" });
"""

lines = open(OUT, "w", encoding="utf-8")
def on_message(msg, data):
    if msg["type"] != "send":
        return
    p = msg["payload"]
    print(json.dumps(p, ensure_ascii=False)[:400])
    lines.write(json.dumps(p, ensure_ascii=False) + "\n")
    lines.flush()

for p in frida.get_local_device().enumerate_processes():
    if p.name in ("pixcake.exe", "pix-worker.exe"):
        try:
            s = frida.attach(p.pid)
            sc = s.create_script(JS)
            sc.on("message", on_message)
            sc.load()
            print("attached", p.name, p.pid)
        except Exception as e:
            print("attach failed", p.pid, e)

time.sleep(DURATION)
lines.close()
print("done ->", OUT)
