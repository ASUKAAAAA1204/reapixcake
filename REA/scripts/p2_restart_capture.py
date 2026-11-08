"""P2-4：重启客户端并在启动阶段尽早附加，抓 effect.json 读取调用栈（定位解密函数）。"""
import json, os, subprocess, sys, time
import frida

EXE = r"D:\programss\REA\像素蛋糕\pixcake_2\pixcake.exe"
OUT = r"D:\programss\REA\REA\exports\p2-decrypt-locate.jsonl"
DURATION = float(sys.argv[1]) if len(sys.argv) > 1 else 90

JS = r"""
const K32 = Process.getModuleByName("kernel32.dll");
const pReadFile = K32.getExportByName("ReadFile");
const handles = new Map();
let nb = 0, ns = 0;
const FILTER = /effect\.json$/i;

Interceptor.attach(K32.getExportByName("CreateFileW"), {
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
      if (nb < 30) {
        nb++;
        const frames = Thread.backtrace(this.context, Backtracer.ACCURATE).slice(0, 12).map(function (a) {
          const m = Process.findModuleByAddress(a);
          return m ? (m.name + "+0x" + a.sub(m.base).toString(16)) : a.toString();
        });
        send({ k: "bt", p: path, n: n, frames: frames, buf: this.buf.toString() });
      }
      if (ns < 4) {
        ns++;
        const b = this.buf;
        setTimeout(function () {
          try {
            Memory.scan(ptr(b).sub(2 * 1024 * 1024), 6 * 1024 * 1024, "7b 22 43 72 6f 70 22 3a", {
              onMatch(address) {
                let s = null; try { s = address.readUtf8String(300); } catch (e) {}
                send({ k: "near", p: path, addr: address.toString(), s: s });
              }, onError(r) {}
            });
          } catch (e) {}
        }, 1);
      }
    } catch (e) { send({ k: "err", e: "leave:" + e }); }
  }
});
"""

f = open(OUT, "w", encoding="utf-8")
def on_message(msg, data):
    if msg["type"] != "send":
        return
    p = msg["payload"]
    print(json.dumps(p, ensure_ascii=False)[:500])
    f.write(json.dumps(p, ensure_ascii=False) + "\n"); f.flush()

print("[重启] 结束现有进程")
subprocess.run(["taskkill", "/F", "/IM", "pixcake.exe", "/T"], capture_output=True)
time.sleep(1)
print("[启动]", EXE)
subprocess.Popen(["explorer.exe", EXE])   # 通过 explorer 启动，避免被沙箱作业对象回收

deadline = time.time() + 40
pid = None
while time.time() < deadline:
    try:
        for p in frida.get_local_device().enumerate_processes():
            if p.name == "pixcake.exe":
                pid = p.pid
                break
    except Exception:
        pass
    if pid:
        break
    time.sleep(0.2)

print("[附加] pixcake pid =", pid)
session = None
if pid:
    for _ in range(20):
        try:
            session = frida.attach(pid)
            break
        except Exception as e:
            time.sleep(0.3)
if session:
    sc = session.create_script(JS)
    sc.on("message", on_message)
    sc.load()
    print("[附加成功]")

# 同时附加 worker（若已出现）
for p in frida.get_local_device().enumerate_processes():
    if p.name == "pix-worker.exe":
        try:
            s = frida.attach(p.pid)
            s2 = s.create_script(JS)
            s2.on("message", on_message)
            s2.load()
            print("[附加 worker]", p.pid)
        except Exception as e:
            print("[worker 附加失败]", p.pid, e)

time.sleep(DURATION)
f.close()
print("done ->", OUT)
