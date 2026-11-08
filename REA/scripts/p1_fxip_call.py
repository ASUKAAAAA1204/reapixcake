"""R2：spawn 注入 pix-worker，直接调用 FXIP 解码器 0x100e5b0 并 dump 原地明文。

零额度、不导出、不上传：仅在本地 worker 内调用其自身函数。
用法：--exe <pixcake.exe> --sample <fxip_375.bin> --out-dir exports\\p1-fxip-call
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
const RVA_DEC   = 0x100e5b0;
let base = null, hooked = false;

function emit(o) { try { send(o); } catch (e) {} }
function tryBase() {
  try { const m = Process.findModuleByName(MOD); if (m) { base = m.base; return true; } } catch (e) {}
  return false;
}

const iv = setInterval(function () {
  if (base || !tryBase()) return;
  clearInterval(iv);
  emit({ event: 'base', base: base.toString(), pid: Process.id });

  try {
    Interceptor.attach(base.add(RVA_VALID), {
      onEnter(args) { this.size = '?'; try { this.size = args[1].readU64().toString(); } catch (e) {} },
      onLeave(ret) {
        emit({ event: 'fxip-hit', caller: '0x' + this.returnAddress.sub(base).toString(16), size: this.size });
      }
    });
    emit({ event: 'hooked', what: 'IsFxip' });
  } catch (e) { emit({ event: 'hook-fail', what: 'IsFxip', err: String(e) }); }

  try {
    Interceptor.attach(base.add(RVA_DEC), {
      onEnter(args) {
        this.buf = args[0];
        this.sizePtr = args[1];
        this.tag = args[2];
        let n = 0; try { n = args[1].readU64().toNumber(); } catch (e) {}
        emit({ event: 'dec-enter', n: n, tag: args[2].toString() });
      },
      onLeave(ret) {
        let n = 0; try { n = this.sizePtr.readU64().toNumber(); } catch (e) {}
        emit({ event: 'dec-leave', ok: ret.toInt32(), outLen: n });
      }
    });
    emit({ event: 'hooked', what: 'Decoder' });
  } catch (e) { emit({ event: 'hook-fail', what: 'Decoder', err: String(e) }); }

  hooked = true;
  emit({ event: 'ready', pid: Process.id });
}, 200);

recv('decode', function (msg, data) {
  try {
    if (!base) return emit({ event: 'call-error', err: 'no base' });
    const bytes = new Uint8Array(data);
    const n = bytes.length;
    const buf = Memory.alloc(n + 0x2000);
    buf.writeByteArray(bytes);
    const szp = Memory.alloc(8);
    szp.writeU64(n);
    const tagPtr = Memory.alloc(64);
    emit({ event: 'call-start', n: n, buf: buf.toString() });
    const fn = new NativeFunction(base.add(RVA_DEC), 'uint8', ['pointer', 'pointer', 'pointer']);
    const ok = fn(buf, szp, tagPtr);
    let outLen = 0; try { outLen = szp.readU64().toNumber(); } catch (e) {}
    emit({ event: 'call-done', ok: ok, outLen: outLen });
    const take = Math.min(outLen > 0 ? outLen : n, 1 << 22);
    send({ event: 'call-dump', outLen: outLen }, buf.readByteArray(take));
  } catch (e) {
    emit({ event: 'call-error', err: String(e), stack: String(e.stack) });
  }
});
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", required=True)
    ap.add_argument("--sample", required=True, help="单个样本，或逗号分隔的多个样本，按 worker 顺序分配")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--secs", type=int, default=45)
    ap.add_argument("--delay", type=float, default=4.0)
    args = ap.parse_args()

    os.makedirs(os.path.join(args.out_dir, "raw"), exist_ok=True)
    log = open(os.path.join(args.out_dir, "call.log"), "a", encoding="utf-8")
    payload = [open(p.strip(), "rb").read() for p in args.sample.split(",") if p.strip()]
    scripts = []
    sent = set()
    assigned = {}
    order = {"n": 0}

    def on_msg(tag):
        def handler(msg, data):
            if msg.get("type") != "send":
                print(tag, "err", msg, flush=True)
                return
            p = msg["payload"]
            p["src"] = tag
            if p.get("event") == "call-dump" and data:
                idx = assigned.get(tag, 0)
                name = f"{tag}_decoded_{idx}.bin"
                with open(os.path.join(args.out_dir, "raw", name), "wb") as f:
                    f.write(data)
                p["file"] = name
            log.write(json.dumps(p, ensure_ascii=False) + "\n")
            log.flush()
            print(json.dumps(p, ensure_ascii=False), flush=True)
            if p.get("event") == "ready" and tag not in sent:
                sent.add(tag)
                my_idx = order["n"]
                order["n"] += 1
                assigned[tag] = my_idx
                if my_idx >= len(payload):
                    return
                my_payload = payload[my_idx]
                print(tag, "will decode sample", my_idx, flush=True)

                def do_call():
                    time.sleep(args.delay)
                    try:
                        sc = dict(scripts)[tag]
                        sc.post({"type": "decode"}, my_payload)
                        print(tag, "posted decode", flush=True)
                    except Exception as e:
                        print(tag, "post failed", e, flush=True)
                import threading
                threading.Thread(target=do_call, daemon=True).start()
        return handler

    dev = frida.get_local_device()
    pid = dev.spawn([args.exe])
    print("spawned", pid, flush=True)
    sess = dev.attach(pid)
    msc = sess.create_script("send({event:'main-ready',pid:Process.id});")
    msc.on("message", on_msg("main"))
    msc.load()

    seen = set()
    t0 = time.time()
    dev.resume(pid)
    print("resumed", flush=True)
    while time.time() - t0 < args.secs:
        for p in dev.enumerate_processes():
            if p.name.lower().startswith("pix-worker") and p.pid not in seen:
                seen.add(p.pid)
                print(f"worker {p.pid} appeared", flush=True)
                try:
                    cs = dev.attach(p.pid)
                    sc = cs.create_script(WORKER_JS)
                    tag = f"child{p.pid}"
                    scripts.append((tag, sc))
                    sc.on("message", on_msg(tag))
                    sc.load()
                except Exception as e:
                    print("worker inject failed:", e, flush=True)
                break
        time.sleep(0.25)
    print("done", flush=True)
    log.close()


if __name__ == "__main__":
    main()
