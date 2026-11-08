"""P1/P3：AIGC 单次额度前的全量采集探针（零额度可干跑）。

只挂外部 DLL（libssl / Qt5Network / Qt5Core / Qt5Gui），不触碰 pixcake.exe 内部地址，
避免 VMProtect 完整性检测。采集四类数据：

  1. libssl!SSL_write / SSL_read 的原始明文分片（按 SSL* 分文件）
  2. Qt5Network!QNetworkAccessManager::post 的 QByteArray 请求体（多部件兜底）
  3. Qt5Core!qUncompress 入参（压缩）与返回（解压后）QByteArray
  4. Qt5Gui!QImage::fromData 入参（待解码字节 + format 串）

用法：
  # 采集（attach 到已启动客户端，最稳）
  python p3_aigc_capture.py --pid <pid> --secs 600 --out-dir exports\\p3-aigc-shot
  # 干跑（只验证 hook 安装，不进行任何 UI 操作）
  python p3_aigc_capture.py --pid <pid> --secs 60 --dry-run
  # 仅重组已有原始分片
  python p3_aigc_capture.py --reassemble-only exports\\p3-aigc-shot
"""
import argparse
import json
import os
import re
import sys
import time

import frida

EXE = r"D:\programss\REA\像素蛋糕\pixcake_2\pixcake.exe"
CWD = r"D:\programss\REA\像素蛋糕\pixcake_2"
DEFAULT_OUT = r"D:\programss\REA\REA\exports\p3-aigc-shot"

