"""P2-4：直接钩 effect.json 落盘读取的「整文件读取函数」0xb668a0，
在其返回时 dump 缓冲区，判断返回的是密文还是明文；同时钩上层 load_effect_json 0x7007af0。"""
import json, sys, time
import frida

OUT = r"D:\programss\REA\REA\exports\p2-plainbuf-capture.jsonl"
DURATION = float(sys.argv[1]) if len(sys.argv) > 1 else 120

JS = r"""
const base = Process.getModuleByName("pixcake.exe").base;
const READFN = base.add(0xb668a0);      // 整文件读取（返回 NUL 结尾缓冲）
const LOADFN = base.add(0x7007af0);     // load effect json（日志 "failed to load effect json: %s."）
const COROFN = base.add(0xe7c580);      // 协程：读取+构造 range

let seq = 0;
function mod(a){ const m = Process.findModuleByAddress(a); return m ? (m.name+"+0x"+a.sub(m.base).toString(16)) : a.toString(); }
function frames(ctx, n){ try { return Thread.backtrace(ctx, Backtracer.ACCURATE).slice(0,n).map(mod); } catch(e){ return [String(e)]; } }

// 尝试多种方式取路径
function tryPath(p){
  const o = {};
  try { o.cstr = p.readUtf8String(); } catch(e) {}
  try {
    const d = p.readPointer();
    const n = p.add(8).readPointer();
    o.ss_ptr = d.toString(); o.ss_size = n.toString();
    if (!d.isNull()) o.ss = d.readUtf8String(512);
  } catch(e) {}
  try { o.raw = hexdump(p, {length: 0x40, ansi:false}).replace(/\r?\n/g, " | "); } catch(e) {}
  return o;
}

const stats = { read: 0, plain: 0, cipher: 0 };

Interceptor.attach(READFN, {
  onEnter(args) {
    this.seq = ++seq;
    this.path = tryPath(args[0]);
    this.bt = frames(this.context, 8);
  },
  onLeave(ret) {
    try {
      const p = ret;
      if (p.isNull()) return;
      stats.read++;
      let n = 0, bytes = null;
      try { bytes = p.readByteArray(4096); } catch(e) {}
      let view = null;
      if (bytes) { view = new Uint8Array(bytes); }
      let b0 = -1;
      if (view && view.length) {
        b0 = view[0];
        for (let i = 0; i < view.length; i++) { if (view[i] === 0) { n = i; break; } }
        if (n === 0) n = view.length;
      }
      let preview = null, isPlain = false;
      if (view && b0 === 0x7b) {
        isPlain = true; stats.plain++;
        try { preview = p.readUtf8String(Math.min(n, 400)); } catch(e) {}
      } else if (b0 >= 0x80) { stats.cipher++; }
      // 只对前 12 次明文做完整 dump；其余记录元数据
      const rec = { k: "read", seq: this.seq, path: this.path, n: n, b0: b0 === -1 ? null : "0x"+b0.toString(16),
                    plain: isPlain, preview: preview, bt: this.bt };
      if (isPlain && stats.plain <= 12) rec.dump = p.readByteArray(Math.min(n, 8192)) ? "inline" : null;
      send(rec, isPlain && stats.plain <= 12 ? p.readByteArray(Math.min(n, 8192)) : null);
      if (stats.read >= 300) send({ k: "stats", s: stats });
    } catch (e) { send({ k: "err", e: "leave:" + e }); }
  }
});

Interceptor.attach(LOADFN, {
  onEnter(args) {
    send({ k: "load", rcx: args[0].toString(), rdx: args[1].toString(), r8: args[2].toString(),
           r8mem: tryPath(args[2]), bt: frames(this.context, 6) });
  }
});

Interceptor.attach(COROFN, {
  onEnter(args) {
    send({ k: "coro", p1: args[0].toString(), p2: args[1].toString(), path: tryPath(args[0]) });
  }
});

send({ k: "ready", base: base.toString() });
"""

lines = open(OUT, "w", encoding="utf-8")
count = {"n": 0}
def on_message(msg, data):
    if msg["type"] != "send":
        print("script error:", msg.get("stack") or msg)
        return
    p = msg["payload"]
    if isinstance(p, dict) and p.get("dump") == "inline" and data:
        p["dump_hex"] = data.hex()[:2048]
    print(json.dumps(p, ensure_ascii=False)[:500])
    lines.write(json.dumps(p, ensure_ascii=False) + "\n")
    lines.flush()
    count["n"] += 1

target = None
for p in frida.get_local_device().enumerate_processes():
    if p.name == "pixcake.exe":
        target = p
        break
if not target:
    print("pixcake.exe 未运行")
    sys.exit(1)
s = frida.attach(target.pid)
sc = s.create_script(JS)
sc.on("message", on_message)
sc.load()
print("attached", target.name, target.pid)

time.sleep(DURATION)
lines.close()
print("done events=", count["n"], "->", OUT)
