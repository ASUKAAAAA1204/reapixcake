"""P4-B2: 原生网络栈明文抓取（Frida spawn）。

思路：客户端业务 API 不走系统代理（mitm 只命中 CEF 的 unleash），
原生 GET/POST 由 Qt5Network 的 QSslSocket 承载。hook
`QSslSocket::writeData`（明文入加密层前）与 `readData`（解密后），
落盘 `exports/p4-flows/native-ssl.jsonl`。

用法：
  python p4_native_ssl_hook.py --secs 90
前置：客户端需已关闭（脚本自行 spawn），运行期间由用户触发业务页面。
"""
import argparse
import json
import os
import sys
import time

import frida

EXE = r"D:\programss\REA\像素蛋糕\pixcake_2\pixcake.exe"
CWD = r"D:\programss\REA\像素蛋糕\pixcake_2"
OUT = r"D:\programss\REA\REA\exports\p4-flows\native-ssl.jsonl"

JS = r"""
const WANT = [
  {mod: 'Qt5Network.dll', exp: '?writeData@QSslSocket@@MEAA_JPEBD_J@Z', dir: 'tx'},
  {mod: 'Qt5Network.dll', exp: '?readData@QSslSocket@@MEAA_JPEAD_J@Z', dir: 'rx'},
];
const hooked = {};

function firstBytes(ptr, n) {
  try { return ptr.readByteArray(n); } catch (e) { return null; }
}

function looksInteresting(buf) {
  try {
    const s = buf.readUtf8String(Math.min(512, 512)) || '';
    if (s.indexOf('HTTP/1.') >= 0 || s.indexOf('api.pixcakeai') >= 0 ||
        s.indexOf('pixuser-api') >= 0 || s.indexOf('link-api') >= 0 ||
        s.indexOf('pixerp-api') >= 0 || s.indexOf('message-api') >= 0 ||
        s.indexOf('ingest-api') >= 0 || s.indexOf('agent.pixcakeai') >= 0 ||
        s.indexOf('download.pixcakeai') >= 0 || s.indexOf('pixcheese') >= 0 ||
        s.indexOf('pixdesserts') >= 0 || s.indexOf('POST ') >= 0 ||
        s.indexOf('GET ') >= 0) return true;
  } catch (e) {}
  try {
    const h = buf.readByteArray(24);
    if (!h) return false;
    const a = new Uint8Array(h);
    const preface = 'PRI * HTTP/2.0\r\n\r\nSM\r\n\r\n';
    let same = a.length >= 24;
    for (let i = 0; i < preface.length && same; i++) {
      if (a[i] !== preface.charCodeAt(i)) same = false;
    }
    return same;
  } catch (e) { return false; }
}

function emit(dir, ptr, len, sslPtr) {
  if (!ptr || len <= 0) return;
  const n = Math.min(len, 65536);
  let bytes;
  try { bytes = ptr.readByteArray(n); } catch (e) { return; }
  if (!bytes) return;
  const arr = new Uint8Array(bytes);
  let printable = 0;
  for (let i = 0; i < Math.min(arr.length, 512); i++) {
    const c = arr[i];
    if (c === 9 || c === 10 || c === 13 || (c >= 32 && c < 127)) printable++;
  }
  const interesting = looksInteresting(new NativePointer(ptr));
  if (!interesting && printable < 8) return;
  let text = '';
  try { text = new NativePointer(ptr).readUtf8String(Math.min(n, 8192)) || ''; } catch (e) {}
  let hex = '';
  for (let i = 0; i < Math.min(arr.length, 256); i++) {
    hex += ('0' + arr[i].toString(16)).slice(-2);
  }
  send({dir: dir, len: len, text: text, hex: hex, ts: Date.now(),
        ssl: sslPtr ? sslPtr.toString() : ''});
}

function hookOne(mod, spec) {
  const key = spec.mod + '|' + spec.exp;
  if (hooked[key]) return;
  let addr = null;
  try { addr = mod.getExportByName(spec.exp); } catch (e) {}
  if (!addr) {
    try { addr = mod.findExportByName(spec.exp); } catch (e) {}
  }
  if (!addr) return;
  hooked[key] = true;
  const isWrite = spec.dir === 'tx';
  Interceptor.attach(addr, {
    onEnter(args) {
      this.buf = args[1];
      if (isWrite) {
        const len = parseInt(args[2].toString());
        emit('tx', this.buf, len, args[0]);
      }
    },
    onLeave(retval) {
      if (!isWrite) {
        const len = parseInt(retval.toString());
        if (len > 0) emit('rx', this.buf, len, this.buf);
      }
    }
  });
  send({event: 'hooked', mod: spec.mod, exp: spec.exp});
}

function hookSsl(mod) {
  function attach(name, dir) {
    const key = mod.name + '|ssl|' + name;
    if (hooked[key]) return;
    let addr = null;
    try { addr = mod.getExportByName(name); } catch (e) {}
    if (!addr) {
      try { addr = mod.findExportByName(name); } catch (e) {}
    }
    if (!addr) return;
    hooked[key] = true;
    const isRead = dir === 'rx';
    const isEx = name.indexOf('_ex') > 0;
    Interceptor.attach(addr, {
      onEnter(args) {
        this.ssl = args[0];
        this.buf = args[1];
        this.lenPtr = isEx ? args[3] : null;
        if (!isRead && !isEx) {
          let len = 0;
          try { len = parseInt(args[2].toString()); } catch (e) {}
          emit('tx', this.buf, len, this.ssl);
        }
      },
      onLeave(retval) {
        let len = 0;
        if (isEx && this.lenPtr) {
          try { len = parseInt(this.lenPtr.readU64().toString()); } catch (e) {}
        } else if (isRead) {
          try { len = parseInt(retval.toString()); } catch (e) {}
        }
        if (len > 0) emit(isRead ? 'rx' : 'tx', this.buf, len, this.ssl);
      }
    });
    send({event: 'hooked', mod: mod.name, exp: name});
  }
  attach('SSL_write', 'tx');
  attach('SSL_write_ex', 'tx');
  attach('SSL_read', 'rx');
  attach('SSL_read_ex', 'rx');
}

function tryHookModule(modName) {
  let m = null;
  try { m = Process.getModuleByName(modName); } catch (e) {}
  if (!m) {
    try { m = Process.findModuleByName(modName); } catch (e) {}
  }
  if (!m) return false;
  if (modName.indexOf('libssl') === 0) {
    hookSsl(m);
    return true;
  }
  for (const w of WANT) if (w.mod === modName) hookOne(m, w);
  return true;
}

const names = ['Qt5Network.dll', 'libssl-1_1-x64.dll', 'libssl-3-x64.dll'];
setInterval(function () {
  for (const n of names) tryHookModule(n);
}, 150);

if (Process.attachModuleObserver) {
  Process.attachModuleObserver({
    onAdded(module) {
      if (names.indexOf(module.name) >= 0) tryHookModule(module.name);
    }
  });
}
send({event: 'ready'});
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--secs", type=int, default=90)
    ap.add_argument("--out", default=OUT)
    args = ap.parse_args()

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    fh = open(args.out, "a", encoding="utf-8")

    device = frida.get_local_device()
    pid = device.spawn([EXE], cwd=CWD)
    print(f"spawned pid={pid}", flush=True)

    session = device.attach(pid)
    counts = {"tx": 0, "rx": 0}

    def on_message(msg, data):
        if msg.get("type") != "send":
            print("script error:", msg, flush=True)
            return
        p = msg["payload"]
        if p.get("event"):
            print("event:", p, flush=True)
            return
        counts[p["dir"]] = counts.get(p["dir"], 0) + 1
        fh.write(json.dumps(p, ensure_ascii=False) + "\n")
        fh.flush()
        txt = (p.get("text") or "").replace("\r", "").split("\n")[0][:160]
        print(f"[{p['dir']}] {p['len']}B {txt}", flush=True)

    script = session.create_script(JS)
    script.on("message", on_message)
    script.load()
    device.resume(pid)
    print("resumed; capturing...", flush=True)

    t0 = time.time()
    try:
        while time.time() - t0 < args.secs:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    print("done tx=%d rx=%d -> %s" % (counts.get("tx", 0), counts.get("rx", 0), args.out), flush=True)
    try:
        session.detach()
    except Exception:
        pass
    fh.close()


if __name__ == "__main__":
    sys.exit(main())
