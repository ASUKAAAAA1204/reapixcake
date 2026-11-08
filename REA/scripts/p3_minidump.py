# -*- coding: utf-8 -*-
"""对 pix-worker / pixcake 生成全内存 minidump（不注入、不挂钩，避免反调试）。"""
import ctypes, ctypes.wintypes as w, os, sys, time

OUT = r"D:\programss\REA\REA\exports\p3-models\mem"
os.makedirs(OUT, exist_ok=True)

PROCESS_ALL_ACCESS = 0x1F0FFF
MINIDUMP_WITH_FULL_MEMORY = 0x2
CREATE_ALWAYS = 2
GENERIC_WRITE = 0x40000000


class MINIDUMP_EXCEPTION_INFORMATION(ctypes.Structure):
    _fields_ = [("ThreadId", w.DWORD), ("ExceptionPointers", ctypes.c_void_p),
                ("ClientPointers", w.BOOL)]


def dump(pid, path):
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    dbg = ctypes.WinDLL("dbghelp", use_last_error=True)
    hProc = k32.OpenProcess(PROCESS_ALL_ACCESS, False, pid)
    if not hProc:
        print("OpenProcess failed", pid, ctypes.get_last_error())
        return False
    hFile = k32.CreateFileW(path, GENERIC_WRITE, 0, None, CREATE_ALWAYS, 0, None)
    if not hFile:
        print("CreateFile failed", ctypes.get_last_error())
        return False
    ok = dbg.MiniDumpWriteDump(w.HANDLE(hProc), pid, w.HANDLE(hFile),
                              MINIDUMP_WITH_FULL_MEMORY, None, None, None)
    if not ok:
        print("MiniDumpWriteDump failed", pid, ctypes.get_last_error())
    k32.CloseHandle(hFile)
    k32.CloseHandle(hProc)
    return bool(ok)


def pix_pids():
    import subprocess, json
    out = subprocess.check_output(
        ["powershell", "-NoProfile", "-Command",
         "Get-Process | Where-Object { $_.ProcessName -match 'pix-worker|pixcake' } | "
         "Select-Object Id,ProcessName,WorkingSet64 | ConvertTo-Json -Compress"],
        text=True)
    try:
        data = json.loads(out)
    except Exception:
        return []
    if isinstance(data, dict):
        data = [data]
    return [(d["Id"], d["ProcessName"], d["WorkingSet64"]) for d in data]


def main():
    targets = pix_pids()
    if not targets:
        print("no pix processes"); return
    for pid, name, ws in targets:
        tag = sys.argv[1] if len(sys.argv) > 1 else time.strftime("%H%M%S")
        path = os.path.join(OUT, f"{tag}-{name}-{pid}.dmp")
        print(f"dumping {name} pid={pid} ws={ws/1048576:.0f}MB -> {path}")
        t0 = time.time()
        ok = dump(pid, path)
        sz = os.path.getsize(path) / 1048576 if os.path.exists(path) else 0
        print(f"  {'ok' if ok else 'FAIL'} {sz:.0f}MB in {time.time()-t0:.1f}s")


if __name__ == "__main__":
    main()
