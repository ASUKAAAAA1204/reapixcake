"""P3: 用差分内存扫描验证「UI 强度 -> worker 参数」是否真的落进 pix-worker。

两阶段用法（中间由人改一次滑块）：
  python p3_param_memscan.py --value 37 --out exports\\worker-scan-a.json
  （把磨皮强度改成 42）
  python p3_param_memscan.py --value 42 --prev exports\\worker-scan-a.json --out exports\\worker-scan-b.json

对比项：float(v)、float(v/100)、double(v)、int32(v)；--prev 时输出同地址且值变化的命中。
"""
import json
import os
import sys

import frida

JS = r"""
rpc.exports.scan = function (patterns) {
  const out = {};
  patterns.forEach(function (pat, i) {
    const hits = [];
    Process.enumerateRanges({ protection: "rw", coalesce: true }).forEach(function (r) {
      if (r.file && !/heap|private/i.test(r.file.path || "")) return;
      if (r.size > (512 * 1024 * 1024)) return;
      try {
        const m = Memory.scanSync(r.base, r.size, pat);
        for (let k = 0; k < m.length && hits.length < 4000; k++) hits.push(m[k].address.toString());
      } catch (e) {}
    });
    out[i] = hits;
  });
  return out;
};
"""


def hexpat(v, kind):
    import struct
    if kind == "f32":
        b = struct.pack("<f", v)
    elif kind == "f64":
        b = struct.pack("<d", v)
    else:
        b = struct.pack("<i", int(v))
    return " ".join("%02x" % x for x in b)


def main():
    val = float(sys.argv[sys.argv.index("--value") + 1])
    out = sys.argv[sys.argv.index("--out") + 1]
    prev = sys.argv[sys.argv.index("--prev") + 1] if "--prev" in sys.argv else None

    kinds = [("f32", val, "float"), ("f32", val / 100.0, "float/100"),
             ("f64", val, "double"), ("f64", val / 100.0, "double/100"),
             ("i32", val, "int32")]
    pats = [hexpat(v, k) for k, v, _ in kinds]

    device = frida.get_local_device()
    pids = [p.pid for p in device.enumerate_processes() if p.name.lower() == "pix-worker.exe"]
    res = {}
    for pid in pids:
        try:
            session = device.attach(pid)
        except Exception as e:
            res[pid] = {"error": str(e)[:80]}
            continue
        script = session.create_script(JS)
        script.load()
        hits = script.exports_sync.scan(pats)
        res[pid] = {kinds[i][2]: hits.get(str(i), hits.get(i, [])) for i in range(len(pats))}
        session.detach()

    payload = {"value": val, "per_pid": res}
    if prev and os.path.exists(prev):
        old = json.load(open(prev, encoding="utf-8"))
        same = {}
        for pid, now in res.items():
            before = (old.get("per_pid") or {}).get(pid) or {}
            for kind, addrs in now.items():
                if not isinstance(addrs, list):
                    continue
                s = same.setdefault(pid, {})
                s[kind] = sorted(set(addrs) & set(before.get(kind) or []))
        payload["same_address"] = same

    json.dump(payload, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for pid, v in res.items():
        if "error" in v:
            print(pid, "ERR", v["error"])
            continue
        print(pid, {k: (len(a) if isinstance(a, list) else a) for k, a in v.items()})
    if "same_address" in payload:
        for pid, v in payload["same_address"].items():
            print("SAME", pid, {k: len(a) for k, a in v.items()})


if __name__ == "__main__":
    main()
