"""P3: 直接 hook Qt5Network!QLocalSocket::readData，抓 pix-worker 收到的报文。

上一轮 hook ReadFile/WriteFile 只看到日志文件写入，说明管道读走的是 OVERLAPPED
（ERROR_IO_PENDING，完成点在别处）。改用 Qt 自己的 readData 导出，能拿到已经读入
Qt 缓冲区的真实字节。

用法：
  python p3_worker_qt_ipc.py --pid 54668 --secs 120
产物：exports\\worker-ipc\\qtrw-<pid>.jsonl
"""
import json
import os
import sys
import time

import frida

OUTDIR = r"D:\programss\REA\REA\exports\worker-ipc"

JS = r"""
const MAX_REC = 2000;
let nrec = 0;
const seen = {};

function hexOf(buf, n, cap) {
  const parts = [];
  const lim = Math.min(n, cap);
  for (let i = 0; i < lim; i++) parts.push(("0" + buf.add(i).readU8().toString(16)).slice(-2));
  return parts.join(" ");
}
function txtOf(buf, n) {
  try { return buf.readUtf8String(Math.min(n, 400)); } catch (e) { return ""; }
}
function emit(o) {
  if (nrec++ > MAX_REC) return;
  send(o);
}

function hookExport(modName, expName, handler) {
  const m = Process.findModuleByName(modName);
  if (!m) return false;
  let p;
  try { p = m.getExportByName(expName); } catch (e) { return false; }
  try { Interceptor.attach(p, handler); return true; } catch (e) { return false; }
}

const hooked = [];

hooked.push("QLocalSocket::readData " + hookExport("Qt5Network.dll", "?readData@QLocalSocket@@MEAA_JPEAD_J@Z", {
  onEnter(args) { this.buf = args[1]; this.req = args[2].toInt64(); },
  onLeave(ret) {
    try {
      const n = ret.toInt64();
      if (n <= 0) return;
      const key = n + ":" + hexOf(this.buf, n, 16);
      if (seen[key]) { seen[key]++; return; }
      seen[key] = 1;
      emit({k: "local-read", n: n, req: this.req, hex: hexOf(this.buf, n, 256), text: txtOf(this.buf, n)});
    } catch (e) {}
  }
}));

hooked.push("QLocalSocket::bytesAvailable " + hookExport("Qt5Network.dll", "?bytesAvailable@QLocalSocket@@UEBA_JXZ", {
  onLeave(ret) { try { const n = ret.toInt64(); if (n > 0) emit({k: "avail", n: n}); } catch (e) {} }
}));

hooked.push("QLocalSocket::open " + hookExport("Qt5Network.dll", "?open@QLocalSocket@@UEAA_NV?$QFlags@W4OpenModeFlag@QIODevice@@@@@Z", {
  onEnter(args) { this.self = args[0]; },
  onLeave(ret) { emit({k: "open", ret: ret.toInt32()}); }
}));

hooked.push("QLocalSocket::close " + hookExport("Qt5Network.dll", "?close@QLocalSocket@@UEAAXXZ", {
  onEnter(args) { emit({k: "close"}); }
}));

send({k: "hooked", list: hooked.filter(function (s) { return s.indexOf(" false") < 0; })});
"""


def main():
    pid_arg = 54668
    secs = 120
    if "--pid" in sys.argv:
        pid_arg = int(sys.argv[sys.argv.index("--pid") + 1])
    if "--secs" in sys.argv:
        secs = int(sys.argv[sys.argv.index("--secs") + 1])

    os.makedirs(OUTDIR, exist_ok=True)
    device = frida.get_local_device()
    session = device.attach(pid_arg)
    out = os.path.join(OUTDIR, "qtrw-%d.jsonl" % pid_arg)
    fh = open(out, "w", encoding="utf-8")

    def on_message(msg, data):
        if msg["type"] != "send":
            print("MSG", msg.get("description"), flush=True)
            return
        p = msg["payload"]
        if p.get("k") == "hooked":
            print("HOOKED", p["list"], flush=True)
            return
        fh.write(json.dumps(p, ensure_ascii=False) + "\n")
        fh.flush()
        if p.get("k") in ("local-read", "open", "close"):
            print("HIT", p.get("k"), "n=", p.get("n"), (p.get("text") or "")[:120].replace("\n", "\\n"), flush=True)

    script = session.create_script(JS)
    script.on("message", on_message)
    script.load()
    print("ATTACHED", pid_arg, "->", out, flush=True)
    print("记录 %ds；请把「质感磨皮」从当前值再调一次（例如 42 -> 45），并切一次液化" % secs, flush=True)
    time.sleep(secs)
    fh.close()
    session.detach()
    print("DONE", out, flush=True)


if __name__ == "__main__":
    main()
