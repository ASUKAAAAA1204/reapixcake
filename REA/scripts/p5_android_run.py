"""P5 运行期探针驱动：arm64 真机 + adb + 已 root 的 frida-server。

前置：手机已 root（Magisk）并开启 USB 调试；frida-server 二进制已在 tools/apps。
用法：
    D:\\programss\\REA\\tools\\pyenv\\Scripts\\python.exe p5_android_run.py --secs 120

流程：校验设备 → push/启动 frida-server → spawn 客户端 → 加载 p5_android_probe.js
→ 记录 JSONL（模块/符号普查、TLS 信任链、模型加载调用）→ 到时间后退出并结束进程。

产物：exports/p5-device/probe-<ts>.jsonl
"""
import argparse
import json
import os
import subprocess
import sys
import time

ADB = r"D:\programss\REA\tools\apps\platform-tools\platform-tools\adb.exe"
FRIDA_SERVER = r"D:\programss\REA\tools\apps\frida-server\frida-server-17.25.2-android-arm64"
PKG = "com.xiangtian.pixcake"
HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "p5_android_probe.js")
OUT_DIR = r"D:\programss\REA\REA\exports\p5-device"
REMOTE = "/data/local/tmp/frida-server"


def adb(*args, serial=None):
    cmd = [ADB] + (["-s", serial] if serial else []) + list(args)
    return subprocess.run(cmd, capture_output=True, text=True)


def pick_device():
    out = adb("devices").stdout
    devices = [l.split("\t")[0].strip() for l in out.splitlines()[1:] if l.strip()]
    if not devices:
        sys.exit("没有设备：`adb devices` 为空。请插上 arm64 真机并开启 USB 调试。")
    print("device: " + devices[0])
    return devices[0]


def check_root(serial):
    r = adb("shell", "su -c id", serial=serial)
    if "uid=0" not in r.stdout:
        sys.exit("设备无 root：frida-server 无法运行（不改包方案到此为止）。\n"
                 "提示：需 Magisk 等 root 环境；非 root 只能改包注 gadget，违反本项目“不改安装包”约束。")


def start_server(serial):
    adb("push", FRIDA_SERVER, REMOTE, serial=serial)
    adb("shell", "su -c 'chmod 755 %s'" % REMOTE, serial=serial)
    adb("shell", "su -c 'pkill -f frida-server; (nohup %s >/dev/null 2>&1 &)'" % REMOTE, serial=serial)
    time.sleep(2)
    r = adb("shell", "su -c 'ps -A | grep frida-server'", serial=serial)
    print("frida-server: " + (r.stdout.strip() or "NOT running"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--secs", type=int, default=120, help="采样时长")
    args = ap.parse_args()

    import frida  # 延迟导入，缺依赖时给出可读提示

    serial = pick_device()
    check_root(serial)
    start_server(serial)

    dev = frida.get_usb_device(timeout=20)
    pid = dev.spawn([PKG])
    print("spawned pid=%d" % pid)

    os.makedirs(OUT_DIR, exist_ok=True)
    out = os.path.join(OUT_DIR, "probe-%s.jsonl" % time.strftime("%Y%m%d-%H%M%S"))
    fh = open(out, "w", encoding="utf-8")

    def on_message(msg, data):
        if msg.get("type") == "send":
            fh.write(json.dumps(msg["payload"], ensure_ascii=False) + "\n")
        else:
            fh.write(json.dumps({"type": "frida-error", "payload": msg}, ensure_ascii=False) + "\n")
        fh.flush()

    session = dev.attach(pid)
    script = session.create_script(open(SCRIPT, encoding="utf-8").read())
    script.on("message", on_message)
    script.load()
    dev.resume(pid)
    print("采样中 %ds（请在手机上操作：登录后打开一个项目并拖动任一滑块）" % args.secs)

    try:
        time.sleep(args.secs)
    finally:
        fh.close()
        try:
            dev.kill(pid)
        except Exception:
            pass
        session.detach()
    print("done -> " + out)


if __name__ == "__main__":
    main()
