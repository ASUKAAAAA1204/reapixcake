"""P0-1b：抓 QImage 的原始像素/字节流注入点（解码结果必经此处）。"""
import argparse
import json
import os
import time

import frida

JS = r"""
'use strict';
const hooked = {};
let n = 0;
const MAXDUMP = 64 * 1024 * 1024;
let qba = { size: null, data: null };

function emit(o) { try { send(o); } catch (e) {} }
function dump(meta, ptr, len) {
  if (!ptr || ptr.isNull() || !len || len > MAXDUMP) return;
  meta.len = len;
  meta.idx = ++n;
  try { send(meta, ptr.readByteArray(len)); } catch (e) { emit({ event: 'dump-fail', meta: meta, err: String(e) }); }
}
function qbaFns() {
  if (qba.size && qba.data) return qba;
  let core = null;
  try { core = Process.getModuleByName('Qt5Core.dll'); } catch (e) {}
  if (!core) return qba;
  for (const e of core.enumerateExports()) {
    if (!qba.size && e.name.indexOf('size@QByteArray') >= 0) { try { qba.size = new NativeFunction(e.address, 'int', ['pointer']); } catch (err) {} }
    if (!qba.data && e.name.indexOf('constData@QByteArray') >= 0) { try { qba.data = new NativeFunction(e.address, 'pointer', ['pointer']); } catch (err) {} }
  }
  return qba;
}
function dumpQba(ptr, tag, extra) {
  const f = qbaFns();
  if (!f.size || !f.data) return;
  let ln = 0, dp = null;
  try { ln = f.size(ptr); dp = f.data(ptr); } catch (e) { return; }
  if (ln >= 50000) dump(Object.assign({ event: 'raw', src: tag }, extra || {}), dp, ln);
}
const FMT_BPP = { 1: 1, 3: 1, 4: 4, 5: 4, 6: 4, 7: 2, 8: 4, 9: 3, 10: 4, 11: 4, 12: 4, 13: 4, 14: 4,
                  15: 4, 16: 8, 17: 8, 18: 6, 19: 8, 20: 8, 21: 8, 22: 8, 23: 2, 24: 1, 25: 2 };

function hookCtor(m, exp, dataIdx, wIdx, hIdx, bplIdx, fmtIdx, isQba) {
  if (hooked[exp]) return;
  hooked[exp] = true;
  Interceptor.attach(m.findExportByName(exp), {
    onEnter(args) {
      if (isQba) { dumpQba(args[dataIdx], 'qimage-ctor-ba', { exp: exp }); return; }
      let w = 0, h = 0, fmt = 0, bpl = 0;
      try {
        w = args[wIdx].toInt32(); h = args[hIdx].toInt32(); fmt = args[fmtIdx].toInt32();
        if (bplIdx >= 0) bpl = args[bplIdx].toInt32();
      } catch (e) { return; }
      if (w <= 0 || h <= 0 || w > 20000 || h > 20000) return;
      const bpp = FMT_BPP[fmt] || 0;
      if (!bpp) return;
      const stride = bpl > 0 ? bpl : w * bpp;
      const total = stride * h;
      if (total < 50000) return;
      dump({ event: 'raw', src: 'qimage-ctor-raw', exp: exp, w: w, h: h, fmt: fmt, bpl: stride }, args[dataIdx], total);
    }
  });
  emit({ event: 'hooked', exp: exp });
}

function hook() {
  let g = null;
  try { g = Process.findModuleByName('Qt5Gui.dll'); } catch (e) {}
  if (!g) return;
  const ctors = [
    ['??0QImage@@QEAA@PEBEHHW4Format@0@P6AXPEAX@Z2@Z', 1, 2, 3, -1, 4, false],
    ['??0QImage@@QEAA@PEAEHHW4Format@0@P6AXPEAX@Z2@Z', 1, 2, 3, -1, 4, false],
    ['??0QImage@@QEAA@PEBEHHHW4Format@0@P6AXPEAX@Z2@Z', 1, 2, 3, 4, 5, false],
    ['??0QImage@@QEAA@PEAEHHHW4Format@0@P6AXPEAX@Z2@Z', 1, 2, 3, 4, 5, false],
    ['??0QImage@@QEAA@AEBVQByteArray@@PEBD@Z', 1, 0, 0, 0, 0, true],
    ['??0QImage@@QEAA@AEBVQByteArray@@W4Format@1@@Z', 1, 0, 0, 0, 0, true]
  ];
  for (const c of ctors) {
    if (g.findExportByName(c[0])) { try { hookCtor(g, c[0], c[1], c[2], c[3], c[4], c[5], c[6]); } catch (e) {} }
  }
  for (const exp of ['?load@QImage@@QEAA_NPEAVQIODevice@@PEBD@Z',
                     '?load@QImage@@QEAA_NAEBVQString@@PEBD@Z',
                     '?loadFromData@QImage@@QEAA_NPEBEHPEBD@Z',
                     '?loadFromData@QImage@@QEAA_NAEBVQByteArray@@PEBD@Z']) {
    if (hooked[exp]) continue;
    const a = g.findExportByName(exp);
    if (!a) continue;
    hooked[exp] = true;
    if (exp.indexOf('PEBEH') >= 0) {
      Interceptor.attach(a, {
        onEnter(args) { const ln = args[2].toInt32(); if (ln >= 50000) dump({ event: 'raw', src: 'qimage-loadfromdata', exp: exp }, args[1], ln); }
      });
    } else if (exp.indexOf('AEBVQByteArray') >= 0) {
      Interceptor.attach(a, { onEnter(args) { dumpQba(args[1], 'qimage-loadfromdata-ba', { exp: exp }); } });
    }
    emit({ event: 'hooked', exp: exp });
  }
  // 记录本进程有哪些 Qt 模块，确认 worker 是否也走 Qt
  if (!hooked['qtmods']) {
    hooked['qtmods'] = true;
    const mods = [];
    for (const m of Process.enumerateModules()) if (/Qt5/i.test(m.name)) mods.push(m.name);
    emit({ event: 'qtmods', mods: mods });
  }
}
hook();
setInterval(() => { try { hook(); } catch (e) {} }, 1000);
send({ event: 'ready' });
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pid", type=int, required=True)
    ap.add_argument("--secs", type=int, default=120)
    ap.add_argument("--out-dir", required=True)
    args = ap.parse_args()

    os.makedirs(os.path.join(args.out_dir, "raw"), exist_ok=True)
    fh = open(os.path.join(args.out_dir, "qimage-index.jsonl"), "a", encoding="utf-8")
    cnt = {"raw": 0}

    def on_message(msg, data):
        if msg.get("type") != "send":
            print("script error:", msg, flush=True)
            return
        p = msg["payload"]
        if p.get("event") == "raw" and data:
            name = f"{p.get('idx')}_{p.get('src')}.bin"
            with open(os.path.join(args.out_dir, "raw", name), "wb") as f:
                f.write(data)
            p["file"] = name
            cnt["raw"] += 1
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
    print("counters:", cnt, flush=True)
    fh.close()


if __name__ == "__main__":
    main()