JS = r"""
'use strict';
const hooked = {};
let qba = { size: null, data: null };

function emit(o) { try { send(o); } catch (e) {} }
function emitRaw(meta, ptr, len) {
  try { send(meta, ptr.readByteArray(len)); } catch (e) { emit({event: 'raw-fail', meta: meta, err: String(e)}); }
}
function qbaFns() {
  if (qba.size && qba.data) return qba;
  let core = null;
  try { core = Process.getModuleByName('Qt5Core.dll'); } catch (e) {}
  if (!core) return qba;
  for (const e of core.enumerateExports()) {
    if (!qba.size && e.name.indexOf('size@QByteArray') >= 0) {
      try { qba.size = new NativeFunction(e.address, 'int', ['pointer']); } catch (err) {}
    }
    if (!qba.data && e.name.indexOf('constData@QByteArray') >= 0) {
      try { qba.data = new NativeFunction(e.address, 'pointer', ['pointer']); } catch (err) {}
    }
  }
  return qba;
}
function qbaBytes(ptr, tag, extra) {
  const f = qbaFns();
  if (!f.size || !f.data) return;
  let n = 0, dp = null;
  try { n = f.size(ptr); dp = f.data(ptr); } catch (e) { return; }
  if (!dp || n <= 0) return;
  const meta = Object.assign({ event: 'raw', src: tag, len: n }, extra || {});
  emitRaw(meta, dp, n);
}

function hookSsl() {
  for (const modName of ['libssl-1_1-x64.dll', 'libssl-3-x64.dll']) {
    let m = null;
    try { m = Process.findModuleByName(modName); } catch (e) {}
    if (!m) continue;
    for (const [exp, dir] of [['SSL_write', 'w'], ['SSL_read', 'r']]) {
      const key = modName + '|' + exp;
      if (hooked[key]) continue;
      const a = m.findExportByName(exp);
      if (!a) continue;
      hooked[key] = true;
      Interceptor.attach(a, {
        onEnter(args) {
          let len = 0;
          try { len = args[2].toInt32(); } catch (e) {}
          if (len <= 0 || len > 8 * 1024 * 1024) return;
          emitRaw({ event: 'raw', src: 'ssl', dir: dir, ssl: args[0].toString(), len: len }, args[1], len);
        }
      });
      emit({ event: 'hooked', mod: modName, exp: exp });
    }
  }
}

function hookPost() {
  let m = null;
  try { m = Process.findModuleByName('Qt5Network.dll'); } catch (e) {}
  if (!m) return;
  for (const e of m.enumerateExports()) {
    if (e.name.indexOf('post@QNetworkAccessManager') < 0) continue;
    if (hooked['post']) continue;
    hooked['post'] = true;
    Interceptor.attach(e.address, {
      onEnter(args) {
        try { qbaBytes(args[2], 'post', { exp: e.name }); } catch (err) {}
      }
    });
    emit({ event: 'hooked', mod: 'Qt5Network.dll', exp: 'QNetworkAccessManager::post' });
  }
}

function hookUncompress() {
  let m = null;
  try { m = Process.findModuleByName('Qt5Core.dll'); } catch (e) {}
  if (!m) return;
  const a = m.findExportByName('?qUncompress@@YA?AVQByteArray@@PEBEH@Z');
  if (!a || hooked['qUncompress']) return;
  hooked['qUncompress'] = true;
  Interceptor.attach(a, {
    onEnter(args) {
      this.ret = args[0];
      this.src = args[1];
      this.len = 0;
      try { this.len = args[2].toInt32(); } catch (e) {}
      if (this.len > 0) emitRaw({ event: 'raw', src: 'uncompress-in', len: this.len }, this.src, this.len);
    },
    onLeave(retval) {
      try { qbaBytes(this.ret, 'uncompress-out'); } catch (e) {}
    }
  });
  emit({ event: 'hooked', mod: 'Qt5Core.dll', exp: 'qUncompress' });
}

function hookFromData() {
  let m = null;
  try { m = Process.findModuleByName('Qt5Gui.dll'); } catch (e) {}
  if (!m) return;
  for (const e of m.enumerateExports()) {
    if (e.name.indexOf('fromData@QImage') < 0) continue;
    const key = 'fromData|' + e.name;
    if (hooked[key]) continue;
    hooked[key] = true;
    const isPtr = e.name.indexOf('PEBEHPEBD') >= 0;
    Interceptor.attach(e.address, {
      onEnter(args) {
        let fmt = '';
        try { fmt = args[isPtr ? 3 : 2].readUtf8String() || ''; } catch (err) {}
        if (isPtr) {
          let n = 0;
          try { n = args[2].toInt32(); } catch (err) {}
          if (n > 0 && n < 8 * 1024 * 1024) emitRaw({ event: 'raw', src: 'qimage', len: n, fmt: fmt }, args[1], n);
        } else {
          try { qbaBytes(args[1], 'qimage-ba', { fmt: fmt }); } catch (err) {}
        }
      }
    });
    emit({ event: 'hooked', mod: 'Qt5Gui.dll', exp: e.name });
  }
}

function hookGL() {
  const fmtCh = { 0x1908: 4, 0x1907: 3, 0x80E1: 4, 0x1903: 1, 0x1909: 1, 0x190A: 2, 0x8D61: 1 };
  const typeSz = { 0x1401: 1, 0x1403: 2, 0x1405: 4, 0x1406: 4, 0x8367: 2 };
  const tex = function (m, name, wIdx, hIdx, fIdx, tIdx, pIdx) {
    const key = 'gl|' + m.name + '|' + name;
    if (hooked[key]) return;
    const a = m.findExportByName(name);
    if (!a) return;
    hooked[key] = true;
    Interceptor.attach(a, {
      onEnter(args) {
        let w = 0, h = 0, f = 0, t = 0;
        try {
          w = args[wIdx].toInt32(); h = args[hIdx].toInt32();
          f = args[fIdx].toInt32(); t = args[tIdx].toInt32();
        } catch (e) { return; }
        if (w <= 256 || h <= 256 || w > 20000 || h > 20000) return;
        const ch = fmtCh[f] || 0;
        const sz = typeSz[t] || 0;
        const n = w * h * ch * sz;
        if (!ch || n <= 0 || n > 64 * 1024 * 1024) return;
        let p = null;
        try { p = args[pIdx]; } catch (e) { return; }
        if (!p || p.isNull()) return;
        emitRaw({ event: 'raw', src: 'gltex', len: n, w: w, h: h, fmt: f, type: t }, p, n);
      }
    });
    emit({ event: 'hooked', mod: m.name, exp: name });
  };
  for (const modName of ['opengl32.dll', 'libGLESv2.dll', 'nvoglv64.dll', 'nvoglv32.dll']) {
    let m = null;
    try { m = Process.findModuleByName(modName); } catch (e) {}
    if (!m) continue;
    tex(m, 'glTexImage2D', 3, 4, 6, 7, 8);
    tex(m, 'glTexSubImage2D', 4, 5, 6, 7, 8);
  }
}

function scan() {
  try { hookSsl(); } catch (e) {}
  try { hookPost(); } catch (e) {}
  try { hookUncompress(); } catch (e) {}
  try { hookFromData(); } catch (e) {}
  try { hookGL(); } catch (e) {}
}
setInterval(scan, 500);
scan();
send({ event: 'ready' });
"""


