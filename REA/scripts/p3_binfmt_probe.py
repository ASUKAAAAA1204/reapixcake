"""P3: pix-worker.exe 编解码/推理库符号普查（静态只读）。

目的：确认容器载荷的解压算法（zstd/lz4/brotli/deflate/自定义）以及本地推理引擎
（MNN/onnx/ncnn/tensorrt/opencv-dnn）。统计关键 token 出现次数，并给出可读上下文。
"""
import mmap
import re
import sys

BIN = r"D:\programss\REA\像素蛋糕\pixcake_2\pix-worker.exe"

TOKENS = [b"MNN", b"mnn", b"zstd", b"ZSTD", b"Zstd", b"LZ4", b"lz4", b"Brotli", b"brotli",
          b"snappy", b"libdeflate", b"pixcook", b"PixCook", b"PIXCOOK", b"pixcipher",
          b"onnx", b"ONNX", b"ncnn", b"TensorRT", b"tensorrt", b"OpenVINO", b"dnn",
          b"aes", b"AES", b"ChaCha", b"chacha", b"rc4", b"RC4", b"xxtea", b"XXTEA",
          b"flatbuffers", b"FlatBuffers", b"ByteBuffer", b"effect.json", b"Configure",
          b"LookupModelPath", b"PackageModelMap", b"AIModel"]
STR = re.compile(rb"[ -~]{4,}")

with open(BIN, "rb") as f:
    mm = f.read()
    print("size", len(mm))
    for t in TOKENS:
        cnt = mm.count(t)
        if not cnt:
            print("%-16s %5d" % (t.decode(), cnt))
            continue
        ctx = []
        pos = 0
        while len(ctx) < 3:
            i = mm.find(t, pos)
            if i < 0:
                break
            a = max(0, i - 120)
            seg = mm[a:i + 160]
            strings = [s.decode("latin1") for s in STR.findall(seg)]
            ctx.append(" | ".join(strings)[:300])
            pos = i + 1
        print("%-16s %5d" % (t.decode(), cnt))
        for c in ctx:
            print("    ", c)

    # 导入表里是否出现压缩/推理 dll
    for t in (b".dll", b"libcrypto", b"libssl", b"Qt6", b"Qt5"):
        print("%-16s %5d" % (t.decode(), mm.count(t)))
