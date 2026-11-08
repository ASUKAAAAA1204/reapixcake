import json
import sys
import time

import frida

PID_ARG = sys.argv[1]
DURATION = float(sys.argv[2]) if len(sys.argv) > 2 else 25
EXE = r"D:\programss\REA\像素蛋糕\pixcake_2\pixcake.exe"
CWD = r"D:\programss\REA\像素蛋糕\pixcake_2"
OUT_OPEN = r"D:\programss\REA\REA\exports\frida-fileopen.jsonl"
OUT_JSON = r"D:\programss\REA\REA\exports\frida-json.jsonl"

JS = r"""
// 一次性导出名探测（确认 QJsonDocument::fromJson 的真实导出符号）
try {
  const m = Process.getModuleByName("Qt5Core.dll");
  const names = m.enumerateExports().map(e => e.name).filter(n => /Json/i.test(n));
  send({k: "exps", list: names.slice(0, 80)});
} catch (e) {}

const logged = new Set();
const fileNames = new Map();   // file object ptr -> name
let openCount = 0, jsonCount = 0, readCount = 0;

function readQArray(addr) {
  // addr -> address of QString / QByteArray object (holds Data*)
  try {
    const d = ptr(addr).readPointer();
    if (d.isNull()) return "";
    const size = d.add(4).readS32();
    const off = d.add(16).readS64();
    const data = d.add(off);
    let s = "";
    const n = Math.min(size, 300);
    for (let i = 0; i < n; i++) s += String.fromCharCode(data.add(i).readU8());
    return s;
  } catch (e) { return null; }
}

function readQStringBytes(addr) {
  // QString stores QChar* (2 bytes each)
  try {
    const d = ptr(addr).readPointer();
    if (d.isNull()) return "";
    const size = d.add(4).readS32();
    const off = d.add(16).readS64();
    const data = d.add(off);
    let s = "";
    const n = Math.min(size, 300);
    for (let i = 0; i < n; i++) s += String.fromCharCode(data.add(i * 2).readU16());
    return s;
  } catch (e) { return null; }
}

function exp(name) {
  return Process.getModuleByName("Qt5Core.dll").getExportByName(name);
}

function hookOpen(name) {
  const p = exp(name);
  Interceptor.attach(p, {
    onEnter(args) {
      try {
        const fname = readQStringBytes(args[1]);
        fileNames.set(args[0].toString(), fname);
        openCount++;
        if (fname && /pixcook|\.rcc|effect\.json|config/i.test(fname)) {
          send({k: "open", p: fname});
        }
      } catch (e) {}
    }
  });
}

hookOpen("?open@QFile@@QEAA_NHV?$QFlags@W4OpenModeFlag@QIODevice@@@@V?$QFlags@W4FileHandleFlag@QFileDevice@@@@@Z");
hookOpen("?open@QFile@@UEAA_NV?$QFlags@W4OpenModeFlag@QIODevice@@@@@Z");

// QJsonDocument::fromJson(const QByteArray&, ParseError*) — static
try {
  const pj = exp("?fromJson@QJsonDocument@@SA?AV1@AEBVQByteArray@@@Z");
  Interceptor.attach(pj, {
    onEnter(args) {
      try {
        const s = readQArray(args[0]);
        if (s && s.length > 8 && s[0] === "{" && /AlgoVersion|Effects|EffectName|Algo/i.test(s)) {
          jsonCount++;
          send({k: "json", s: s.slice(0, 1800)});
        }
      } catch (e) {}
    }
  });
} catch (e) { send({k: "err", e: "fromJson hook: " + e}); }

// QIODevice::read(char*, qint64) — non-virtual overload
try {
  const pr = exp("?read@QIODevice@@QEAA_JPEAD_J@Z");
  Interceptor.attach(pr, {
    onEnter(args) {
      this.self = args[0].toString();
    },
    onLeave(ret) {
      const raw = ret.toString();
      const n = raw.startsWith("0x") ? parseInt(raw, 16) : parseInt(raw, 10);
      const f = fileNames.get(this.self);
      if (f && n > 0) {
        readCount++;
        if (/pixcook|\.rcc|effect\.json/i.test(f)) send({k: "read", p: f, n: n});
      }
    }
  });
} catch (e) { send({k: "err", e: "read hook: " + e}); }

rpc.exports = {
  stats() { return {open: openCount, json: jsonCount, read: readCount}; }
};
"""


def on_message(msg, data):
    if msg["type"] == "send":
        payload = msg["payload"]
        if payload.get("k") == "json":
            with open(OUT_JSON, "a", encoding="utf-8") as f:
                f.write(json.dumps(payload, ensure_ascii=False) + "\n")
        elif payload.get("k") == "exps":
            print("JSON exports:", payload.get("list"))
        elif payload.get("k") in ("open", "read", "err"):
            with open(OUT_OPEN, "a", encoding="utf-8") as f:
                f.write(json.dumps(payload, ensure_ascii=False) + "\n")
    else:
        print("MSG:", msg, file=sys.stderr)


if PID_ARG == "spawn":
    device = frida.get_local_device()
    pid = device.spawn([EXE], cwd=CWD)
    session = device.attach(pid)
    script = session.create_script(JS)
    script.on("message", on_message)
    script.load()
    device.resume(pid)
    print("spawned", pid, "hooking for", DURATION, "s")
else:
    session = frida.attach(int(PID_ARG))
    script = session.create_script(JS)
    script.on("message", on_message)
    script.load()
    print("attached", PID_ARG, "hooking for", DURATION, "s")

time.sleep(DURATION)
try:
    print("stats:", script.exports_sync.stats())
except Exception as e:
    print("stats failed:", e)
session.detach()
