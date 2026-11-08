"""P0-2：扫描进程可写内存，按 stride 行相关性强弱定位明文图像缓冲。

判据：随机/密文字节的相邻差均值约 85；自然图像按 RGB(3W) 或 RGBA(4W) stride
取相邻行差，均值通常 < 45。命中块直接落盘。"""
import argparse
import json
import os
import time

import frida
import numpy as np

JS = r"""
'use strict';
rpc.exports = {
  ranges: function () {
    const out = [];
    for (const r of Process.enumerateRanges('rw-')) {
      if (r.size < 512 * 1024) continue;
      out.push([r.base.toString(), r.size, r.protection]);
    }
    return out;
  },
  read: function (addr, size) {
    try { return ptr(addr).readByteArray(size); } catch (e) { return null; }
  }
};
send({ event: 'ready' });
"""

WS = [375, 768, 1000, 1500, 1600, 1920, 2000, 2048, 2400, 3000, 3072, 4000, 4096,
      5120, 5592, 6000, 6144, 7680]
STRIDES = []
for w in WS:
    STRIDES += [3 * w, 4 * w]


def diff_mean(a, s):
    if len(a) <= s + 64:
        return 999.0
    x = a[:-s].astype(np.int16)
    y = a[s:].astype(np.int16)
    return float(np.abs(y - x).mean())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pid", type=int, required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--secs", type=int, default=240)
    ap.add_argument("--chunk", type=int, default=2 * 1024 * 1024)
    ap.add_argument("--max-scan", type=int, default=900 * 1024 * 1024)
    ap.add_argument("--max-dump", type=int, default=200 * 1024 * 1024)
    ap.add_argument("--thresh", type=float, default=45.0)
    ap.add_argument("--d1-skip", type=float, default=78.0)
    args = ap.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)
    meta = open(os.path.join(args.out_dir, "scan-index.jsonl"), "a", encoding="utf-8")
    session = frida.get_local_device().attach(args.pid)
    sc = session.create_script(JS)
    sc.on("message", lambda m, d: None)
    sc.load()
    t0 = time.time()

    ranges = sc.exports_sync.ranges()
    total = sum(s for _, s, _ in ranges)
    print(f"pid={args.pid} rw ranges={len(ranges)} total={total/1048576:.0f} MB", flush=True)

    scanned = 0
    dumped = 0
    hits = 0
    for base, size, prot in ranges:
        if scanned > args.max_scan or time.time() - t0 > args.secs:
            break
        off = 0
        while off < size and scanned <= args.max_scan:
            n = min(args.chunk, size - off)
            if n < 128 * 1024:
                break
            buf = None
            try:
                buf = sc.exports_sync.read(hex(int(base, 16) + off), n)
            except Exception:
                buf = None
            if not buf:
                off += n
                continue
            a = np.frombuffer(buf, dtype=np.uint8)
            scanned += len(a)
            if a.size == 0:
                off += n
                continue
            d1 = diff_mean(a, 1)
            if d1 > args.d1_skip:
                off += n
                continue
            best_s, best_d = 0, 999.0
            for s in STRIDES:
                if s >= len(a) // 2:
                    continue
                d = diff_mean(a, s)
                if d < best_d:
                    best_s, best_d = s, d
            if best_d < args.thresh:
                hits += 1
                tag = f"img_{args.pid}_{int(base,16)+off:x}_{best_s}_{int(best_d)}.bin"
                if dumped + len(a) <= args.max_dump:
                    with open(os.path.join(args.out_dir, tag), "wb") as f:
                        f.write(buf)
                    dumped += len(a)
                    rec = {"pid": args.pid, "base": hex(int(base, 16) + off), "size": len(a),
                           "stride": best_s, "diff": round(best_d, 2), "d1": round(d1, 2),
                           "w3": int(best_s / 3), "w4": int(best_s / 4), "file": tag}
                    meta.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    meta.flush()
                    print("HIT", json.dumps(rec, ensure_ascii=False), flush=True)
                else:
                    print(f"HIT(no-dump) base={hex(int(base,16)+off)} stride={best_s} diff={best_d:.1f}", flush=True)
            off += n
            if scanned > args.max_scan or time.time() - t0 > args.secs:
                break
    print(f"done scanned={scanned/1048576:.0f}MB hits={hits} dumped={dumped/1048576:.0f}MB elapsed={time.time()-t0:.0f}s",
          flush=True)
    meta.close()


if __name__ == "__main__":
    main()
