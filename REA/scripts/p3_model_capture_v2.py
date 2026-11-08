# -*- coding: utf-8 -*-
"""
P3 模型采集 v2 — 针对 AI 背景替换触发的桌面模型加载。
覆盖两类进程：
  pix-worker.exe：LookupModelPath @ 0x3538a0 + appendModel @ 0xf5a7f0 + I/O
  pixcake.exe  ：仅 IAT 级（CreateFileW / ReadFile），避免内部 attach 触发壳退出
I/O 钩子捕获：
  - 外部模型文件（路径含 matting/model/mnn/hash/ts_res）的读缓冲
  - pixcook 容器上的大读（>64KB），覆盖从容器取模型载荷的路径
输出：REA/exports/p3-models/model-capture-<pid>.jsonl
       REA/exports/p3-models/buffers/<pid>-<handle>-<seq>.bin
"""
import frida, sys, time, json, os, threading

OUT = r"D:\programss\REA\REA\exports\p3-models"
os.makedirs(os.path.join(OUT, "buffers"), exist_ok=True)

# pix-worker 内部函数 RVA（来自 p3-model-xref.json / b1 链路，版本 10.1.0.6012）
RVA_LOOKUP = 0x3538a0
RVA_APPEND = 0xf5a7f0

MODEL_PATH_KW = ("matting", "model", ".mnn", "hairfly", "seg_", "parsing",
                 "ts_res", "pixcook", "hash", "inpaint", "res.zip", "bg.zip")

JS = r"""
'use strict';
const TARGET = {};
const INTERNAL_HOOKS = __INTERNAL__;
const handles = {};          // handle(int) -> {path, isModel, isPixcook, reads}
const seenPaths = {};        // dedup CreateFileW logging
let seq = 0;

function isModelPath(p){
  const s = p.toLowerCase();
  return %KW%.some(k => s.includes(k));
}
function isPixcookPath(p){ return p.toLowerCase().includes('pixcook'); }

// ---- MSVC std::string 读取 ----
function readStdString(p){
  try {
    const sz = p.add(0x10).readU64().toString();
    const n = parseInt(sz);
    if (n <= 0 || n > 4*1024*1024) return {len:n, s:'<invalid>'};
    let dataPtr;
    if (n < 16) dataPtr = p;
    else dataPtr = p.readPointer();
    return {len:n, s: dataPtr.readUtf8String(n)};
  } catch(e){ return {len:0, s:'<err>'}; }
}

function log(obj){ send({type:'log', data:obj}); }

function setupIO(){
  // Frida 17.25：静态 Module.getExportByName 已移除，用 findGlobalExportByName
  let CF, RF;
  try { CF = Module.findGlobalExportByName("CreateFileW"); }
  catch(e){ log({ev:'hookFail', name:'CreateFileW', err:String(e)}); }
  try { RF = Module.findGlobalExportByName("ReadFile"); }
  catch(e){ log({ev:'hookFail', name:'ReadFile', err:String(e)}); }
  // CreateFileW
  try {
    if (!CF) throw new Error('no export');
    Interceptor.attach(CF, {
      onEnter(args){ this.path = args[0].readUtf16String(); },
      onLeave(ret){
        const h = ret.toInt32();
        if (h <= 0) return;
        const p = this.path || '';
        handles[h] = { path:p, isModel:isModelPath(p), isPixcook:isPixcookPath(p), reads:0, off:0 };
        // 去重记录所有新建文件打开（便于观察客户端是否在活动）
        if (!seenPaths[p]) {
          seenPaths[p] = 1;
          log({ev:'CreateFileW', handle:h, path:p, model:handles[h].isModel, pixcook:handles[h].isPixcook});
        }
      }
    });
    log({ev:'hook', name:'CreateFileW'});
  } catch(e){ log({ev:'hookFail', name:'CreateFileW', err:String(e)}); }
  // ReadFile — 只记录模型相关或 pixcook 上的大读
  try {
    if (!RF) throw new Error('no export');
    Interceptor.attach(RF, {
      onEnter(args){
        this.h=args[0].toInt32(); this.buf=args[1]; this.sz=args[2].toInt32(); this.brp=args[3];
        this.info = handles[this.h];
        this.off = this.info ? this.info.off : -1;
      },
      onLeave(ret){
        try {
          const br = this.brp.readU32();
          if (this.info) this.info.off += br;
          if (br < 131072) return;          // 只看 >128KB 的读（模型/图像量级）
          const info = this.info;
          const isModel = info ? info.isModel : false;
          const path = info ? info.path : ('<handle:'+this.h+'>');
          const tag = (++seq)+'';
          const name = Process.id + '-' + this.h + '-' + tag + '.bin';
          send({type:'buf', name:name, handle:this.h, path:path, off:this.off, size:br, isModel:isModel});
          const blob = this.buf.readByteArray(Math.min(br, 48*1024*1024));
          send({type:'blob', name:name}, blob);
        } catch(e){}
      }
    });
    log({ev:'hook', name:'ReadFile'});
  } catch(e){ log({ev:'hookFail', name:'ReadFile', err:String(e)}); }
}

function setupWorkerInternal(){
  const base = Process.findModuleByName('pix-worker.exe');
  if (!base) { log({ev:'no-worker-module'}); return; }
  const lm = base.base.add(%LOOKUP%);
  const am = base.base.add(%APPEND%);
  try {
    Interceptor.attach(lm, {
      onEnter(args){
        // 先用四种可能的布局各读一遍，靠实测确定签名
        this.a0 = args[0]; this.a1 = args[1]; this.a2 = args[2];
        this.s0 = readStdString(args[0]);
        this.s1 = readStdString(args[1]);
        this.u2 = args[2].toInt64();
      },
      onLeave(ret){
        const s0 = readStdString(this.a0);
        const s1 = readStdString(this.a1);
        log({ev:'LookupModelPath', ret:ret.toInt32(),
             a0:this.a0.toString(), a1:this.a1.toString(),
             a2:this.u2.toString(),
             in0:this.s0.s.slice(0,160), in1:this.s1.s.slice(0,160),
             out0:s0.len?s0.s.slice(0,300):'', out1:s1.len?s1.s.slice(0,300):''});
      }
    });
    log({ev:'hook', name:'LookupModelPath', addr:lm.toString()});
  } catch(e){ log({ev:'hookFail', name:'LookupModelPath', err:String(e)}); }

  try {
    Interceptor.attach(am, {
      onEnter(args){
        const s0 = readStdString(args[0]);
        const s1 = readStdString(args[1]);
        const s2 = readStdString(args[2]);
        log({ev:'appendModel', a0:args[0].toString(), a1:args[1].toString(),
             a2:args[2].toString(), a3:args[3].toString(),
             in0:s0.len?s0.s.slice(0,160):'', in1:s1.len?s1.s.slice(0,160):'',
             in2:s2.len?s2.s.slice(0,160):''});
      }
    });
    log({ev:'hook', name:'appendModel', addr:am.toString()});
  } catch(e){ log({ev:'hookFail', name:'appendModel', err:String(e)}); }
}

function main(){
  setupIO();
  log({ev:'attach', pid:Process.id, name:Process.mainModule.name});
  // 内部地址挂钩会触发 VMProtect 反调试导致 worker 退出，默认关闭
  if (INTERNAL_HOOKS && Process.mainModule.name.toLowerCase().includes('worker')) {
    setupWorkerInternal();
  }
}
main();
""".replace("%KW%", json.dumps(MODEL_PATH_KW)) \
   .replace("%INTERNAL%", "false") \
   .replace("%LOOKUP%", hex(RVA_LOOKUP)) \
   .replace("%APPEND%", hex(RVA_APPEND))


