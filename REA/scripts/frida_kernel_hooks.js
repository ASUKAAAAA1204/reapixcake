// v2 采集：内核层路径/读取 + Qt 语义层明文，带 canary 自检
const counts = { open: 0, read: 0, readall: 0, map: 0, json: 0, err: 0, canary: 0 };
const handles = new Map();      // handle -> path
const offsets = new Map();      // handle -> cumulative bytes
const mappings = new Map();     // mapping handle -> path
const seenOpen = new Set();
let readallDumped = 0;

const K32 = Process.getModuleByName("kernel32.dll");
function kexp(n) { return K32.getExportByName(n); }

const pCreateFileW = kexp("CreateFileW");
const pReadFile = kexp("ReadFile");
const pCloseHandle = kexp("CloseHandle");
const pCreateFileMappingW = kexp("CreateFileMappingW");
const pMapViewOfFile = kexp("MapViewOfFile");

const F_READ = 0x80000000, OPEN_EXISTING = 3;
const INVALID = ptr("-1");
const FILTER = /pixcook|effect\.json|\.rcc$/i;

function resolve(qtObjAddr) { return null; }  // 占位：Qt 字符串改由导出函数处理

// ---------- 内核层 ----------
try {
  Interceptor.attach(pCreateFileW, {
    onEnter(args) {
      try { this.path = args[0].readUtf16String(); } catch (e) { this.path = null; }
    },
    onLeave(ret) {
      try {
        if (ret.equals(INVALID) || ret.isNull()) return;
        const key = ret.toString();
        const path = this.path || "";
        handles.set(key, path);
        offsets.set(key, 0);
        counts.open++;
        if (path && FILTER.test(path)) {
          if (!seenOpen.has(path)) { seenOpen.add(path); send({ k: "open", p: path }); }
        }
      } catch (e) { counts.err++; send({ k: "err", e: "CreateFileW onLeave: " + e }); }
    }
  });
} catch (e) { counts.err++; send({ k: "err", e: "CreateFileW hook: " + e }); }

try {
  Interceptor.attach(pReadFile, {
    onEnter(args) { this.h = args[0].toString(); this.pn = args[3]; this.buf = args[1]; },
    onLeave(ret) {
      try {
        if (ret.toInt32 && ret.toInt32() === 0) return;
        const n = this.pn.isNull() ? 0 : this.pn.readU32();
        if (!n) return;
        counts.read++;
        const path = handles.get(this.h) || "";
        const off = offsets.get(this.h) || 0;
        offsets.set(this.h, off + n);
        if (path && FILTER.test(path)) {
          send({ k: "read", p: path, off: off, n: n });
          if (n <= 262144) {
            const take = Math.min(n, 160);
            let hex = "";
            for (let i = 0; i < take; i++) hex += ("0" + this.buf.add(i).readU8().toString(16)).slice(-2);
            send({ k: "bytes", p: path, off: off, n: n, hex: hex });
          }
        }
      } catch (e) { counts.err++; send({ k: "err", e: "ReadFile onLeave: " + e }); }
    }
  });
} catch (e) { counts.err++; send({ k: "err", e: "ReadFile hook: " + e }); }

try {
  Interceptor.attach(pCloseHandle, {
    onEnter(args) {
      const key = args[0].toString();
      handles.delete(key); offsets.delete(key);
    }
  });
} catch (e) { counts.err++; send({ k: "err", e: "CloseHandle hook: " + e }); }

// ---------- Qt 语义层：QIODevice::readAll 返回值（解密后明文） ----------
function expQt(n) { return Process.getModuleByName("Qt5Core.dll").getExportByName(n); }

function readQByteArrayObj(addr) {
  try {
    const d = ptr(addr).readPointer();
    if (d.isNull()) return null;
    const size = d.add(4).readS32();
    if (size <= 0 || size > 65536) return null;
    const off = d.add(16).readS64();
    const data = d.add(off);
    let s = "";
    for (let i = 0; i < size; i++) s += String.fromCharCode(data.add(i).readU8());
    return s;
  } catch (e) { return null; }
}

try {
  // QIODevice::readAll() 返回 QByteArray（x64 MSVC: rcx=sret, rdx=this）
  Interceptor.attach(expQt("?readAll@QIODevice@@QEAA?AVQByteArray@@XZ"), {
    onLeave(ret) {
      try {
        counts.readall++;
        const s = readQByteArrayObj(ret);
        if (s && s.length > 8 && /^\s*\{/.test(s) && readallDumped < 500) {
          readallDumped++;
          send({ k: "json", s: s.slice(0, 3000) });
        }
      } catch (e) { counts.err++; }
    }
  });
} catch (e) { counts.err++; send({ k: "err", e: "readAll hook: " + e }); }

// QJsonDocument::fromJson（已确认真实导出名）
try {
  Interceptor.attach(expQt("?fromJson@QJsonDocument@@SA?AV1@AEBVQByteArray@@PEAUQJsonParseError@@@Z"), {
    onEnter(args) {
      try {
        const s = readQByteArrayObj(args[1]);
        if (s && s.length > 8 && /^\s*\{/.test(s) && /AlgoVersion|Effects|Effect|Radius|Strength/i.test(s) && readallDumped < 500) {
          readallDumped++;
          counts.json++;
          send({ k: "json", s: s.slice(0, 3000) });
        }
      } catch (e) { counts.err++; }
    }
  });
} catch (e) { counts.err++; send({ k: "err", e: "fromJson hook: " + e }); }

// 导出符号自检：确认 fromJson / readAll 真实名字
try {
  const names = Process.getModuleByName("Qt5Core.dll").enumerateExports()
    .map(e => e.name).filter(n => /fromJson|readAll|setFileName/i.test(n));
  send({ k: "symbols", list: names });
} catch (e) { counts.err++; }

// ---------- canary：自己调用 CreateFileW/ReadFile，验证钩子链路 ----------
try {
  const canaryPath = "D:\\programss\\REA\\REA\\artifacts\\canary_probe.txt";
  const wpath = Memory.allocUtf16String(canaryPath);
  const h = new NativeFunction(pCreateFileW, "pointer",
    ["pointer", "uint32", "uint32", "pointer", "uint32", "uint32", "pointer"])(
    wpath, F_READ, 1, ptr(0), OPEN_EXISTING, 0x80, ptr(0));
  if (!h.equals(INVALID) && !h.isNull()) {
    const buf = Memory.alloc(64);
    const out = Memory.alloc(4);
    new NativeFunction(pReadFile, "int",
      ["pointer", "pointer", "uint32", "pointer", "pointer"])(h, buf, 8, out, ptr(0));
    new NativeFunction(pCloseHandle, "int", ["pointer"])(h);
    counts.canary = 1;
    send({ k: "canary", p: canaryPath });
  } else {
    send({ k: "err", e: "canary CreateFileW failed" });
  }
} catch (e) { counts.err++; send({ k: "err", e: "canary: " + e }); }

rpc.exports = { stats() { return counts; } };
