"""P3: attach 到 pix-worker，hook OpenGL/GLES 调用，记录 uniform 名称/数值与绘制。

用法：
  python p3_worker_gl_hook.py                 # 自动找最新 pix-worker 并 hook 180 秒
  python p3_worker_gl_hook.py --pid N --secs 300

产物：exports\\worker-gl\\worker-gl-<pid>.jsonl
"""
import json
import os
import sys
import time

import frida

OUTDIR = r"D:\programss\REA\REA\exports\worker-gl"

JS = r"""
function hookAll(mod, prefix, makeHook) {
  let n = 0;
  mod.enumerateExports().forEach(function (e) {
    if (e.name.indexOf(prefix) === 0) {
      try { Interceptor.attach(e.address, makeHook(e.name)); n++; } catch (err) {}
    }
  });
  return n;
}

const mods = [];
["opengl32.dll", "libGLESv2.dll", "nvoglv64.dll", "libglapi.dll", "opengl32sw_w.dll"].forEach(function (nm) {
  const m = Process.findModuleByName(nm);
  if (m) mods.push(m);
});
send({k: "mods", list: mods.map(function (m) { return m.name; }),
      all: Process.enumerateModules().map(function (m) { return m.name; })
             .filter(function (n) { return /gl|d3d|dxgi|vulkan/i.test(n); })});
if (!mods.length) { send({k: "no_gl"}); } else {
let curProg = null;
let count = 0;
const LIMIT = 4000;

function sendRec(o) {
  if (count++ > LIMIT) return;
  send(o);
}

try {
  const wgl = Process.getModuleByName("opengl32.dll").getExportByName("wglGetProcAddress");
  Interceptor.attach(wgl, {
    onEnter(args) { try { this.n = args[0].readCString(); } catch (e) { this.n = null; } },
    onLeave(ret) { sendRec({k: "proc", name: this.n, addr: ret.toString()}); }
  });
} catch (e) {}

mods.forEach(function (m) {
  // uniform 名 -> location
  try {
    Interceptor.attach(m.getExportByName("glGetUniformLocation"), {
      onEnter(args) {
        this.prog = args[0].toInt32();
        this.name = (function () {
          try { return args[1].readCString(); } catch (e) { return null; }
        })();
      },
      onLeave(ret) {
        sendRec({k: "loc", prog: this.prog, name: this.name, loc: ret.toInt32()});
      }
    });
  } catch (e) {}

  ["glUniform1f", "glUniform1i", "glUniform2f", "glUniform3f", "glUniform4f"].forEach(function (fn) {
    hookAll(m, fn, function (name) {
      return {
        onEnter(args) {
          const n = name.length === 11 ? 1 : (name.charCodeAt(10) - 48);
          const vals = [];
          for (let i = 0; i < n; i++) {
            vals.push(fn.indexOf("i") > 0 && name.indexOf("glUniform1i") === 0
                      ? args[1 + i].toInt32() : args[1 + i].toFloat());
          }
          sendRec({k: "u", fn: name, prog: curProg, loc: args[0].toInt32(), v: vals});
        }
      };
    });
  });

  ["glUniform1fv", "glUniform2fv", "glUniform3fv", "glUniform4fv",
   "glUniform1iv", "glUniform2iv", "glUniform3iv", "glUniform4iv"].forEach(function (fn) {
    hookAll(m, fn, function (name) {
      return {
        onEnter(args) {
          const n = name.charCodeAt(10) - 48;
          const cnt = args[1].toInt32();
          const vals = [];
          const base = args[2];
          const take = Math.min(n * cnt, 64);
          for (let i = 0; i < take; i++) {
            vals.push(name.slice(-2) === "iv" ? base.add(i * 4).readS32()
                                             : base.add(i * 4).readFloat());
          }
          sendRec({k: "uv", fn: name, prog: curProg, loc: args[0].toInt32(), n: cnt, v: vals});
        }
      };
    });
  });

  ["glUniformMatrix2fv", "glUniformMatrix3fv", "glUniformMatrix4fv"].forEach(function (fn) {
    hookAll(m, fn, function (name) {
      return {
        onEnter(args) {
          const dim = name.charCodeAt(18) - 48;
          const cnt = args[1].toInt32();
          const ptr = args[3];
          const vals = [];
          const take = Math.min(dim * dim * cnt, 64);
          for (let i = 0; i < take; i++) vals.push(ptr.add(i * 4).readFloat());
          sendRec({k: "um", fn: name, prog: curProg, loc: args[0].toInt32(), n: cnt, v: vals});
        }
      };
    });
  });

  try {
    Interceptor.attach(m.getExportByName("glUseProgram"), {
      onEnter(args) { curProg = args[0].toInt32(); sendRec({k: "use", prog: curProg}); }
    });
  } catch (e) {}

  ["glDrawElements", "glDrawArrays", "glDrawRangeElements"].forEach(function (fn) {
    hookAll(m, fn, function (name) {
      return { onEnter(args) { sendRec({k: "draw", fn: name, prog: curProg}); } };
    });
  });

  try {
    Interceptor.attach(m.getExportByName("glTexImage2D"), {
      onEnter(args) {
        sendRec({k: "tex", w: args[3].toInt32(), h: args[4].toInt32(),
                 fmt: args[6].toInt32(), ifmt: args[2].toInt32()});
      }
    });
  } catch (e) {}

  try {
    Interceptor.attach(m.getExportByName("glBufferData"), {
      onEnter(args) { sendRec({k: "buf", size: args[1].toInt32(), usage: args[3].toInt32()}); }
    });
  } catch (e) {}
});
send({k: "hooked", mods: mods.map(function (m) {
  return {name: m.name, glExports: m.enumerateExports().filter(function (e) {
    return e.name.indexOf("gl") === 0;
  }).length};
})});
}
"""


