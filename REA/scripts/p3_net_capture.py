# -*- coding: utf-8 -*-
"""抓取 Qt5Network 的 TLS 明文（QSslSocket readData/writeData），用于 AI 功能云端请求/响应取证。
不导出、不改业务逻辑，只旁路记录。
用法: python p3_net_capture.py <pid> [<pid> ...]
"""
import frida, sys, os, json, time

OUT = r"D:\programss\REA\REA\exports\p3-net"
os.makedirs(OUT, exist_ok=True)
META = os.path.join(OUT, "capture-%s.jsonl" % time.strftime("%H%M%S"))

JS = r'''
var seq = 0;
function emit(tag, ptr, n, src) {
  try {
    var len = Math.min(Math.max(n, 0), 262144);
    if (len < 64) return;
    var b = ptr.readByteArray(len);
    if (!b) return;
    seq++;
    send({tag: tag, src: src, len: len, id: seq, pid: Process.id}, b);
  } catch (e) {}
}
function hook(name, dir) {
  var a = null;
  try {
    var m = Process.getModuleByName('Qt5Network.dll');
    a = m.getExportByName(name);
  } catch (e) {
    try { a = Module.getGlobalExportByName(name); } catch (e2) { a = null; }
  }
  if (a === null) { send({err: 'missing ' + name}); return; }
  Interceptor.attach(a, {
    onEnter: function (args) { this.p = args[1]; this.n = args[2].toInt32(); },
    onLeave: function (ret) {
      if (dir === 'out') { emit('out', this.p, this.n, 'writeData'); }
      else { var got = ret.toInt32(); if (got > 0) emit('in', this.p, got, 'readData'); }
    }
  });
}
function hookSsl(name, dir) {
  var a = null;
  try {
    var m = Process.getModuleByName('libssl-1_1-x64.dll');
    a = m.getExportByName(name);
  } catch (e) { a = null; }
  if (a === null) { send({err: 'missing ssl ' + name}); return; }
  if (dir === 'in') {
    Interceptor.attach(a, {
      onEnter: function (args) { this.p = args[1]; this.n = args[2].toInt32(); },
      onLeave: function (ret) { var got = ret.toInt32(); if (got > 0) emit('in', this.p, got, name); }
    });
  } else {
    Interceptor.attach(a, {
      onEnter: function (args) { this.p = args[1]; this.n = args[2].toInt32(); },
      onLeave: function (ret) { if (this.n > 0) emit('out', this.p, this.n, name); }
    });
  }
}

hook('?writeData@QSslSocket@@MEAA_JPEBD_J@Z', 'out');
hook('?readData@QSslSocket@@MEAA_JPEAD_J@Z', 'in');
hookSsl('SSL_write', 'out');
hookSsl('SSL_read', 'in');
send({ready: true, pid: Process.id, mod: Process.mainModule.name});
'''


def run(pid, meta_path):
    try:
        session = frida.attach(pid)
    except Exception as e:
        print("ATTACH FAIL pid=%s: %s" % (pid, e))
        return None
    script = session.create_script(JS)

    def on_message(msg, data):
        if msg.get("type") == "send":
            p = msg["payload"]
            if "ready" in p:
                print("READY pid=%s mod=%s" % (p["pid"], p["mod"]))
                return
            if "err" in p:
                print("ERR pid=%s %s" % (pid, p["err"]))
                return
            name = "%s-%s-%03d-%s.bin" % (pid, p["tag"], p["id"], p["len"])
            path = os.path.join(OUT, name)
            if data:
                with open(path, "wb") as f:
                    f.write(data)
            with open(meta_path, "a", encoding="utf-8") as f:
                f.write(json.dumps({"pid": p["pid"], "tag": p["tag"], "src": p["src"],
                                    "len": p["len"], "file": name,
                                    "ts": time.strftime("%H:%M:%S")}, ensure_ascii=False) + "\n")
        elif msg.get("type") == "error":
            print("JS ERROR pid=%s: %s" % (pid, msg.get("stack")))

    script.on("message", on_message)
    script.load()
    return session


def main():
    pids = [int(x) for x in sys.argv[1:]]
    if not pids:
        print("usage: p3_net_capture.py <pid> ..."); return
    print("meta ->", META)
    sessions = [run(pid, META) for pid in pids]
    if not any(sessions):
        print("no session attached"); return
    print("capturing ... Ctrl+C to stop")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
