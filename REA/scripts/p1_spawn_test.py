"""R2 预检：spawn 注入是否可行（脚本先不挂钩，只确认注入后进程存活）。

用法：--exe <path> --secs 20
成功判据：进程在 resume 后持续存活 ≥ secs，且脚本能回传 module 列表。
"""
import argparse
import time

import frida

JS = """
'use strict';
send({ event: 'alive', pid: Process.id, modules: Process.enumerateModules().length });
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", required=True)
    ap.add_argument("--secs", type=int, default=20)
    args = ap.parse_args()

    dev = frida.get_local_device()
    pid = dev.spawn([args.exe])
    print("spawned pid", pid, flush=True)
    session = dev.attach(pid)
    sc = session.create_script(JS)
    sc.on("message", lambda m, d: print(m, flush=True))
    sc.load()
    time.sleep(1.0)
    dev.resume(pid)
    print("resumed", flush=True)
    t0 = time.time()
    while time.time() - t0 < args.secs:
        time.sleep(1)
    alive = any(p.pid == pid for p in dev.enumerate_processes())
    print(f"RESULT alive={alive}", flush=True)


if __name__ == "__main__":
    main()
