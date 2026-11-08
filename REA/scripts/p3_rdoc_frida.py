"""P3: 用 Frida spawn 预加载 renderdoc.dll，绕过 RenderDoc 自带注入器。

用法：
  python p3_rdoc_frida.py probe         # 只验证加载与 GetAPI，8 秒后退出
  python p3_rdoc_frida.py run           # 常驻，监听 exports/frames/p3/request.txt 触发抓帧
  python p3_rdoc_frida.py run --pid N   # 改为 attach 已有进程（不 spawn）

控制文件（相对 exports/frames/p3）：
  request.txt  出现即调用 TriggerCapture，处理后改名为 request.done.N
  stop.txt     出现即退出
"""
import json
import os
import sys
import time

import frida

EXE = r"D:\programss\REA\像素蛋糕\pixcake_2\pixcake.exe"
CWD = r"D:\programss\REA\像素蛋糕\pixcake_2"
RDOC = r"D:\programss\REA\tools\apps\renderdoc\PFiles\RenderDoc\renderdoc.dll"
OUTDIR = r"D:\programss\REA\REA\exports\frames\p3"
TPL = os.path.join(OUTDIR, "cake")
REQ = os.path.join(OUTDIR, "request.txt")
STOP = os.path.join(OUTDIR, "stop.txt")
STATUS = os.path.join(OUTDIR, "session-status.json")

JS = """
const RDOC_PATH = __RDOC__;
const TPL = __TPL__;
let api = null;

function loadRdoc() {
  const LL = new NativeFunction(
    Process.getModuleByName('kernel32.dll').getExportByName('LoadLibraryA'),
    'pointer', ['pointer']);
  const h = LL(Memory.allocUtf8String(RDOC_PATH));
  if (h.isNull()) { send({k: 'err', msg: 'LoadLibrary returned NULL'}); return; }
  const gp = Process.getModuleByName('renderdoc.dll').getExportByName('RENDERDOC_GetAPI');
  const g = new NativeFunction(gp, 'int', ['int', 'pointer']);
  const out = Memory.alloc(8);
  const ok = g(10600, out);
  api = out.readPointer();
  if (ok !== 1) { send({k: 'err', msg: 'GetAPI rc=' + ok}); return; }
  const setTmpl = new NativeFunction(api.add(11 * 8).readPointer(), 'void', ['pointer']);
  setTmpl(Memory.allocUtf8String(TPL));
  send({k: 'api', api: api.toString(), tmpl: TPL});
}

try { loadRdoc(); } catch (e) { send({k: 'err', msg: 'load: ' + e}); }

rpc.exports = {
  status() {
    return {api: api ? api.toString() : null};
  },
  trigger() {
    if (!api) return -1;
    const fn = new NativeFunction(api.add(15 * 8).readPointer(), 'uint32', []);
    return fn();
  },
  start() {
    if (!api) return -1;
    const fn = new NativeFunction(api.add(19 * 8).readPointer(), 'uint32', ['pointer', 'pointer']);
    return fn(ptr(0), ptr(0));
  },
  end() {
    if (!api) return -1;
    const fn = new NativeFunction(api.add(21 * 8).readPointer(), 'uint32', ['pointer', 'pointer']);
    return fn(ptr(0), ptr(0));
  }
};
"""


def build_js():
    return JS.replace("__RDOC__", json.dumps(RDOC)).replace("__TPL__", json.dumps(TPL))


def log(msg):
    print(msg, flush=True)


def write_status(d):
    os.makedirs(OUTDIR, exist_ok=True)
    with open(STATUS, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)


def on_message(msg, data):
    log("MSG " + json.dumps(msg, ensure_ascii=False))


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "probe"
    pid_arg = None
    if "--pid" in sys.argv:
        pid_arg = int(sys.argv[sys.argv.index("--pid") + 1])

    os.makedirs(OUTDIR, exist_ok=True)
    device = frida.get_local_device()

    if pid_arg is None:
        pid = device.spawn([EXE], cwd=CWD)
        session = device.attach(pid)
        log("SPAWNED %d" % pid)
    else:
        pid = pid_arg
        session = device.attach(pid)
        log("ATTACHED %d" % pid)

    script = session.create_script(build_js())
    script.on("message", on_message)
    script.load()
    if pid_arg is None:
        device.resume(pid)
        log("RESUMED %d" % pid)

    time.sleep(1)
    try:
        st = script.exports_sync.status()
    except Exception as e:
        log("STATUS_FAIL " + str(e))
        st = {}
    log("API STATUS " + json.dumps(st, ensure_ascii=False))

    if mode == "probe":
        time.sleep(7)
        alive = any(p.pid == pid for p in device.enumerate_processes())
        log("ALIVE %s" % alive)
        session.detach()
        return

    write_status({"pid": pid, "api": st.get("api"),
                  "template": TPL, "started": time.strftime("%H:%M:%S")})
    log("READY pid=%d watching %s" % (pid, REQ))

    n = 0
    while True:
        if os.path.exists(STOP):
            break
        if os.path.exists(REQ):
            try:
                label = open(REQ, encoding="utf-8").read().strip() or "frame"
            except Exception:
                label = "frame"
            try:
                rc = script.exports_sync.trigger()
                log("TRIGGER #%d rc=%s label=%s" % (n + 1, rc, label))
            except Exception as e:
                log("TRIGGER_FAIL " + str(e))
            os.replace(REQ, os.path.join(OUTDIR, "request.done.%d" % (n + 1)))
            n += 1
        time.sleep(0.5)

    session.detach()
    log("STOPPED after %d triggers" % n)


if __name__ == "__main__":
    main()
