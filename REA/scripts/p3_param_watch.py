"""P3: 盯住 worker 里值为当前滑块数值的 float 地址，捕获其被写入的新值。

用法：
  python p3_param_watch.py --value 37 --secs 120

脚本会 attach 到所有 pix-worker，扫 f32 37.0 / 0.37，按页分组取命中最多的 24 页，
用 MemoryAccessMonitor 监听写入，把「非 37 的写入」连同新值打出来。
产物 exports\\worker-watch-<pid>.jsonl。
"""
import json
import os
import struct
import sys
import time

import frida

OUTDIR = r"D:\programss\REA\REA\exports\worker-gl"

JS = r"""
const TARGET = %VALUE%;
const real = TARGET;
const norm = TARGET / 100.0;
function pat(f) {
  const b = new ArrayBuffer(4);
  new Float32Array(b)[0] = f;
  return Array.from(new Uint8Array(b)).map(function (x) {
    return ("0" + x.toString(16)).slice(-2);
  }).join(" ");
}
const pats = [pat(real), pat(norm)];
const hits = [];
pats.forEach(function (p) {
  Process.enumerateRanges({ protection: "rw", coalesce: true }).forEach(function (r) {
    if (r.file) return;
    if (r.size > 256 * 1024 * 1024) return;
    try {
      const m = Memory.scanSync(r.base, r.size, p);
      for (let k = 0; k < m.length && hits.length < 3000; k++) hits.push(m[k].address);
    } catch (e) {}
  });
});
if (!hits.length) { send({k: "none"}); } else {
  const pages = {};
  hits.forEach(function (a) {
    const p = a.sub(parseInt(a.toString(16), 16) % Process.pageSize);
    const k = p.toString();
    pages[k] = pages[k] || { base: p, n: 0 };
    pages[k].n++;
  });
  const arr = Object.keys(pages).map(function (k) { return pages[k]; });
  arr.sort(function (a, b) { return b.n - a.n; });
  const use = arr.slice(0, 24);
  send({k: "pages", pages: use.map(function (p) { return [p.base.toString(), p.n]; }), hits: hits.length});

  MemoryAccessMonitor.enable(use.map(function (p) {
    return { base: p.base, size: 4096 };
  }), {
    onAccess: function (d) {
      if (d.operation !== "write") return;
      let v;
      try { v = d.address.readFloat(); } catch (e) { return; }
      if (Math.abs(v - real) < 0.001) return;
      send({k: "w", addr: d.address.toString(), v: v});
    }
  });
}
"""


def main():
    val = float(sys.argv[sys.argv.index("--value") + 1])
    secs = int(sys.argv[sys.argv.index("--secs") + 1]) if "--secs" in sys.argv else 120
    os.makedirs(OUTDIR, exist_ok=True)

    device = frida.get_local_device()
    pids = [p.pid for p in device.enumerate_processes() if p.name.lower() == "pix-worker.exe"]
    sessions = []
    for pid in pids:
        try:
            s = device.attach(pid)
        except Exception as e:
            print("ATTACH_FAIL", pid, e, flush=True)
            continue
        fh = open(os.path.join(OUTDIR, "worker-watch-%d.jsonl" % pid), "w", encoding="utf-8")
        hits = []

        def handler(msg, data, pid=pid, fh=fh, hits=hits):
            if msg["type"] != "send":
                return
            p = msg["payload"]
            if p.get("k") == "pages":
                hits.append(len(p.get("pages") or []))
                print("PAGES %d" % pid, p.get("hits"), "hits /", len(p.get("pages") or []), "pages", flush=True)
            elif p.get("k") == "none":
                print("NONE %d" % pid, flush=True)
            elif p.get("k") == "w":
                fh.write(json.dumps(p) + "\n")
                print("WRITE %d" % pid, p["addr"], p["v"], flush=True)

        esc = pid
        script = s.create_script(JS.replace("%VALUE%", repr(val)))
        script.on("message", handler)
        script.load()
        sessions.append((s, fh, script))
        print("WATCH %d" % pid, flush=True)

    print("监听 %ds；现在把「质感磨皮」改成 42" % secs, flush=True)
    time.sleep(secs)
    for s, fh, script in sessions:
        fh.close()
        s.detach()


if __name__ == "__main__":
    main()