def reassemble(dir_path):
    """把 raw 分片按 SSL* 归并成 HTTP 请求，并按 Content-Length 校验正文长度。"""
    raw_dir = os.path.join(dir_path, "raw")
    http_dir = os.path.join(dir_path, "http")
    os.makedirs(http_dir, exist_ok=True)
    streams = {}
    for name in sorted(os.listdir(raw_dir)):
        if not name.endswith(".bin"):
            continue
        path = os.path.join(raw_dir, name)
        key = name.rsplit(".", 2)[0]
        streams.setdefault(key, []).append(path)
    results = []
    for key, parts in streams.items():
        buf = b"".join(open(p, "rb").read() for p in parts)
        off = 0
        idx = 0
        while True:
            head_end = buf.find(b"\r\n\r\n", off)
            if head_end < 0:
                break
            head = buf[off:head_end].decode("utf-8", "replace")
            m = re.search(r"^Content-Length:\s*(\d+)", head, re.M | re.I)
            need = int(m.group(1)) if m else 0
            body_start = head_end + 4
            body_end = body_start + need
            if body_end > len(buf):
                results.append({"stream": key, "index": idx, "incomplete": True,
                                "need": need, "have": len(buf) - body_start})
                break
            idx += 1
            base = f"{key}_{idx:02d}"
            with open(os.path.join(http_dir, base + ".txt"), "w", encoding="utf-8") as f:
                f.write(head + "\r\n\r\n")
            if need:
                with open(os.path.join(http_dir, base + ".body"), "wb") as f:
                    f.write(buf[body_start:body_end])
            line = head.splitlines()[0]
            results.append({"stream": key, "index": idx, "line": line,
                            "content_length": need, "body_written": need,
                            "verified": True})
            off = body_end
    out = os.path.join(dir_path, "http-index.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pid", type=int, default=0)
    ap.add_argument("--secs", type=int, default=600)
    ap.add_argument("--out-dir", default=DEFAULT_OUT)
    ap.add_argument("--dry-run", action="store_true", help="只验证 hook 安装，不等待业务操作")
    ap.add_argument("--follow", default="", help="自动 attach 后续同名进程，如 pix-worker")
    ap.add_argument("--reassemble-only", default="", help="仅重组已有目录")
    args = ap.parse_args()

    if args.reassemble_only:
        res = reassemble(args.reassemble_only)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    os.makedirs(os.path.join(args.out_dir, "raw"), exist_ok=True)
    meta_path = os.path.join(args.out_dir, "raw-index.jsonl")
    fh_meta = open(meta_path, "a", encoding="utf-8")
    counters = {"raw": 0, "hooked": 0, "ready": 0}
    sessions = []
    attached = set()

    def attach_pid(device, pid):
        session = device.attach(pid)
        streams = {}

        def on_message(msg, data, _pid=pid):
            if msg.get("type") != "send":
                print("script error:", msg, flush=True)
                return
            p = msg["payload"]
            ev = p.get("event")
            counters[ev] = counters.get(ev, 0) + 1
            if ev == "raw":
                ssl = str(p.get("ssl", "-")).replace("0x", "")
                key = "p%d_%s_%s_%s" % (_pid, p.get("src"), p.get("dir", "-"), ssl)
                fh = streams.get(key)
                if fh is None:
                    fh = open(os.path.join(args.out_dir, "raw", key + ".bin"), "ab")
                    streams[key] = fh
                if data:
                    fh.write(data)
                    fh.flush()
                p["file"] = key + ".bin"
                p["saved"] = len(data or b"")
                p["pid"] = _pid
                fh_meta.write(json.dumps(p, ensure_ascii=False) + "\n")
                fh_meta.flush()
                return
            if ev in ("ready", "hooked"):
                print("[%d][%s] %s!%s" % (_pid, ev, p.get("mod", ""), p.get("exp", "")), flush=True)
                fh_meta.write(json.dumps(p, ensure_ascii=False) + "\n")
                fh_meta.flush()
                return
            print("[%d][%s] %s" % (_pid, ev, json.dumps(p, ensure_ascii=False)[:200]), flush=True)

        script = session.create_script(JS)
        script.on("message", on_message)
        script.load()
        sessions.append({"pid": pid, "session": session, "streams": streams})
        attached.add(pid)
        return session

    device = frida.get_local_device()
    if args.pid:
        pid = args.pid
        print(f"attaching pid={pid}", flush=True)
        attach_pid(device, pid)
    else:
        pid = device.spawn([EXE], cwd=CWD)
        print(f"spawned pid={pid}", flush=True)
        attach_pid(device, pid)
        device.resume(pid)
    time.sleep(1.0)
    if counters.get("ready", 0) == 0:
        print("FATAL: agent 未 ready", flush=True)
        return 2
    print("hook 安装完成:", json.dumps(counters, ensure_ascii=False), flush=True)
    if args.dry_run:
        print("dry-run：仅验证 hook，不做业务操作", flush=True)
    t0 = time.time()
    try:
        while time.time() - t0 < args.secs:
            time.sleep(1)
            if args.follow:
                try:
                    for proc in device.enumerate_processes():
                        if proc.name.lower().startswith(args.follow) and proc.pid not in attached:
                            print("follow new worker pid=%d" % proc.pid, flush=True)
                            try:
                                attach_pid(device, proc.pid)
                            except Exception as exc:
                                print("follow attach error:", exc, flush=True)
                except Exception as exc:
                    print("follow enum error:", exc, flush=True)
            if args.dry_run and time.time() - t0 > 5:
                break
    except KeyboardInterrupt:
        pass
    for item in sessions:
        for fh in item["streams"].values():
            fh.close()
        try:
            item["session"].detach()
        except Exception:
            pass
    fh_meta.close()
    res = reassemble(args.out_dir)
    print("reassembled:", json.dumps(res[-5:], ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
