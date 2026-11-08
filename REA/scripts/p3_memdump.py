# -*- coding: utf-8 -*-
"""
P3 内存快照 — 触发本地 AI 功能后，把 pix-worker 的私有可写内存整段落盘，
再用离线脚本扫描 MNN/flatbuffer 模型。

用法：
  1) 运行本脚本（保持后台）
  2) 在客户端触发「智能抠像 / 背景图层」等本地功能
  3) 创建触发器文件 exports/p3-models/DUMP（内容为 tag）
  4) 脚本自动 dump 到 exports/p3-models/mem/<tag>.bin + .json
"""
import frida, os, sys, time, json

ROOT = r"D:\programss\REA\REA\exports\p3-models"
OUT = os.path.join(ROOT, "mem")
TRIGGER = os.path.join(ROOT, "DUMP")
os.makedirs(OUT, exist_ok=True)

JS = r"""
'use strict';
const OUT = __OUT__;
const CH = 1048576;

function log(o){ send({t:'log', d:o}); }

function dump(tag){
  const ranges = Process.enumerateRanges({protection:'rw', coalesce:true});
  const f = new File(OUT + "/" + tag + ".bin", "wb");
  const map = [];
  let off = 0;
  for (let i = 0; i < ranges.length; i++){
    const r = ranges[i];
    let ok = true;
    for (let o = 0; o < r.size; o += CH){
      const n = Math.min(CH, r.size - o);
      let buf = null;
      try { buf = r.base.add(o).readByteArray(n); } catch(e){ ok = false; }
      if (buf) f.write(buf);
      else f.write(new ArrayBuffer(n));
    }
    map.push({base: r.base.toString(), size: r.size, off: off, ok: ok});
    off += r.size;
    if (i % 40 === 0) log({dump:i, total:ranges.length, off:off});
  }
  f.flush(); f.close();
  const mf = new File(OUT + "/" + tag + ".json", "wb");
  mf.write(JSON.stringify({pid: Process.id, ranges: map}));
  mf.flush(); mf.close();
  return {tag: tag, bytes: off, ranges: ranges.length};
}
rpc.exports = {
  memory: function(){
    let t = 0; Process.enumerateRanges({protection:'rw', coalesce:true}).forEach(r=>t+=r.size);
    return t;
  },
  dump: dump,
  regions: function(){
    return Process.enumerateRanges({protection:'rw', coalesce:true}).map(r=>({base:r.base.toString(), size:r.size}));
  }
};
""".replace("__OUT__", json.dumps(OUT))


def main():
    dev = frida.get_device_manager().get_device("local")
    sessions = []
    print("waiting for pix-worker ...")
    while True:
        procs = [p for p in dev.enumerate_processes() if p.name.lower() == "pix-worker.exe"]
        for p in procs:
            if any(pp.pid == p.pid for pp, _, _ in sessions):
                continue
            try:
                s = dev.attach(p.pid)
                sc = s.create_script(JS)
                sc.on('message', lambda m, d, _p=p: print("[%s]" % _p.pid,
                        m.get('payload') if m['type'] == 'send' else m))
                sc.load()
                print("[+] attached", p.pid, p.name,
                      "rw_bytes=%.1fMB" % (sc.exports_sync.memory() / 1048576))
                sessions.append((p, s, sc))
            except Exception as e:
                print("[-] attach", p.pid, "failed:", e)
        if len([1 for _, s, _ in sessions if not s.is_detached]) > 0:
            break
        time.sleep(2)

    print("ready. create trigger file:", TRIGGER)
    # 清理已退出会话
    sessions[:] = [(p, s, sc) for p, s, sc in sessions if not s.is_detached]
    while True:
        if os.path.exists(TRIGGER):
            try:
                tag = open(TRIGGER, "r", encoding="utf-8").read().strip() or time.strftime("%H%M%S")
            except Exception:
                tag = time.strftime("%H%M%S")
            os.remove(TRIGGER)
            for p, s, sc in sessions:
                if not s.is_detached:
                    try:
                        r = sc.exports_sync.dump(tag + "-" + str(p.pid))
                        print("[dump]", p.pid, r.tag, "%.1fMB" % (r.bytes / 1048576))
                    except Exception as e:
                        print("[dump] failed", p.pid, e)
        time.sleep(0.4)


if __name__ == "__main__":
    main()
