"""最小安全 attach 自检：仅钩 CreateFileW/ReadFile（不改内部代码），验证 Frida attach 不会导致进程退出。"""
import json, sys, time
import frida

DURATION = float(sys.argv[1]) if len(sys.argv) > 1 else 12

JS = r"""
const k32 = Process.getModuleByName("kernel32.dll");
Interceptor.attach(k32.getExportByName("CreateFileW"), {
  onEnter(args) { try { this.p = args[0].readUtf16String(); } catch(e) { this.p = ""; } },
  onLeave(ret) { if (!ret.isNull() && ret.toInt32() !== -1) send({ k: "cf", p: this.p }); }
});
send({ k: "ready" });
"""

def on_message(m, d):
    if m["type"] == "send":
        print(json.dumps(m["payload"], ensure_ascii=False)[:200])
    else:
        print("ERR", m.get("stack") or m)

t = None
for p in frida.get_local_device().enumerate_processes():
    if p.name == "pixcake.exe":
        t = p
if not t:
    print("not running"); sys.exit(1)
s = frida.attach(t.pid)
sc = s.create_script(JS); sc.on("message", on_message); sc.load()
print("attached ok", t.pid)
time.sleep(DURATION)
try:
    send = None
    print("alive after sleep:", any(p.name == "pixcake.exe" for p in frida.get_local_device().enumerate_processes()))
finally:
    pass
