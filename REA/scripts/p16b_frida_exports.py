import json
import sys
import time

import frida

PID = int(sys.argv[1]) if len(sys.argv) > 1 else 22972

JS = """
const hits = [];
const mods = [];
for (const m of Process.enumerateModules()) {
  if (/Qt5Core/i.test(m.name)) {
    mods.push({name: m.name, path: m.path, base: m.base.toString()});
    for (const e of m.enumerateExports()) {
      if (/QFile|QIODevice|QLocalSocket/.test(e.name) && /read|write|open/i.test(e.name)) {
        hits.push(e.name);
      }
    }
  }
}
send({modules: mods, exports: hits});
"""


def on_message(msg, data):
    if msg["type"] == "send":
        payload = msg["payload"]
        print(json.dumps(payload, ensure_ascii=False, indent=2)[:6000])
    else:
        print("MSG:", msg, file=sys.stderr)


session = frida.attach(PID)
script = session.create_script(JS)
script.on("message", on_message)
script.load()
time.sleep(2)
session.detach()
