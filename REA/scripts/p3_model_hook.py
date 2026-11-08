"""P3: 运行期采集模型加载路径与参数（attach pix-worker）。

目标：确认 builtin 模型如何从 hashId 解析到具体资源/文件，并判断是否有
解密后的模型文件或 buffer 可直接取得。

Hook 点（RVA 来自 exports/p3-model-xref.json 的静态定位）：
  0x3538a0  LookupModelPath(rcx=ctx, rdx=std::string* key, r8d=hashId)
  0xf5a7f0  appendModel（日志 "appendModel: model not found"）
  0xf0fe70  LookupModelPath 内的存在性判定（返回 bool）
  kernel32!CreateFileW  只记录与 model/数字 ID 相关的路径

用法：
  python p3_model_hook.py --secs 300
  python p3_model_hook.py --pid N --secs 300

产物：exports\\p3-models\\model-hook-<pid>.jsonl
"""
import json
import os
import sys
import time

import frida

OUTDIR = r"D:\programss\REA\REA\exports\p3-models"
LOOKUP_RVA = 0x3538a0
APPEND_RVA = 0xf5a7f0

JS = r"""
const MOD = "pix-worker.exe";
const LOOKUP = 0x3538a0;
const APPEND = 0xf5a7f0;

function strAt(p) {
  try {
    const size = p.add(0x10).readU64();
    if (size.compare(0) < 0 || size.compare(0x1000) > 0) return null;
    let q = p;
    if (p.add(0x18).readU64().compare(0x10) >= 0) q = p.readPointer();
    return q.readUtf8String(size.toNumber());
  } catch (e) { return null; }
}

function numAt(p) {
  try { return p.readU32(); } catch (e) { return null; }
}

const mod = Process.findModuleByName(MOD);
if (!mod) { send({k: "no_module", mods: Process.enumerateModules().map(m => m.name)}); }
else {
  let n = 0;
  try {
    Interceptor.attach(mod.base.add(LOOKUP), {
      onEnter(args) {
        this.hash = args[2].toInt32() >>> 0;
        this.key = strAt(args[1]);
        this.ctx = args[0];
        send({k: "lookup", hash: this.hash, key: this.key, ctx: this.ctx.toString()});
      },
      onLeave(ret) {
        send({k: "lookup_ret", hash: this.hash, key: this.key, ret: ret.toInt32()});
      }
    });
    n++;
  } catch (e) { send({k: "hook_fail", fn: "lookup", err: e.message}); }

  try {
    Interceptor.attach(mod.base.add(APPEND), {
      onEnter(args) {
        send({k: "append", a0: args[0].toString(), a1: args[1].toString(),
              a2: args[2].toString(), a3: args[3].toString(),
              s0: strAt(args[0]), s1: strAt(args[1]), n0: numAt(args[0]), n1: numAt(args[1])});
      }
    });
    n++;
  } catch (e) { send({k: "hook_fail", fn: "append", err: e.message}); }

  try {
    const k32 = Process.getModuleByName("kernel32.dll");
    const cf = k32.getExportByName("CreateFileW");
    if (cf) {
      Interceptor.attach(cf, {
        onEnter(args) {
          let p = null;
          try { p = args[0].readUtf16String(); } catch (e) {}
          if (p && (/model/i.test(p) || /\d{6,12}/.test(p) || /ts_resources/i.test(p) ||
                    /pixcook/i.test(p))) send({k: "open", path: p});
        }
      });
      n++;
    }
  } catch (e) { send({k: "hook_fail", fn: "CreateFileW", err: e.message}); }

  send({k: "hooked", n: n, base: mod.base.toString()});
}
"""


def attach_one(device, pid, sessions):
    try:
        session = device.attach(pid)
    except Exception as e:
        print("ATTACH_FAIL %d %s" % (pid, e), flush=True)
        return False
    out = os.path.join(OUTDIR, "model-hook-%d.jsonl" % pid)
    fh = open(out, "w", encoding="utf-8")

    def on_message(msg, data):
        if msg["type"] != "send":
            print("MSG %d %s" % (pid, msg), flush=True)
            return
        p = msg["payload"]
        if p.get("k") in ("hooked", "no_module", "hook_fail"):
            print("CTRL %d %s" % (pid, p), flush=True)
        fh.write(json.dumps(p, ensure_ascii=False) + "\n")
        fh.flush()

    script = session.create_script(JS)
    script.on("message", on_message)
    script.load()
    sessions.append((session, fh))
    print("ATTACHED %d -> %s" % (pid, out), flush=True)
    return True


def main():
    secs = 300
    pid_arg = None
    if "--secs" in sys.argv:
        secs = int(sys.argv[sys.argv.index("--secs") + 1])
    if "--pid" in sys.argv:
        pid_arg = int(sys.argv[sys.argv.index("--pid") + 1])

    os.makedirs(OUTDIR, exist_ok=True)
    device = frida.get_local_device()
    sessions = []

    # --watch：持续扫描新出现的 pix-worker 并立即挂载，用于捕获进程启动期的模型注册
    if "--watch" in sys.argv:
        deadline = time.time() + secs
        tries = {}
        while time.time() < deadline:
            try:
                procs = device.enumerate_processes()
            except Exception:
                procs = []
            for p in procs:
                if p.name.lower() != "pix-worker.exe":
                    continue
                if tries.get(p.pid, 0) < 0:
                    continue
                if attach_one(device, p.pid, sessions):
                    tries[p.pid] = -1
                else:
                    tries[p.pid] = tries.get(p.pid, 0) + 1
                    if tries[p.pid] >= 5:
                        tries[p.pid] = -1
            time.sleep(0.15)
    else:
        pids = [pid_arg] if pid_arg else [p.pid for p in device.enumerate_processes()
                                         if p.name.lower() == "pix-worker.exe"]
        if not pids:
            print("NO pix-worker; 请先启动客户端")
            return
        for pid in pids:
            attach_one(device, pid, sessions)

    print("记录 %ds；请在客户端打开一张人像照片并触发一次 AI 效果（磨皮/去瑕疵/抠图/背景替换）" % secs,
          flush=True)
    if "--watch" not in sys.argv:
        time.sleep(secs)
    for session, fh in sessions:
        fh.close()
        session.detach()
    print("DONE", OUTDIR, flush=True)


if __name__ == "__main__":
    main()
