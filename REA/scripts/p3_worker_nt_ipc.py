"""P3: hook ntdll 的 NtCreateFile / NtReadFile / NtWriteFile，抓 pix-worker 的管道报文。

为什么不用 KernelBase：Qt 的命名管道读是 OVERLAPPED + IOCP，ReadFile 返回
ERROR_IO_PENDING，完成在别处；NtReadFile 能在调用点拿到实际缓冲区，并在
IoStatusBlock 里读到完成后的字节数（同步或已完成的异步）。

用法：
  python p3_worker_nt_ipc.py --pids 54668,37948 --secs 240
产物：exports\\worker-ipc\\nt-<pid>.jsonl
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
const seen = {};

function hexOf(buf, n) {
  const parts = [];
  for (let i = 0; i < Math.min(n, 32); i++) parts.push(("0" + buf.add(i).readU8().toString(16)).slice(-2));
  return parts.join(" ");
}
function txtOf(buf, n) {
  try { return buf.readUtf8String(Math.min(n, 300)); } catch (e) { return ""; }
}
function printableRatio(buf, n) {
  const lim = Math.min(n, 256);
  let ok = 0;
  for (let i = 0; i < lim; i++) {
    const b = buf.add(i).readU8();
    if ((b >= 32 && b < 127) || b === 9 || b === 10 || b === 13) ok++;
  }
  return lim ? ok / lim : 0;
}
function emit(o) { if (nrec++ < MAX_REC) send(o); }

function dump(ctx, bytes) {
  try {
    if (bytes > 65536) return;
    const r = printableRatio(ctx.buf, bytes);
    const texty = r > 0.6 || bytes <= 4096;
    if (!texty) return;
    const key = ctx.dir + ":" + bytes + ":" + hexOf(ctx.buf);
    if (seen[key]) return;
    seen[key] = 1;
    emit({k: "payload", dir: ctx.dir, h: ctx.h, n: bytes, len: ctx.len,
          ratio: Math.round(r * 100) / 100, hex: hexOf(ctx.buf), text: txtOf(ctx.buf, bytes)});
  } catch (e) {}
}

const stat = {};
function bump(h, dir, len, bytes) {
  const k = h + "|" + dir;
  const s = stat[k] || (stat[k] = {h: h, dir: dir, calls: 0, bytes: 0, maxlen: 0});
  s.calls++; s.bytes += bytes; if (len > s.maxlen) s.maxlen = len;
}

const ntdll = Process.getModuleByName("ntdll.dll");
const hooked = [];

["NtReadFile", "NtWriteFile"].forEach(function (fn) {
  const dir = fn === "NtReadFile" ? "R" : "W";
  try {
    Interceptor.attach(ntdll.getExportByName(fn), {
      onEnter(args) {
        this.h = args[0].toString();
        this.iosb = args[4];
        this.buf = args[5];
        this.len = args[6].toInt32();
        this.dir = dir;
      },
      onLeave(ret) {
        try {
          const st = ret.toInt32();
          const off = Process.pointerSize;   // IO_STATUS_BLOCK.Information 偏移
          const readBytes = function () {
            try { return parseInt(this.iosb.add(off).readU64().toString()); } catch (e) { return 0; }
          }.bind(this);
          const bytes = readBytes();
          if (this.len <= 0) return;
          bump(this.h, this.dir, this.len, bytes);
          if (bytes > 0 && st === 0) { dump(this, bytes); return; }
          if (st !== 0x103 /* STATUS_PENDING */) return;
          // 异步读：数据在完成时写入缓冲区，轮询 IoStatusBlock.Information
          const self = this;
          let tries = 0;
          const timer = setInterval(function () {
            tries++;
            const b = readBytes();
            if (b > 0) {
              clearInterval(timer);
              bump(self.h, self.dir, self.len, b);
              dump(self, b);
            } else if (tries > 25) {
              clearInterval(timer);
            }
          }, 40);
        } catch (e) {}
      }
    });
    hooked.push(fn);
  } catch (e) { hooked.push(fn + ":FAIL"); }
});

try {
  Interceptor.attach(ntdll.getExportByName("NtCreateFile"), {
    onEnter(args) {
      try {
        const oa = args[2];
        const namePtr = oa.add(0x10).readPointer();
        if (namePtr.isNull()) return;
        const len = namePtr.readU16();
        const str = namePtr.add(0x8).readPointer().readUtf16String(len / 2);
        if (str && (/pipe/i.test(str) || /PixCake/i.test(str))) {
          emit({k: "open", path: str, h: args[0].readPointer().toString()});
        }
      } catch (e) {}
    }
  });
  hooked.push("NtCreateFile");
} catch (e) { hooked.push("NtCreateFile:FAIL"); }

send({k: "hooked", list: hooked});
setInterval(function () {
  const s = Object.keys(stat).map(function (k) { return stat[k]; });
  send({k: "stats", s: s});
}, 3000);
"""


def main():
    pids = [54668, 37948]
    secs = 180
    if "--pids" in sys.argv:
        pids = [int(x) for x in sys.argv[sys.argv.index("--pids") + 1].split(",")]
    if "--secs" in sys.argv:
        secs = int(sys.argv[sys.argv.index("--secs") + 1])

    os.makedirs(OUTDIR, exist_ok=True)
    device = frida.get_local_device()
    sessions = []
    for pid in pids:
        try:
            session = device.attach(pid)
        except Exception as e:
            print("ATTACH_FAIL", pid, e, flush=True)
            continue
        out = os.path.join(OUTDIR, "nt-%d.jsonl" % pid)
        fh = open(out, "w", encoding="utf-8")

        def make_handler(fh, pid):
            def on_message(msg, data):
                if msg["type"] != "send":
                    print("MSG", pid, msg.get("description"), flush=True)
                    return
                p = msg["payload"]
                if p.get("k") == "hooked":
                    print("HOOKED", pid, p["list"], flush=True)
                    return
                if p.get("k") == "stats":
                    act = [s for s in p["s"] if s["calls"] > 0]
                    if act:
                        print("STATS", pid, json.dumps(act, ensure_ascii=False), flush=True)
                    return
                fh.write(json.dumps(p, ensure_ascii=False) + "\n")
                fh.flush()
                t = (p.get("text") or p.get("path") or "")[:150].replace("\n", "\\n")
                print("HIT", pid, p.get("k"), p.get("dir", ""), "h=", p.get("h"), "n=", p.get("n"), t, flush=True)
            return on_message

        script = session.create_script(JS)
        script.on("message", make_handler(fh, pid))
        script.load()
        sessions.append((session, fh))
        print("ATTACHED", pid, "->", out, flush=True)

    print("记录 %ds；请现在导出 1 张图（任意格式），我等导出进程的报文" % secs, flush=True)
    time.sleep(secs)
    for session, fh in sessions:
        fh.close()
        session.detach()
    print("DONE", flush=True)


if __name__ == "__main__":
    main()
