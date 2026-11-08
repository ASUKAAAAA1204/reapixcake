// PixCake 运行时采集钩子：QFile::open / QIODevice 读取 / QJsonDocument::fromJson
const fileNames = new Map();
const counts = { open: 0, read: 0, json: 0, err: 0 };
const seen = new Set();
let nameLogged = 0;

function exp(name) {
  return Process.getModuleByName("Qt5Core.dll").getExportByName(name);
}

function readQString(addr) {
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

function readQByteArray(addr) {
  try {
    const d = ptr(addr).readPointer();
    if (d.isNull()) return "";
    const size = d.add(4).readS32();
    const off = d.add(16).readS64();
    const data = d.add(off);
    let s = "";
    const n = Math.min(size, 4000);
    for (let i = 0; i < n; i++) s += String.fromCharCode(data.add(i).readU8());
    return s;
  } catch (e) { return null; }
}

const OPEN_SYMS = [
  "?open@QFile@@UEAA_NV?$QFlags@W4OpenModeFlag@QIODevice@@@@@Z",
  "?open@QSaveFile@@UEAA_NV?$QFlags@W4OpenModeFlag@QIODevice@@@@@Z"
];

// QFile::open(QString,...) 在 Qt5 中是内联：先 setFileName 再 open(mode)，因此必须挂 setFileName
const NAME_SYMS = [
  "?setFileName@QFile@@QEAAXAEBVQString@@@Z",
  "?setFileName@QSaveFile@@QEAAXAEBVQString@@@Z"
];

for (const s of NAME_SYMS) {
  try {
    Interceptor.attach(exp(s), {
      onEnter(args) {
        try {
          const fname = readQString(args[1]);
          if (fname) {
            fileNames.set(args[0].toString(), fname);
            if (nameLogged < 40) { nameLogged++; send({ k: "name", p: fname }); }
          }
        } catch (e) {}
      }
    });
  } catch (e) {
    send({ k: "err", e: "setFileName hook " + s + ": " + e });
  }
}

for (const s of OPEN_SYMS) {
  try {
    Interceptor.attach(exp(s), {
      onEnter(args) {
        try {
          const fname = fileNames.get(args[0].toString());
          counts.open++;
          if (fname && /pixcook|\.rcc|effect\.json|\.json$/i.test(fname)) {
            const key = "o:" + fname;
            if (!seen.has(key)) { seen.add(key); send({ k: "open", p: fname }); }
          }
        } catch (e) {}
      }
    });
  } catch (e) {
    send({ k: "err", e: "open hook " + s + ": " + e });
  }
}

// QFileDevice::readData / QIODevice::read(char*, qint64) 都挂，统计实际读取
const READ_SYMS = [
  "?readData@QFileDevice@@MEAA_JPEAD_J@Z",
  "?read@QIODevice@@QEAA_JPEAD_J@Z"
];
for (const s of READ_SYMS) {
  try {
    Interceptor.attach(exp(s), {
      onEnter(args) { this.self = args[0].toString(); },
      onLeave(ret) {
        try {
          const raw = ret.toString();
          const n = raw.startsWith("0x") ? parseInt(raw, 16) : parseInt(raw, 10);
          const f = fileNames.get(this.self);
          if (f && n > 0) {
            counts.read++;
            if (/pixcook|\.rcc|effect\.json/i.test(f)) send({ k: "read", p: f, n: n });
          }
        } catch (e) {}
      }
    });
  } catch (e) {
    send({ k: "err", e: "read hook " + s + ": " + e });
  }
}

// QJsonDocument::fromJson（两种可能的重载名都尝试）
const JSON_SYMS = [
  "?fromJson@QJsonDocument@@SA?AV1@AEBVQByteArray@@PEAVQJsonParseError@@@Z",
  "?fromJson@QJsonDocument@@SA?AV1@AEBVQByteArray@@@Z"
];
for (const s of JSON_SYMS) {
  try {
    Interceptor.attach(exp(s), {
      onEnter(args) {
        try {
          const txt = readQByteArray(args[0]);
          if (txt && txt.length > 6 && /^\s*\{/.test(txt) && /AlgoVersion|Effects|Effect|Radius|Strength/i.test(txt)) {
            counts.json++;
            send({ k: "json", s: txt.slice(0, 3000) });
          }
        } catch (e) {}
      }
    });
  } catch (e) { /* 该重载不存在，忽略 */ }
}

rpc.exports = { stats() { return counts; } };
