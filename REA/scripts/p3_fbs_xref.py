"""Locate .fbs decode-entry string references in PixCake PE files.

Scans .text for RIP-relative lea/mov references pointing at known AIGC/FBS
related strings. Zero hits on a protected .text means the code is encrypted
by VMProtect and the decode routine cannot be reached statically.

Usage: python p3_fbs_xref.py [pixcake.exe] [pix-worker.exe]
"""
import struct
import sys

import pefile

KEYS = [
    b"AiGenerateTaskPrivate::downloadDataContent begin url=",
    b"AiGenerateTaskPrivate::downloadFinished and m_finishedResponse",
    b"FbsAIGCResponseHandlerBase::handleResponseParse",
    b"BackgroundOutpaintResponseHandler::handleResponseParse fbs parse status=",
    b"stage.fbsParsing",
    b"stage.fbsDownloading",
    b"fbs_unzip_size",
    b"fbs_zip_size",
    b"fbs_cache",
    b"fbs aigc response handler",
    b"saveResponseToFile fbsFile is empty",
    b"AiGenerateTaskPrivate CloudController::aigcResultChanged",
]

MODRM_RIP = (0x05, 0x0D, 0x15, 0x1D, 0x25, 0x2D, 0x35, 0x3D)
OPS = (0x48, 0x4C)


def file_off_to_va(pe, off):
    for s in pe.sections:
        if s.PointerToRawData <= off < s.PointerToRawData + s.SizeOfRawData:
            return (pe.OPTIONAL_HEADER.ImageBase + s.VirtualAddress
                    + (off - s.PointerToRawData))
    return None


def scan(path):
    pe = pefile.PE(path, fast_load=True)
    text = [s for s in pe.sections if s.Name.rstrip(b"\x00") == b".text"][0]
    raw = open(path, "rb").read()
    t0, tsz = text.PointerToRawData, text.SizeOfRawData
    body = raw[t0:t0 + tsz]
    base_va = pe.OPTIONAL_HEADER.ImageBase + text.VirtualAddress

    print(f"== {path}")
    print(f"   .text raw={t0:#x} size={tsz:#x} va={base_va:#x}")
    for key in KEYS:
        offs = []
        start = 0
        while True:
            i = raw.find(key, start)
            if i < 0:
                break
            va = file_off_to_va(pe, i)
            if va:
                offs.append((i, va))
            start = i + 1
        if not offs:
            print(f"   [miss] {key.decode()}")
            continue
        for foff, va in offs[:4]:
            hits = []
            for oi in OPS:
                for modrm in MODRM_RIP:
                    pat = bytes((oi, 0x8D, modrm))
                    pos = 0
                    while True:
                        j = body.find(pat, pos)
                        if j < 0:
                            break
                        nxt = base_va + j + 7
                        disp = struct.unpack_from("<i", body, j + 3)[0]
                        if nxt + disp == va:
                            hits.append(t0 + j)
                        pos = j + 1
            print(f"   {key.decode()[:52]:52s} file={foff:#08x} va={va:#x} "
                  f"xrefs={len(hits)} {[hex(x) for x in hits[:6]]}")


if __name__ == "__main__":
    targets = sys.argv[1:] or [
        r"D:\programss\REA\像素蛋糕\pixcake_2\pixcake.exe",
        r"D:\programss\REA\像素蛋糕\pixcake_2\pix-worker.exe",
    ]
    for t in targets:
        scan(t)
