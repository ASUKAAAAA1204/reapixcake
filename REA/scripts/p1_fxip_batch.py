"""批量：spawn 后在单个 pix-worker 内用 RPC 同步直调 FXIP 解码器，解出工作区全部 FXIP。

零额度、不导出、不上传：只调用 worker 自身函数。
用法：python p1_fxip_batch.py --exe <pixcake.exe> --root "<workspace>" --out-dir exports\\p3-fxip-batch
"""
import argparse
import json
import os
import struct
import threading
import time

import frida

WORKER_JS = r"""
'use strict';
const MOD = 'pix-worker.exe';
const RVA_DEC = 0x100e5b0;
let base = null;
let fn = null;

const iv = setInterval(function () {
  if (base) return;
  try {
    const m = Process.findModuleByName(MOD);
    if (m) {
      base = m.base;
      fn = new NativeFunction(base.add(RVA_DEC), 'uint8', ['pointer', 'pointer', 'pointer']);
    }
  } catch (e) {}
  if (base) {
    clearInterval(iv);
    send({ event: 'ready', pid: Process.id, base: base.toString() });
  }
}, 100);

rpc.exports = {
  status: function () {
    return { base: base ? base.toString() : null };
  },
  last: function () {
    return globalThis.__meta || { ok: -1, outLen: 0 };
  },
  decode: function (payload) {
    if (!fn) return new ArrayBuffer(0);
    const bytes = new Uint8Array(payload);
    const n = bytes.length;
    const buf = Memory.alloc(n + 0x2000);
    buf.writeByteArray(bytes);
    const szp = Memory.alloc(8);
    szp.writeU64(n);
    const tagPtr = Memory.alloc(64);
    const ok = fn(buf, szp, tagPtr);
    let outLen = 0;
    try { outLen = szp.readU64().toNumber(); } catch (e) {}
    globalThis.__meta = { ok: ok, outLen: outLen };
    const take = Math.min(outLen > 0 ? outLen : 0, 1 << 22);
    return buf.readByteArray(take);
  }
};
"""


def fxip_files(root):
    out = []
    for dp, _, fs in os.walk(root):
        for fname in fs:
            p = os.path.join(dp, fname)
            try:
                if os.path.getsize(p) < 40:
                    continue
                with open(p, "rb") as f:
                    head = f.read(40)
            except OSError:
                continue
            if head[:4] == b"FXIP":
                out.append((p, struct.unpack("<Q", head[8:16])[0]))
    out.sort(key=lambda x: x[1])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", required=True)
    ap.add_argument("--root", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--secs", type=int, default=90)
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    files = fxip_files(args.root)
    if args.limit:
        files = files[:args.limit]
    os.makedirs(args.out_dir, exist_ok=True)
    index = {i: {"path": p, "f08": f08} for i, (p, f08) in enumerate(files)}
    json.dump(index, open(os.path.join(args.out_dir, "index.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(f"files={len(files)}", flush=True)

    state = {"sc": None, "ready": threading.Event(), "done": 0, "fail": 0}
    log = open(os.path.join(args.out_dir, "batch.log"), "w", encoding="utf-8")

    def on_msg(msg, data):
        if msg.get("type") != "send":
            print("err", msg, flush=True)
            return
        p = msg["payload"]
        print(json.dumps(p, ensure_ascii=False), flush=True)
        log.write(json.dumps(p, ensure_ascii=False) + "\n")
        log.flush()

    dev = frida.get_local_device()
    pid = dev.spawn([args.exe])
    print("spawned", pid, flush=True)
    sess = dev.attach(pid)
    msc = sess.create_script("send({event:'main-ready',pid:Process.id});")
    msc.on("message", on_msg)
    msc.load()
    dev.resume(pid)
    print("resumed", flush=True)

    seen = set()
    t0 = time.time()
    while time.time() - t0 < args.secs and state["sc"] is None:
        for p in dev.enumerate_processes():
            if p.name.lower().startswith("pix-worker") and p.pid not in seen:
                seen.add(p.pid)
                print(f"worker {p.pid} appeared", flush=True)
                try:
                    cs = dev.attach(p.pid)
                    sc = cs.create_script(WORKER_JS)
                    sc.on("message", on_msg)
                    sc.load()
                    for _ in range(40):
                        if sc.exports_sync.status()["base"]:
                            break
                        time.sleep(0.15)
                    else:
                        continue
                    state["sc"] = sc
                    print(f"worker {p.pid} bound", flush=True)
                    break
                except Exception as e:
                    print("worker inject failed:", e, flush=True)
        time.sleep(0.15)

    if state["sc"] is None:
        print("no worker", flush=True)
        return

    sc = state["sc"]
    for i, (path, f08) in enumerate(files):
        try:
            raw = sc.exports_sync.decode(open(path, "rb").read())
            meta = sc.exports_sync.last()
            data = bytes(raw) if raw is not None else b""
            if len(data) == f08 and f08 > 0:
                with open(os.path.join(args.out_dir, f"{i:03d}_f08_{f08}.bin"), "wb") as f:
                    f.write(data)
                state["done"] += 1
            else:
                state["fail"] += 1
                print(f"fail id={i} ok={meta['ok']} outLen={meta['outLen']} f08={f08} "
                      f"data={type(raw).__name__}/{len(data)}", flush=True)
        except Exception as e:
            state["fail"] += 1
            print(f"error id={i}: {e}", flush=True)
    print("summary", json.dumps({k: v for k, v in state.items() if k in ("done", "fail")}), flush=True)
    log.close()


if __name__ == "__main__":
    main()
