"""P1-5：在 pix-worker 上挂钩 FXIP 头校验 0x100d200，记录命中调用点与缓冲首部。

目的：
  1) 确认运行期到底哪段代码在读 FXIP（拿到 caller RVA 后可回到静态反汇编追解码链）；
  2) 若命中，落盘缓冲首 64KB 作为「容器被解析」的运行期证据。
用法： --pid 45488 --secs 120 --out-dir exports\\p1-fxip-hook
"""
import argparse
import json
import os
import time

import frida

JS = r"""
'use strict';
let base = null;
let cnt = 0;
const HITS = 0x100d200;   // bool IsFxip(buf, &size)
const COPY = 0x100d450;   // 校验通过后整包复制
const WRITE = 0x100e120;  // 构造 FXIP 容器（生成期才会触发）

function emit(o) { try { send(o); } catch (e) {} }

function findBase() {
  const m = Process.findModuleByName('pix-worker.exe');
  if (m) base = m.base;
  return m;
}

function hookAll() {
  const m = findBase();
  if (!m || !base) return false;
  if (base.__hooked) return true;
  base.__hooked = true;
  emit({ event: 'base', base: base.toString(), size: m.size });

  try {
    Interceptor.attach(base.add(HITS), {
      onEnter(args) {
        this.buf = args[0];
        this.sz = args[1];
        try { this.size = args[1].readU64().toString(); } catch (e) { this.size = '?'; }
      },
      onLeave(ret) {
        const ok = ret.toInt32() !== 0;
        const caller = this.returnAddress.sub(base);
        if (!ok) return;
        cnt++;
        emit({ event: 'fxip-hit', n: cnt, caller: '0x' + caller.toString(16), size: this.size, buf: this.buf.toString() });
        const len = Math.min(Number(this.size) || 0, 65536);
        if (len >= 64) {
          try { send({ event: 'fxip-dump', n: cnt, caller: '0x' + caller.toString(16), len: len }, this.buf.readByteArray(len)); } catch (e) {}
        }
      }
    });
    emit({ event: 'hooked', what: 'IsFxip', at: '0x100d200' });
  } catch (e) { emit({ event: 'hook-fail', what: 'IsFxip', err: String(e) }); }

  try {
    Interceptor.attach(base.add(WRITE), {
      onEnter(args) {
        emit({ event: 'fxip-write', total: args[1].toInt32(), cookie: args[2].toString(), list: args[3].toString() });
      }
    });
    emit({ event: 'hooked', what: 'BuildFxip', at: '0x100e120' });
  } catch (e) { emit({ event: 'hook-fail', what: 'BuildFxip', err: String(e) }); }
  return true;
}

if (!hookAll()) {
  const iv = setInterval(() => { try { if (hookAll()) clearInterval(iv); } catch (e) {} }, 500);
}
send({ event: 'ready' });
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pid", type=int, required=True)
    ap.add_argument("--secs", type=int, default=120)
    ap.add_argument("--out-dir", required=True)
    args = ap.parse_args()

    os.makedirs(os.path.join(args.out_dir, "raw"), exist_ok=True)
    fh = open(os.path.join(args.out_dir, f"hook-{args.pid}.log"), "a", encoding="utf-8")
    n = {"dump": 0}

    def on_message(msg, data):
        if msg.get("type") != "send":
            print("script error:", msg, flush=True)
            return
        p = msg["payload"]
        if p.get("event") == "fxip-dump" and data:
            name = f"{args.pid}_{p['n']}_caller{p['caller']}.bin"
            with open(os.path.join(args.out_dir, "raw", name), "wb") as f:
                f.write(data)
            p["file"] = name
            n["dump"] += 1
        fh.write(json.dumps(p, ensure_ascii=False) + "\n")
        fh.flush()
        print(json.dumps(p, ensure_ascii=False), flush=True)

    sc = frida.get_local_device().attach(args.pid).create_script(JS)
    sc.on("message", on_message)
    sc.load()
    t0 = time.time()
    while time.time() - t0 < args.secs:
        time.sleep(1)
    print("dumps:", n, flush=True)
    fh.close()


if __name__ == "__main__":
    main()
