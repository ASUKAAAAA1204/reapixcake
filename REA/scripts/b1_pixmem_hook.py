"""B1: 运行期验证 PixMemory* 与资源载荷的关系。

做法：Frida attach 全部 pix-worker.exe，按 RVA 挂钩
- 基址 + 0x100e5b0：PixMemoryEncryptOrDecrypt 实现，签名 (data, &size, keyStr)
- 基址 + 0x306af80：key getter（返回 MSVC std::string*）
- 基址 + 0x8c6b7e0：调用点（仅计数，用于确认调用频次）
入口被 Virbox 虚拟化为 jmp 分发器，仍可在入口处读参数。

产物：exports/b1-worker/pixmem-calls.jsonl
用法：python b1_pixmem_hook.py --secs 300
"""
import argparse
import json
import os
import time

import frida

OUT = r"D:\programss\REA\REA\exports\b1-worker\pixmem-calls.jsonl"

JS = r"""
const RV_IMPL = 0x100e5b0;
const RV_KEY  = 0x306af80;
const RV_CALL = 0x8c6b7e0;
let counts = {impl: 0, key: 0};
const seen = {};

function hex(p, n) {
  try {
    const b = p.readByteArray(n);
    if (!b) return '';
    const a = new Uint8Array(b);
    let s = '';
    for (let i = 0; i < a.length; i++) s += ('0' + a[i].toString(16)).slice(-2);
    return s;
  } catch (e) { return ''; }
}

function readKey(p) {
  try {
    const ptr = p.readPointer();
    const len = p.add(8).readU64().toString();
    const n = parseInt(len);
    if (n > 0 && n < 512) return ptr.readUtf8String(n) || '';
  } catch (e) {}
  try { return p.readUtf8String(256) || ''; } catch (e) { return ''; }
}

function attach(addr, kind) {
  Interceptor.attach(addr, {
    onEnter(args) {
      counts[kind]++;
      const rec = {kind: kind, n: counts[kind], ts: Date.now()};
      if (kind === 'impl') {
        try {
          const data = args[0];
          const sp = args[1];
          const keyp = args[2];
          const size = parseInt(sp.readU64().toString());
          rec.size = size;
          rec.key = readKey(keyp);
          rec.head = hex(data, 32);
          rec.data_ptr = data.toString();
        } catch (e) { rec.err = String(e); }
        if (counts.impl > 2000) return;
        // 去重：同 (size, head) 只报一次
        const k = rec.size + '|' + rec.head;
        if (seen[k]) return;
        seen[k] = 1;
      }
      send(rec);
    }
  });
  send({event: 'hooked', kind: kind, addr: addr.toString()});
}

function hookModule(m) {
  const base = m.base;
  attach(base.add(RV_IMPL), 'impl');
  attach(base.add(RV_KEY), 'key');
  // 调用点 0x8c6b7e0 位于函数中部，挂钩易触发完整性校验，改为只钩函数入口
}

function findWorker() {
  try { return Process.getModuleByName('pix-worker.exe'); } catch (e) { return null; }
}
const m = findWorker();
if (m) hookModule(m);
else {
  const iv = setInterval(function () {
    const mm = findWorker();
    if (mm) { clearInterval(iv); hookModule(mm); }
  }, 200);
}
send({event: 'ready'});
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--secs", type=int, default=300)
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--interval", type=float, default=0.3)
    args = ap.parse_args()
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    fh = open(args.out, "a", encoding="utf-8")

    device = frida.get_local_device()
    sessions = {}

    def attach_pid(pid):
        if pid in sessions:
            return
        try:
            session = device.attach(pid)
            session.on("detached", lambda reason, *a: sessions.pop(pid, None))
            script = session.create_script(JS)
            script.on("message", lambda msg, data: on_message(pid, msg, data))
            script.load()
            sessions[pid] = session
            print("attached", pid, flush=True)
        except Exception as e:
            print("attach fail", pid, e, flush=True)

    def drop_dead(alive_pids):
        for pid, session in list(sessions.items()):
            if pid in alive_pids:
                continue
            try:
                session.detach()
            except Exception:
                pass
            sessions.pop(pid, None)

    def on_message(pid, msg, data):
        if msg.get("type") != "send":
            print("script error", pid, msg, flush=True)
            return
        p = msg["payload"]
        if p.get("event"):
            print(pid, p, flush=True)
            return
        p["pid"] = pid
        fh.write(json.dumps(p, ensure_ascii=False) + "\n")
        fh.flush()
        if p.get("kind") == "impl":
            print("[impl] pid=%s size=%s key=%r head=%s" %
                  (pid, p.get("size"), p.get("key"), (p.get("head") or "")[:32]), flush=True)

    seen_pids = set()
    t0 = time.time()
    while time.time() - t0 < args.secs:
        try:
            procs = device.enumerate_processes()
            workers = {pr.pid for pr in procs if pr.name.lower() == "pix-worker.exe"}
            drop_dead(workers)
            for pid in workers:
                if pid not in seen_pids:
                    seen_pids.add(pid)
                    attach_pid(pid)
        except Exception as e:
            print("enum fail", e, flush=True)
        time.sleep(args.interval)
    print("done sessions=%d -> %s" % (len(sessions), args.out), flush=True)
    for s in sessions.values():
        try:
            s.detach()
        except Exception:
            pass
    fh.close()


if __name__ == "__main__":
    main()