def pick_worker(device):
    procs = [p for p in device.enumerate_processes() if p.name.lower() == "pix-worker.exe"]
    return procs[-1].pid if procs else None


def main():
    pid_arg = None
    secs = 180
    if "--pid" in sys.argv:
        pid_arg = int(sys.argv[sys.argv.index("--pid") + 1])
    if "--secs" in sys.argv:
        secs = int(sys.argv[sys.argv.index("--secs") + 1])

    os.makedirs(OUTDIR, exist_ok=True)
    device = frida.get_local_device()
    pids = [pid_arg] if pid_arg else [p.pid for p in device.enumerate_processes()
                                     if p.name.lower() == "pix-worker.exe"]
    if not pids:
        print("NO pix-worker; 请先启动客户端")
        return

    sessions = []
    for pid in pids:
        try:
            session = device.attach(pid)
        except Exception as e:
            print("ATTACH_FAIL %d %s" % (pid, e), flush=True)
            continue
        out = os.path.join(OUTDIR, "worker-gl-%d.jsonl" % pid)
        fh = open(out, "w", encoding="utf-8")

        def make_handler(fh, pid):
            def on_message(msg, data):
                if msg["type"] == "send":
                    p = msg["payload"]
                    if p.get("k") == "mods":
                        print("MODS %d" % pid, p["list"], "| runtime gl/d3d:", p["all"], flush=True)
                        return
                    if p.get("k") == "no_gl":
                        print("NO_GL_MODULE %d" % pid, flush=True)
                        return
                    if p.get("k") == "hooked":
                        print("HOOKED %d" % pid, p.get("mods"), flush=True)
                        return
                    fh.write(json.dumps(p, ensure_ascii=False) + "\n")
                else:
                    print("MSG %d" % pid, msg, flush=True)
            return on_message

        script = session.create_script(JS)
        script.on("message", make_handler(fh, pid))
        script.load()
        sessions.append((session, fh))
        print("ATTACHED %d -> %s" % (pid, out), flush=True)

    print("记录 %ds；现在去操作磨皮 / 液化 / 背景替换" % secs, flush=True)
    time.sleep(secs)
    for session, fh in sessions:
        fh.close()
        session.detach()

    print("DONE", OUTDIR, flush=True)


if __name__ == "__main__":
    main()
