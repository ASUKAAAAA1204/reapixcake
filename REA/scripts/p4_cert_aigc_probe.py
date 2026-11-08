"""a5+a6 运行期探针：证书校验行为 + AIGC 任务创建请求体。

Frida spawn `pixcake.exe`，只挂外部 DLL（Qt5Network / libssl），不触碰
pixcake.exe 内部地址（避免 VMProtect 完整性检测）。

钩点：
  - libssl!SSL_CTX_set_verify     记录 verify mode（0=VERIFY_NONE, 1=VERIFY_PEER）
  - libssl!X509_verify_cert       链校验是否真实执行、返回值
  - libssl!SSL_get_verify_result  握手校验结果（0=X509_V_OK）
  - Qt5Network!QSslSocket::setPeerVerifyMode / ignoreSslErrors
  - Qt5Network!QNetworkAccessManager::post/put   TLS 之前抓明文请求体

用法（客户端需先关闭）：
  & tools\\pyenv\\Scripts\\python.exe p4_cert_aigc_probe.py --secs 300
"""
import argparse
import json
import os
import sys
import time

import frida

EXE = r"D:\programss\REA\像素蛋糕\pixcake_2\pixcake.exe"
CWD = r"D:\programss\REA\像素蛋糕\pixcake_2"
OUT = r"D:\programss\REA\REA\exports\p4-flows\cert-aigc-probe.jsonl"

