# -*- coding: utf-8 -*-
"""在 pix-worker 启动后按时间点连续做全内存 minidump（不注入），用于抓“已加载 pixcook 数据”的瞬间。

用法：先启动本脚本（后台），再启动 pixcake.exe；脚本发现 pix-worker 后在第 3/13/28 秒落盘。
"""
import ctypes
import ctypes.wintypes as w
import json
import os
import subprocess
import time

OUT = r"D:\programss\REA\REA\exports\p3-models\mem"
os.makedirs(OUT, exist_ok=True)
PROCESS_ALL_ACCESS = 0x1F0FFF
MINIDUMP_WITH_FULL_MEMORY = 0x2
CREATE_ALWAYS = 2
GENERIC_WRITE = 0x40000000
POINTS = [5, 20, 40]


def dump(pid, path):
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    dbg = ctypes.WinDLL("dbghelp", use_last_error=True)
    hProc = k32.OpenProcess(PROCESS_ALL_ACCESS, False, pid)
    if not hProc:
        return False
    hFile = k32.CreateFileW(path, GENERIC_WRITE, 0, None, CREATE_ALWAYS, 0, None)
    if not hFile:
        k32.CloseHandle(hProc)
        return False
    ok = dbg.MiniDumpWriteDump(w.HANDLE(hProc), pid, w.HANDLE(hFile),
                              MINIDUMP_WITH_FULL_MEMORY, None, None, None)
    k32.CloseHandle(hFile)
    k32.CloseHandle(hProc)
    return bool(ok)


def workers():
    try:
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command",
             "Get-Process pix-worker -ErrorAction SilentlyContinue | "
             "Select-Object Id,WorkingSet64 | ConvertTo-Json -Compress; exit 0"], text=True)
    except subprocess.CalledProcessError:
        return []
    try:
        d = json.loads(out)
    except Exception:
        return []
    if not d:
        return []
    if isinstance(d, dict):
        d = [d]
    return [(x["Id"], x["WorkingSet64"]) for x in d]


def main():
    print("waiting for pix-worker ...", flush=True)
    t0 = None
    pids = {}
    dumped = {p: False for p in POINTS}
    while True:
        now_workers = workers()
        if now_workers and t0 is None:
            t0 = time.time()
            pids = {pid: ws for pid, ws in now_workers}
            print("found", [(p, ws // 1048576) for p, ws in now_workers], flush=True)
        if t0 is not None:
            el = time.time() - t0
            alive = {pid: ws for pid, ws in workers()}
            for p in POINTS:
                if not dumped[p] and el >= p:
                    dumped[p] = True
                    for pid, ws in (alive or pids).items():
                        tag = "w%02d" % p
                        path = os.path.join(OUT, "%s-%d.dmp" % (tag, pid))
                        t1 = time.time()
                        ok = dump(pid, path)
                        sz = os.path.getsize(path) / 1048576 if os.path.exists(path) else 0
                        print("%s pid=%d ws=%dMB %s %.0fMB %.1fs" %
                              (tag, pid, ws // 1048576, "ok" if ok else "FAIL", sz, time.time() - t1),
                              flush=True)
                    if not alive:
                        print("worker gone before %ds" % p, flush=True)
            if all(dumped.values()) or el > 90:
                print("done", flush=True)
                return
        time.sleep(1)


if __name__ == "__main__":
    main()
