"""P3: hook pix-worker 的文件/管道读写，抓 UI -> worker 的 IPC 报文。

思路：pix-worker 通过 QLocalSocket（命名管道 PixCake-qt_pro-pix-*）接收主进程消息，
Qt5Network 内部最终调用 KernelBase 的 ReadFile / WriteFile（异步时走 ReadFileEx /
NtReadFile）。这里 hook 这些导出的完成点，只在缓冲区看起来是文本/JSON 时落盘，
同时按句柄统计流量，帮助定位哪个句柄是 socket。

用法：
  python p3_worker_ipc_hook.py                        # 自动选 CustomerProcess worker，120 秒
  python p3_worker_ipc_hook.py --pid 54668 --secs 240
  python p3_worker_ipc_hook.py --all                  # 同时 hook 所有 pix-worker

产物：exports\\worker-ipc\\ipc-<pid>.jsonl
"""
import json
import os
import sys
import time

import frida

OUTDIR = r"D:\programss\REA\REA\exports\worker-ipc"

JS = r"""
const MAX_REC = 3000;
let nrec = 0;

function hexHead(buf, n) {
  const parts = [];
  for (let i = 0; i < n && i < 64; i++) parts.push(("0" + buf.add(i).readU8().toString(16)).slice(-2));
  return parts.join(" ");
}
function asText(buf, n) {
  try { return buf.readUtf8String(Math.min(n, 512)); } catch (e) { return ""; }
}
function textiness(buf, n) {
  const lim = Math.min(n, 512);
  let printable = 0, quotes = 0, colon = 0, brace = 0;
  for (let i = 0; i < lim; i++) {
    const b = buf.add(i).readU8();
    if ((b >= 32 && b < 127) || b === 9 || b === 10 || b === 13) printable++;
    if (b === 0x22) quotes++;
    if (b === 0x3a) colon++;
    if (b === 0x7b || b === 0x5b) brace++;
  }
  return {ratio: lim ? printable / lim : 0, quotes: quotes, colon: colon, brace: brace};
}

const stat = {};   // handle -> {dir, calls, bytes, max, first, last}
let dirty = false;

function bump(handle, dir, n) {
  const k = handle + "|" + dir;
  let s = stat[k];
  if (!s) { s = stat[k] = {handle: handle, dir: dir, calls: 0, bytes: 0, max: 0, first: Date.now()}; dirty = true; }
  s.calls++; s.bytes += n; if (n > s.max) s.max = n; s.last = Date.now();
  dirty = true;
}

function emit(o) {
  if (nrec++ > MAX_REC) return;
  send(o);
}

const HOOK = [
  ["ReadFile", "R"], ["WriteFile", "W"],
  ["ReadFileEx", "R"], ["WriteFileEx", "W"]
];

function install(mod, name, dir) {
  let p;
  try { p = mod.getExportByName(name); } catch (e) { return false; }
  const isEx = name.endsWith("Ex");
  try {
    Interceptor.attach(p, {
      onEnter(args) {
        this.handle = args[0].toString();
        this.buf = args[1];
        this.req = args[2].toInt32();
        this.outp = args[3];
        this.ov = args[4];
        this.ex = isEx;
        this.name = name;
        this.dir = dir;
      },
      onLeave(ret) {
        try {
          let n = -1;
          if (!this.ex) {
            if (this.outp && !this.outp.isNull()) {
              try { n = this.outp.readU32(); } catch (e) {}
            }
            const ok = (this.name.indexOf("Write") === 0) ? (ret.toInt32() !== 0) : (ret.toInt32() !== 0);
            if (!ok) { bump(this.handle, this.dir + "*", 0); return; }
          } else {
            n = this.req; // ReadFileEx/WriteFileEx 异步完成，用请求长度近似
          }
          if (n < 0) n = 0;
          bump(this.handle, this.dir, n);
          if (n === 0) return;
          const t = textiness(this.buf, n);
          const texty = t.ratio > 0.8 && n >= 16 && (t.quotes > 0 || t.colon > 0);
          if (this.dir === "R" && texty) {
            emit({k: "read-text", h: this.handle, n: n, req: this.req,
                  hex: hexHead(this.buf, 64), text: asText(this.buf, n)});
          } else if (this.dir === "W" && n <= 4096 && t.ratio > 0.6) {
            emit({k: "write-text", h: this.handle, n: n,
                  hex: hexHead(this.buf, 64), text: asText(this.buf, n)});
          }
        } catch (e) {}
      }
    });
    return true;
  } catch (e) { return false; }
}

const hooked = [];
["kernelbase.dll", "kernel32.dll"].forEach(function (nm) {
  const m = Process.findModuleByName(nm);
  if (!m) return;
  HOOK.forEach(function (h) {
    if (install(m, h[0], h[1])) hooked.push(nm + "!" + h[0]);
  });
});

send({k: "hooked", list: hooked, modules: Process.enumerateModules().map(function (m) { return m.name; })
        .filter(function (n) { return /qt5network|qt5core|kernelbase|ws2_32|mswsock/i.test(n); })});

// 定期上报句柄统计，帮助识别 socket 句柄
setInterval(function () {
  if (!dirty) return;
  dirty = false;
  send({k: "stats", t: Date.now(), s: Object.keys(stat).map(function (k) { return stat[k]; })});
}, 3000);
"""