JS = r"""
'use strict';

const MARKERS = ['aigc', 'formulaModel', 'ossPath', 'formula_model',
                 'imageUUID', 'image_uuid', 'contentType', 'content_type',
                 'cakeHash', 'cake_hash', 'free_generate'];
const hooked = {};
let qba = { size: null, data: null };
let qstr = { size: null, utf16: null };
const hostBySocket = {};

function hostOf(qstringPtr) {
  if (!qstringPtr) return '';
  if (!qstr.size || !qstr.utf16) {
    let core = null;
    try { core = Process.getModuleByName('Qt5Core.dll'); } catch (e) {}
    if (!core) return '';
    for (const e of core.enumerateExports()) {
      if (!qstr.size && e.name.indexOf('size@QString') >= 0) {
        try { qstr.size = new NativeFunction(e.address, 'int', ['pointer']); } catch (err) {}
      }
      if (!qstr.utf16 && e.name.indexOf('utf16@QString') >= 0) {
        try { qstr.utf16 = new NativeFunction(e.address, 'pointer', ['pointer']); } catch (err) {}
      }
    }
  }
  if (!qstr.size || !qstr.utf16) return '';
  try {
    const n = qstr.size(qstringPtr);
    const p = qstr.utf16(qstringPtr);
    if (!p || n <= 0 || n > 512) return '';
    let s = '';
    for (let i = 0; i < n; i++) {
      const c = p.add(i * 2).readU16();
      if (c === 0) break;
      s += String.fromCharCode(c);
    }
    return s;
  } catch (e) { return ''; }
}

function emit(o) { try { send(o); } catch (e) {} }

function qbyteArrayFns() {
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

function bodyOf(ptr, tag) {
  if (!ptr) return;
  const f = qbyteArrayFns();
  if (!f.size || !f.data) { emit({event: 'qba-unavailable', tag: tag}); return; }
  let n = 0, dp = null;
  try { n = f.size(ptr); dp = f.data(ptr); } catch (e) { return; }
  if (!dp || n <= 0) return;
  const cap = Math.min(n, 16384);
  let txt = '';
  try { txt = dp.readUtf8String(cap) || ''; } catch (e) {}
  const marker = MARKERS.some(m => txt.indexOf(m) >= 0);
  emit({
    event: 'http-body', tag: tag, size: n, marker: marker,
    text: txt.slice(0, 8192)
  });
}

function hookQt() {
  let m = null;
  try { m = Process.getModuleByName('Qt5Network.dll'); } catch (e) {}
  if (!m) return false;
  for (const e of m.enumerateExports()) {
    const n = e.name;
    if (hooked[m.name + '|' + n]) continue;
    try {
      if ((n.indexOf('post@QNetworkAccessManager') >= 0) ||
          (n.indexOf('put@QNetworkAccessManager') >= 0)) {
        const isPut = n.indexOf('put@') >= 0;
        hooked[m.name + '|' + n] = true;
        Interceptor.attach(e.address, {
          onEnter(args) {
            bodyOf(args[2], (isPut ? 'put:' : 'post:') + n);
          }
        });
        emit({event: 'hooked', mod: m.name, exp: n});
      } else if (n.indexOf('connectToHostEncrypted@QSslSocket') >= 0) {
        hooked[m.name + '|' + n] = true;
        Interceptor.attach(e.address, {
          onEnter(args) {
            const h = hostOf(args[1]);
            if (h) {
              hostBySocket[args[0].toString()] = h;
              emit({event: 'connect-host', host: h, exp: n});
            }
          }
        });
        emit({event: 'hooked', mod: m.name, exp: n});
      } else if (n.indexOf('setPeerVerifyMode@QSslSocket') >= 0) {
        hooked[m.name + '|' + n] = true;
        Interceptor.attach(e.address, {
          onEnter(args) {
            let mode = -1;
            try { mode = args[1].toInt32(); } catch (err) {}
            emit({event: 'peer-verify-mode', mode: mode, exp: n});
          }
        });
        emit({event: 'hooked', mod: m.name, exp: n});
      } else if (n.indexOf('ignoreSslErrors@QSslSocket') >= 0) {
        hooked[m.name + '|' + n] = true;
        Interceptor.attach(e.address, {
          onEnter(args) {
            let host = '';
            try { host = hostBySocket[args[0].toString()] || ''; } catch (e) {}
            emit({event: 'ignore-ssl-errors-called', host: host, exp: n});
          }
        });
        emit({event: 'hooked', mod: m.name, exp: n});
      } else if (n.indexOf('startClientEncryption@QSslSocket') >= 0) {
        hooked[m.name + '|' + n] = true;
        Interceptor.attach(e.address, {
          onEnter(args) { emit({event: 'start-client-encryption', exp: n}); }
        });
        emit({event: 'hooked', mod: m.name, exp: n});
      }
    } catch (err) { emit({event: 'hook-error', exp: n, err: String(err)}); }
  }
  return true;
}

function hookSsl() {
  for (const modName of ['libssl-1_1-x64.dll', 'libssl-3-x64.dll', 'libssl-1_1.dll']) {
    let m = null;
    try { m = Process.findModuleByName(modName); } catch (e) {}
    if (!m) continue;

    if (!hooked[modName + '|set_verify']) {
      const a = m.findExportByName('SSL_CTX_set_verify');
      if (a) {
        hooked[modName + '|set_verify'] = true;
        Interceptor.attach(a, {
          onEnter(args) {
            let mode = -1, cb = 'null';
            try { mode = args[1].toInt32(); cb = args[2].toString(); } catch (e) {}
            emit({event: 'ssl-ctx-set-verify', mode: mode, callback: cb});
          }
        });
        emit({event: 'hooked', mod: modName, exp: 'SSL_CTX_set_verify'});
      }
    }
    if (!hooked[modName + '|sni']) {
      const a = m.findExportByName('SSL_set_tlsext_host_name');
      if (a) {
        hooked[modName + '|sni'] = true;
        Interceptor.attach(a, {
          onEnter(args) {
            let h = '';
            try { h = args[1].readCString() || ''; } catch (e) {}
            emit({event: 'sni', host: h});
          }
        });
        emit({event: 'hooked', mod: modName, exp: 'SSL_set_tlsext_host_name'});
      }
    }
    if (!hooked[modName + '|verify_result']) {
      const a = m.findExportByName('SSL_get_verify_result');
      if (a) {
        hooked[modName + '|verify_result'] = true;
        Interceptor.attach(a, {
          onLeave(retval) {
            emit({event: 'ssl-get-verify-result', result: retval.toInt32()});
          }
        });
        emit({event: 'hooked', mod: modName, exp: 'SSL_get_verify_result'});
      }
    }
    if (!hooked[modName + '|ssl_write']) {
      const a = m.findExportByName('SSL_write');
      if (a) {
        hooked[modName + '|ssl_write'] = true;
        Interceptor.attach(a, {
          onEnter(args) {
            let len = 0;
            try { len = args[2].toInt32(); } catch (e) {}
            if (len <= 0) return;
            try {
              const txt = args[1].readUtf8String(Math.min(len, 16384)) || '';
              if (txt.indexOf('/aigc/') >= 0 || MARKERS.some(mk => txt.indexOf(mk) >= 0)) {
                emit({event: 'ssl-write', len: len, text: txt.slice(0, 16384)});
              }
            } catch (err) {}
          }
        });
        emit({event: 'hooked', mod: modName, exp: 'SSL_write'});
      }
    }
  }

  // X509_verify_cert 在 libcrypto 中（OpenSSL 1.1 起与 libssl 分离）
  for (const modName of ['libcrypto-1_1-x64.dll', 'libcrypto-3-x64.dll']) {
    let m = null;
    try { m = Process.findModuleByName(modName); } catch (e) {}
    if (!m) continue;
    if (hooked[modName + '|x509_verify']) continue;
    const a = m.findExportByName('X509_verify_cert');
    if (!a) continue;
    hooked[modName + '|x509_verify'] = true;
    Interceptor.attach(a, {
      onLeave(retval) {
        emit({event: 'x509-verify-cert', ret: retval.toInt32()});
      }
    });
    emit({event: 'hooked', mod: modName, exp: 'X509_verify_cert'});
  }
}

function scan() {
  try { hookQt(); } catch (e) {}
  try { hookSsl(); } catch (e) {}
}

setInterval(scan, 500);
scan();
send({event: 'ready'});
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--secs", type=int, default=300)
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--pid", type=int, default=0, help="attach 到已运行的 pid（0=spawn）")
    args = ap.parse_args()

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    fh = open(args.out, "a", encoding="utf-8")

    device = frida.get_local_device()
    if args.pid:
        pid = args.pid
        print(f"attaching pid={pid}", flush=True)
    else:
        pid = device.spawn([EXE], cwd=CWD)
        print(f"spawned pid={pid}", flush=True)

    session = device.attach(pid)
    counts = {}

    def on_message(msg, data):
        if msg.get("type") != "send":
            print("script error:", msg, flush=True)
            return
        p = msg["payload"]
        ev = p.get("event", "?")
        counts[ev] = counts.get(ev, 0) + 1
        fh.write(json.dumps(p, ensure_ascii=False) + "\n")
        fh.flush()
        if ev in ("hooked", "ready"):
            print(f"[{ev}] {p.get('mod','')}!{p.get('exp','')}", flush=True)
        elif ev == "http-body":
            head = (p.get("text") or "").replace("\r", "").replace("\n", " ")[:220]
            print(f"[http-body] {p.get('tag')} {p.get('size')}B marker={p.get('marker')} {head}", flush=True)
        else:
            print(f"[{ev}] {json.dumps({k:v for k,v in p.items() if k!='event'}, ensure_ascii=False)[:220]}", flush=True)

    script = session.create_script(JS)
    script.on("message", on_message)
    script.load()
    if not args.pid:
        device.resume(pid)
        print("resumed; probe running...", flush=True)
    else:
        print("attached; probe running...", flush=True)

    t0 = time.time()
    try:
        while time.time() - t0 < args.secs:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    print("done counts=%s -> %s" % (json.dumps(counts, ensure_ascii=False), args.out), flush=True)
    try:
        session.detach()
    except Exception:
        pass
    fh.close()


if __name__ == "__main__":
    sys.exit(main())
