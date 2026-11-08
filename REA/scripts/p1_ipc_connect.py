#!/usr/bin/env python3
"""P1-6 step1: connect to the PixCake QLocalSocket server (named pipe) and observe raw bytes."""
import os
import threading
import time

PIPE = r"\\.\pipe\PixCake-qt_pro-pix-1793704595069"
OUT = r"D:\programss\REA\REA\exports\ipc-connect.log"

lines = []


def log(msg):
    stamp = time.strftime("%H:%M:%S")
    lines.append(f"[{stamp}] {msg}")
    print(msg)


def main():
    log(f"trying {PIPE}")
    try:
        f = open(PIPE, "r+b", buffering=0)
        log("connected")
    except Exception as e:
        log(f"connect failed: {e!r}")
        with open(OUT, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines))
        return

    stop = threading.Event()

    def reader():
        while not stop.is_set():
            try:
                data = f.read(4096)
            except Exception as e:
                log(f"read error: {e!r}")
                return
            if not data:
                log("server closed / EOF")
                return
            log(f"recv {len(data)}B: {data[:200]!r}")

    t = threading.Thread(target=reader, daemon=True)
    t.start()
    time.sleep(6)
    stop.set()
    try:
        f.close()
    except Exception:
        pass
    log("closed")
    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))


if __name__ == "__main__":
    main()