class Collector:
    def __init__(self):
        self.sessions = {}   # pid -> session
        self.files = {}      # pid -> file handle
        self.lock = threading.Lock()
        self.pending = {}    # name -> (pid, meta)

    def on_message(self, pid, msg, data):
        if msg['type'] == 'error':
            print(f"[pid {pid}] ERROR {json.dumps(msg, ensure_ascii=False)[:500]}")
            return
        payload = msg.get('payload') or {}
        t = payload.get('type')
        if t == 'buf':
            with self.lock:
                self.pending[payload['name']] = (pid, payload)
            return
        if t == 'blob':
            name = payload['name']
            with self.lock:
                item = self.pending.pop(name, None)
            if not item: return
            pid2, meta = item
            fpath = os.path.join(OUT, "buffers", name)
            with open(fpath, 'wb') as f:
                f.write(data)
            with self.lock:
                fh = self.files.get(pid2)
                if fh:
                    line = dict(meta, blob=fpath)
                    fh.write(json.dumps(line, ensure_ascii=False)+"\n"); fh.flush()
            return
        # log type
        data_blob = payload.get('data')
        with self.lock:
            fh = self.files.get(pid)
            if fh:
                fh.write(json.dumps(data_blob, ensure_ascii=False)+"\n"); fh.flush()
        print(f"[pid {pid}]", json.dumps(data_blob, ensure_ascii=False)[:200])

    def attach(self, pid, name):
        if pid in self.sessions: return
        try:
            dev = frida.get_device_manager().get_device("local")
            sess = dev.attach(pid)
            fh = open(os.path.join(OUT, f"model-capture-{pid}.jsonl"), "a", encoding="utf-8")
            self.files[pid] = fh
            script = sess.create_script(JS)
            script.on('message', lambda m, d, _pid=pid: self.on_message(_pid, m, d))
            script.load()
            self.sessions[pid] = sess
            print(f"[+] attached pid={pid} name={name}")
        except Exception as e:
            print(f"[-] attach pid={pid} failed: {e}")

    def run(self):
        dev = frida.get_device_manager().get_device("local")
        try:
            while True:
                try:
                    procs = dev.enumerate_processes()
                except Exception:
                    time.sleep(2); continue
                for p in procs:
                    n = p.name.lower()
                    if n == "pix-worker.exe" and p.pid not in self.sessions:
                        self.attach(p.pid, p.name)
                time.sleep(2)
        except KeyboardInterrupt:
            print("stopping...")
            for sess in self.sessions.values():
                try: sess.detach()
                except: pass
            for fh in self.files.values():
                try: fh.close()
                except: pass


if __name__ == "__main__":
    print("P3 model capture v2 running. Trigger AI 背景替换 in the client. Ctrl-C to stop.")
    Collector().run()
