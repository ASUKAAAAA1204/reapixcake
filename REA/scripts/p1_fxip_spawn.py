"""R2：spawn 主进程 + child-gating，在 pix-worker 出生瞬间注入 FXIP 钩子。

依据：attach 现成进程会因 frida-helper 分配失败导致目标退出；spawn/child-gating 在挂起态注入则可行（已实测）。
用法：--exe <pixcake.exe> --secs 60 --out-dir exports\\p1-fxip-spawn
"""
import argparse
import json
import os
import time

import frida

WORKER_JS = r"""
'use strict';
const MOD = 'pix-worker.exe';
const RVA_VALID = 0x100d200;
const RVA_WRITE = 0x100e120;
let base = null, cnt = 0;

function emit(o) { try { send(o); } catch (e) {} }

function hook() {
  const m = Process.findModuleByName(MOD);
  if (!m) return false;
  if (base) return true;
  base = m.base;
  emit({ event: 'base', base: base.toString(), size: m.size });

  try {
    Interceptor.attach(base.add(RVA_VALID), {
      onEnter(args) {
        this.buf = args[0];
        try { this.size = args[1].readU64().toString(); } catch (e) { this.size = '?'; }
      },
      onLeave(ret) {
        if (ret.toInt32() === 0) return;
        const rva = this.returnAddress.sub(base);
        cnt++;
        emit({ event: 'fxip-hit', n: cnt, caller: '0x' + rva.toString(16), size: this.size });
        const len = Math.min(Number(this.size) || 0, 65536);
        if (len >= 64) {
          try { send({ event: 'fxip-dump', n: cnt, caller: '0x' + rva.toString(16), len: len }, this.buf.readByteArray(len)); } catch (e) {}
        }
      }
    });
    emit({ event: 'hooked', what: 'IsFxip' });
  } catch (e) { emit({ event: 'hook-fail', what: 'IsFxip', err: String(e) }); }

  try {
    Interceptor.attach(base.add(RVA_WRITE), {
      onEnter(args) {
        emit({ event: 'fxip-write', total: args[1].toInt32(), cookie: args[2].toString(), list: args[3].toString() });
      }
    });
    emit({ event: 'hooked', what: 'BuildFxip' });
  } catch (e) { emit({ event: 'hook-fail', what: 'BuildFxip', err: String(e) }); }
  return true;
}

if (!hook()) {
  const iv = setInterval(() => { try { if (hook()) clearInterval(iv); } catch (e) {} }, 200);
}
send({ event: 'ready', pid: Process.id });
"""

MAIN_JS = r"""
'use strict';
send({ event: 'main-ready', pid: Process.id });
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", required=True)
    ap.add_argument("--secs", type=int, default=60)
    ap.add_argument("--out-dir", required=True)
    args = ap.parse_args()

    os.makedirs(os.path.join(args.out_dir, "raw"), exist_ok=True)
    log = open(os.path.join(args.out_dir, "spawn.log"), "a", encoding="utf-8")
    state = {"dumps": 0, "children": 0}

    def on_msg(tag):
        def handler(msg, data):
            if msg.get("type") != "send":
                print(tag, "err", msg, flush=True)
                return
            p = msg["payload"]
            p["src"] = tag
            if p.get("event") == "fxip-dump" and data:
                name = f"{tag}_{p.get('caller')}_{p['n']}.bin"
                with open(os.path.join(args.out_dir, "raw", name), "wb") as f:
                    f.write(data)
                p["file"] = name
                state["dumps"] += 1
            log.write(json.dumps(p, ensure_ascii=False) + "\n")
            log.flush()
            print(json.dumps(p, ensure_ascii=False), flush=True)
        return handler

    dev = frida.get_local_device()
    # Windows 不支持 spawn gating，改为「主进程 spawn 注入 + 轮询 worker 出生即挂」

    pid = dev.spawn([args.exe])
    print("spawned", pid, flush=True)
    sess = dev.attach(pid)
    main_sc = sess.create_script(MAIN_JS)
    main_sc.on("message", on_msg("main"))
    main_sc.load()

    seen = set()

    def poll_children():
        for p in dev.enumerate_processes():
            if p.name.lower().startswith("pix-worker") and p.pid not in seen:
                seen.add(p.pid)
                state["children"] += 1
                print(f"worker {p.pid} appeared", flush=True)
                try:
                    cs = dev.attach(p.pid)
                    sc = cs.create_script(WORKER_JS)
                    sc.on("message", on_msg(f"child{p.pid}"))
                    sc.load()
                except Exception as e:
                    print("worker inject failed:", e, flush=True)


    time.sleep(0.5)
    dev.resume(pid)
    print("resumed", flush=True)

    t0 = time.time()
    while time.time() - t0 < args.secs:
        try:
            poll_children()
        except Exception as e:
            print("poll error:", e, flush=True)
        time.sleep(0.25)
    print("summary", json.dumps(state), flush=True)
    log.close()


if __name__ == "__main__":
    main()