def pick_pid(device):
    procs = [p for p in device.enumerate_processes() if p.name.lower() == "pix-worker.exe"]
    if not procs:
        return None
    return procs[-1].pid


def main():
    pid_arg = None
    secs = 120
    hook_all = "--all" in sys.argv
    if "--pid" in sys.argv:
        pid_arg = int(sys.argv[sys.argv.index("--pid") + 1])
    if "--secs" in sys.argv:
        secs = int(sys.argv[sys.argv.index("--secs") + 1])

    os.makedirs(OUTDIR, exist_ok=True)
    device = frida.get_local_device()
    if hook_all:
        pids = [p.pid for p in device.enumerate_processes() if p.name.lower() == "pix-worker.exe"]
    elif pid_arg:
        pids = [pid_arg]
    else:
        pids = [pick_pid(device)] if pick_pid(device) else []
    if not pids:
        print("NO pix-worker; 请先启动客户端", flush=True)
        return

    sessions = []
    for pid in pids:
        try:
            session = device.attach(pid)
        except Exception as e:
            print("ATTACH_FAIL %d %s" % (pid, e), flush=True)
            continue
        out = os.path.join(OUTDIR, "ipc-%d.jsonl" % pid)
        fh = open(out, "w", encoding="utf-8")

        def make_handler(fh, pid):
            def on_message(msg, data):
                if msg["type"] != "send":
                    print("MSG %d %s" % (pid, msg.get("description")), flush=True)
                    return
                p = msg["payload"]
                if p.get("k") == "hooked":
                    print("HOOKED %d %s | mods %s" % (pid, p["list"], p["modules"]), flush=True)
                    return
                if p.get("k") == "stats":
                    interesting = [s for s in p["s"] if s["bytes"] > 0]
                    print("STATS %d %s" % (pid, json.dumps(interesting, ensure_ascii=False)), flush=True)
                    return
                fh.write(json.dumps(p, ensure_ascii=False) + "\n")
                fh.flush()
                t = p.get("text") or ""
                shown = t[:120].replace("\n", "\\n")
                print("HIT %d [%s h=%s n=%s] %s" % (pid, p.get("k"), p.get("h"), p.get("n"), shown), flush=True)
            return on_message

        script = session.create_script(JS)
        script.on("message", make_handler(fh, pid))
        script.load()
        sessions.append((session, fh, out))
        print("ATTACHED %d -> %s" % (pid, out), flush=True)

    print("记录 %ds；请把「质感磨皮」从 37 拖到 42，再顺手切一次液化" % secs, flush=True)
    try:
        time.sleep(secs)
    finally:
        for session, fh, out in sessions:
            fh.close()
            try:
                session.detach()
            except Exception:
                pass
        print("DONE", OUTDIR, flush=True)


if __name__ == "__main__":
    main()
