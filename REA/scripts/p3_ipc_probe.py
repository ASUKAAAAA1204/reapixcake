"""P0-1：抓 Qt 共享内存与本地套接字往返数据（worker↔主进程 IPC 明文）。"""
import argparse
import json
import os
import time

import frida

JS = r"""
'use strict';
const seen = {};
let n = 0;
const MAXDUMP = 128 * 1024 * 1024;

function emit(o) { try { send(o); } catch (e) {} }
function dump(meta, ptr, len) {
  if (!ptr || ptr.isNull() || !len) return;
  const cap = Math.min(len, MAXDUMP);
  meta.len = cap;
  meta.idx = ++n;
  try { send(meta, ptr.readByteArray(cap)); } catch (e) { emit({event:'dump-fail', meta: meta, err: String(e)}); }
}
function key(p) { return p.toString(); }

function shmFns(mod) {
  const d = mod.findExportByName('?data@QSharedMemory@@QEAAPEAXXZ');
  const sz = mod.findExportByName('?size@QSharedMemory@@QEBAHXZ');
  return {
    data: d ? new NativeFunction(d, 'pointer', ['pointer']) : null,
    size: sz ? new NativeFunction(sz, 'int', ['pointer']) : null
  };
}

let shm = null;
function hookShm() {
  let m = null;
  try { m = Process.findModuleByName('Qt5Core.dll'); } catch (e) {}
  if (!m || seen['shm']) return;
  seen['shm'] = true;
  shm = shmFns(m);
  const t = {};
  for (const [exp, tag] of [['?create@QSharedMemory@@QEAA_NHW4AccessMode@1@@Z', 'create'],
                            ['?attach@QSharedMemory@@QEAA_NW4AccessMode@1@@Z', 'attach']]) {
    const a = m.findExportByName(exp);
    if (!a) continue;
    Interceptor.attach(a, {
      onEnter(args) {
        this.self = args[0];
        this.want = exp.indexOf('create') >= 0 ? args[1].toInt32() : -1;
      },
      onLeave(ret) {
        let ok = false;
        try { ok = ret.toInt32() !== 0; } catch (e) {}
        if (!ok) return;
        let size = this.want, ptr = null;
        try { if (shm.size) size = shm.size(this.self); } catch (e) {}
        try { if (shm.data) ptr = shm.data(this.self); } catch (e) {}
        if (!ptr || ptr.isNull()) return;
        const k = key(this.self);
        emit({ event: 'shm', tag: tag, obj: k, size: size, ptr: ptr.toString() });
        if (size > 1024 * 1024) dump({ event: 'raw', src: 'shm-' + tag, obj: k, size: size }, ptr, size);
      }
    });
    emit({ event: 'hooked', mod: 'Qt5Core.dll', exp: 'QSharedMemory::' + tag });
  }
  for (const exp of ['?lock@QSharedMemory@@QEAA_NXZ', '?detach@QSharedMemory@@QEAA_NXZ']) {
    const a = m.findExportByName(exp);
    if (!a) continue;
    Interceptor.attach(a, {
      onEnter(args) {
        let size = 0, ptr = null;
        try { if (shm.size) size = shm.size(args[0]); } catch (e) {}
        try { if (shm.data) ptr = shm.data(args[0]); } catch (e) {}
        if (size > 1024 * 1024) dump({ event: 'raw', src: 'shm-' + exp.split('@')[0].slice(1), size: size }, ptr, size);
      }
    });
    emit({ event: 'hooked', mod: 'Qt5Core.dll', exp: exp.slice(1, exp.indexOf('@')) });
  }
}

function hookLocalSocket() {
  let m = null;
  try { m = Process.findModuleByName('Qt5Network.dll'); } catch (e) {}
  if (!m || seen['ls']) return;
  seen['ls'] = true;
  for (const e of m.enumerateExports()) {
    if (e.name.indexOf('readData@QLocalSocket') >= 0) {
      Interceptor.attach(e.address, {
        onEnter(args) { this.out = args[1]; this.max = args[2].toInt32(); this.self = args[0]; },
        onLeave(ret) {
          let got = 0;
          try { got = ret.toInt32(); } catch (e) {}
          if (got > 512) dump({ event: 'raw', src: 'localsocket-read', got: got }, this.out, got);
        }
      });
      emit({ event: 'hooked', mod: 'Qt5Network.dll', exp: e.name });
    }
    if (e.name.indexOf('writeData@QLocalSocket') >= 0) {
      Interceptor.attach(e.address, {
        onEnter(args) {
          const ln = Math.min(args[2].toInt32(), MAXDUMP);
          if (ln > 512) dump({ event: 'raw', src: 'localsocket-write', len: ln }, args[1], ln);
        }
      });
      emit({ event: 'hooked', mod: 'Qt5Network.dll', exp: e.name });
    }
  }
}

hookShm();
hookLocalSocket();
setInterval(() => { try { hookShm(); } catch (e) {} try { hookLocalSocket(); } catch (e) {} }, 1000);
send({ event: 'ready' });
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pid", type=int, required=True)
    ap.add_argument("--secs", type=int, default=180)
    ap.add_argument("--out-dir", required=True)
    args = ap.parse_args()

    os.makedirs(os.path.join(args.out_dir, "raw"), exist_ok=True)
    fh = open(os.path.join(args.out_dir, "ipc-index.jsonl"), "a", encoding="utf-8")
    counters = {"raw": 0}

    def on_message(msg, data):
        if msg.get("type") != "send":
            print("script error:", msg, flush=True)
            return
        p = msg["payload"]
        if p.get("event") == "raw" and data:
            name = f"{p.get('idx')}_{p.get('src')}.bin"
            with open(os.path.join(args.out_dir, "raw", name), "wb") as f:
                f.write(data)
            p["file"] = name
            counters["raw"] += 1
        fh.write(json.dumps(p, ensure_ascii=False) + "\n")
        fh.flush()
        print(f"[{p.get('event')}] {json.dumps({k: v for k, v in p.items() if k != 'event'}, ensure_ascii=False)}",
              flush=True)

    sc = frida.get_local_device().attach(args.pid).create_script(JS)
    sc.on("message", on_message)
    sc.load()
    t0 = time.time()
    while time.time() - t0 < args.secs:
        time.sleep(1)
    print("counters:", counters, flush=True)
    fh.close()


if __name__ == "__main__":
    main()
