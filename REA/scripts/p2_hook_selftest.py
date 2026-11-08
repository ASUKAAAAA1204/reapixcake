"""P2-4：Hook 自检——统计 15s 内主/worker 进程的 CreateFileW/ReadFile 调用，确认钩子有效且文件名匹配规则正确。"""
import json, sys, time
import frida

DURATION = float(sys.argv[1]) if len(sys.argv) > 1 else 15

JS = r"""
const K32 = Process.getModuleByName("kernel32.dll");
const handles = new Map();
let opened = 0;
Interceptor.attach(K32.getExportByName("CreateFileW"), {
  onEnter(args) {
    try { this.p = args[0].readUtf16String(); } catch (e) { this.p = null; }
    opened++;
  },
  onLeave(ret) {
    try { if (this.p && !ret.isNull() && ret.toInt32() !== -1) handles.set(ret.toString(), this.p); } catch (e) {}
  }
});
Interceptor.attach(K32.getExportByName("ReadFile"), {
  onLeave(ret) {
    try {
      const p = handles.get(this.h ? this.h.toString() : "");
      if (p) send({ k: "read", p: p });
    } catch (e) {}
  },
  onEnter(args) { this.h = args[0]; }
});
"""

counts = {}
def on_message(msg, data):
    if msg["type"] != "send":
        return
    p = msg["payload"].get("p") or ""
    key = p if len(p) < 120 else p[-60:]
    counts[key] = counts.get(key, 0) + 1

for pr in frida.get_local_device().enumerate_processes():
    if pr.name in ("pixcake.exe", "pix-worker.exe"):
        try:
            s = frida.attach(pr.pid)
            sc = s.create_script(JS)
            sc.on("message", on_message)
            sc.load()
            print("attached", pr.name, pr.pid)
        except Exception as e:
            print("attach failed", pr.pid, e)

time.sleep(DURATION)
print(f"[读取事件] {sum(counts.values())} 次，不同路径 {len(counts)}")
for k, v in sorted(counts.items(), key=lambda t: -t[1])[:25]:
    print(f"   {v:5d}  {k}")
