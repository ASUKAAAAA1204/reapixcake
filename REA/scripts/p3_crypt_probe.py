"""零额度：抓 FXIP / .fbs 的解密原语（Windows CNG bcrypt + OpenSSL libcrypto）。"""
import argparse
import json
import os
import time

import frida

JS = r"""
'use strict';
const hooked = {};
let n = 0;
const MAXLEN = 64 * 1024 * 1024;

function emit(o) { try { send(o); } catch (e) {} }
function dump(meta, ptr, len) {
  if (!len || len > MAXLEN) return;
  meta.len = len;
  meta.idx = ++n;
  try { send(meta, ptr.readByteArray(len)); } catch (e) { emit({ event: 'dump-fail', meta: meta, err: String(e) }); }
}
function clampInt(v, max) { try { const x = v.toInt32(); return x > 0 && x <= max ? x : 0; } catch (e) { return 0; } }

function hookBcrypt() {
  let m = null;
  try { m = Process.findModuleByName('bcrypt.dll'); } catch (e) {}
  if (!m) return;
  const bd = m.findExportByName('BCryptDecrypt');
  if (bd && !hooked['bcrypt-dec']) {
    hooked['bcrypt-dec'] = true;
    Interceptor.attach(bd, {
      onEnter(args) {
        this.inLen = clampInt(args[2], MAXLEN);
        this.inPtr = args[1];
        this.outPtr = args[6];
        this.outLen = clampInt(args[7], MAXLEN);
        this.res = args[8];
        if (this.inLen > 256) dump({ event: 'raw', src: 'bcrypt-dec-in', key: args[0].toString(), outLen: this.outLen }, this.inPtr, this.inLen);
      },
      onLeave(ret) {
        let got = 0;
        try { got = this.res.readU32(); } catch (e) {}
        if (got > 0 && got <= this.outLen && this.outLen > 256)
          dump({ event: 'raw', src: 'bcrypt-dec-out', status: ret.toInt32(), got: got }, this.outPtr, got);
      }
    });
    emit({ event: 'hooked', mod: 'bcrypt.dll', exp: 'BCryptDecrypt' });
  }
  for (const [exp, src, kIdx, kLenIdx] of [
    ['BCryptGenerateSymmetricKey', 'bcrypt-genkey', 4, 5],
    ['BCryptImportKey', 'bcrypt-importkey', 6, 7],
    ['BCryptEncrypt', 'bcrypt-enc-in', 1, 2]
  ]) {
    const a = m.findExportByName(exp);
    if (!a || hooked['bcrypt-' + exp]) continue;
    hooked['bcrypt-' + exp] = true;
    Interceptor.attach(a, {
      onEnter(args) {
        const ln = clampInt(args[kLenIdx], 4096);
        if (ln > 0) dump({ event: 'raw', src: src }, args[kIdx], ln);
      }
    });
    emit({ event: 'hooked', mod: 'bcrypt.dll', exp: exp });
  }
}

function hookCrypto() {
  let m = null;
  for (const name of ['libcrypto-1_1-x64.dll', 'libcrypto-3-x64.dll', 'libcrypto-1_1.dll']) {
    try { m = Process.findModuleByName(name); } catch (e) { m = null; }
    if (m) break;
  }
  if (!m) return;
  const keyLenFn = (() => {
    for (const e of m.enumerateExports()) {
      if (e.name === 'EVP_CIPHER_key_length') {
        try { return new NativeFunction(e.address, 'int', ['pointer']); } catch (err) { return null; }
      }
    }
    return null;
  })();
  const ivLenFn = (() => {
    for (const e of m.enumerateExports()) {
      if (e.name === 'EVP_CIPHER_iv_length') {
        try { return new NativeFunction(e.address, 'int', ['pointer']); } catch (err) { return null; }
      }
    }
    return null;
  })();
  const cipherName = (() => {
    for (const e of m.enumerateExports()) {
      if (e.name === 'EVP_CIPHER_get_nid') {
        try { return new NativeFunction(e.address, 'int', ['pointer']); } catch (err) { return null; }
      }
    }
    return null;
  })();

  for (const exp of ['EVP_DecryptInit_ex', 'EVP_CipherInit_ex']) {
    const a = m.findExportByName(exp);
    if (!a || hooked['crypto-' + exp]) continue;
    hooked['crypto-' + exp] = true;
    Interceptor.attach(a, {
      onEnter(args) {
        if (exp === 'EVP_CipherInit_ex' && clampInt(args[5], 2) === 1) return; // enc=1 只关心解密
        const type = args[1];
        let kl = 32, il = 16, nid = 0;
        try { if (keyLenFn && type && !type.isNull()) kl = keyLenFn(type); } catch (e) {}
        try { if (ivLenFn && type && !type.isNull()) il = ivLenFn(type); } catch (e) {}
        try { if (cipherName && type && !type.isNull()) nid = cipherName(type); } catch (e) {}
        const extra = { exp: exp, nid: nid, keyLen: kl, ivLen: il };
        if (kl > 0 && kl <= 64) dump({ event: 'raw', src: 'evp-key', extra: extra }, args[3], kl);
        if (il > 0 && il <= 32) dump({ event: 'raw', src: 'evp-iv', extra: extra }, args[4], il);
      }
    });
    emit({ event: 'hooked', mod: m.name, exp: exp });
  }

  const du = m.findExportByName('EVP_DecryptUpdate');
  if (du && !hooked['evp-up']) {
    hooked['evp-up'] = true;
    Interceptor.attach(du, {
      onEnter(args) {
        this.outPtr = args[1];
        this.outl = args[2];
        this.inPtr = args[3];
        this.inLen = clampInt(args[4], MAXLEN);
        if (this.inLen > 256) dump({ event: 'raw', src: 'evp-in' }, this.inPtr, this.inLen);
      },
      onLeave(ret) {
        let got = 0;
        try { got = this.outl.readS32(); } catch (e) {}
        if (got > 256 && got <= MAXLEN) dump({ event: 'raw', src: 'evp-out', status: ret.toInt32() }, this.outPtr, got);
      }
    });
    emit({ event: 'hooked', mod: m.name, exp: 'EVP_DecryptUpdate' });
  }

  for (const [exp, src] of [['AES_set_decrypt_key', 'aes-key'], ['AES_cbc_encrypt', 'aes-cbc-in']]) {
    const a = m.findExportByName(exp);
    if (!a || hooked['crypto-' + exp]) continue;
    hooked['crypto-' + exp] = true;
    if (exp === 'AES_set_decrypt_key') {
      Interceptor.attach(a, {
        onEnter(args) {
          const bits = clampInt(args[1], 512);
          dump({ event: 'raw', src: src, bits: bits }, args[0], bits ? bits / 8 : 0);
        }
      });
    } else {
      Interceptor.attach(a, {
        onEnter(args) {
          const len = clampInt(args[2], MAXLEN);
          const enc = clampInt(args[5], 2);
          if (len > 256 && enc === 0) dump({ event: 'raw', src: src, enc: enc }, args[3], len);
        }
      });
    }
    emit({ event: 'hooked', mod: m.name, exp: exp });
  }
}

hookBcrypt();
hookCrypto();
setInterval(() => { try { hookBcrypt(); } catch (e) {} try { hookCrypto(); } catch (e) {} }, 1000);
send({ event: 'ready' });
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pid", type=int, required=True)
    ap.add_argument("--secs", type=int, default=120)
    ap.add_argument("--out-dir", required=True)
    args = ap.parse_args()

    raw_dir = os.path.join(args.out_dir, "raw")
    os.makedirs(raw_dir, exist_ok=True)
    meta_path = os.path.join(args.out_dir, "raw-index.jsonl")
    fh = open(meta_path, "a", encoding="utf-8")
    counters = {"raw": 0}

    def on_message(msg, data):
        if msg.get("type") != "send":
            print("script error:", msg, flush=True)
            return
        p = msg["payload"]
        if p.get("event") == "raw" and data:
            name = f"{p.get('idx')}_{p.get('src')}.bin"
            with open(os.path.join(raw_dir, name), "wb") as f:
                f.write(data)
            p["file"] = name
            counters["raw"] += 1
        fh.write(json.dumps(p, ensure_ascii=False) + "\n")
        fh.flush()
        print(f"[{p.get('event')}] {json.dumps({k: v for k, v in p.items() if k != 'event'}, ensure_ascii=False)}",
              flush=True)

    sc = frida.get_local_device().attach(args.pid).create_script(JS)
    sc.on("message", on_message)
    sc.load()
    t0 = time.time()
    while time.time() - t0 < args.secs:
        time.sleep(1)
    print("counters:", counters, flush=True)
    fh.close()


if __name__ == "__main__":
    main()
