# -*- coding: utf-8 -*-
"""扫描 minidump 全内存流，找 MNN/flatbuffer 模型候选。

用法: python p3_scan_dump.py <dump1> [dump2 ...]
输出: exports/p3-models/mem/scan-<name>.json 及控制台摘要
"""
import struct, sys, os, json, re
import numpy as np

OUT = r"D:\programss\REA\REA\exports\p3-models\mem"

MEM64 = 9


def iter_memory64(path):
    with open(path, 'rb') as f:
        head = f.read(32)
        sig, ver, nstreams, dir_rva, chk, tds, flags = struct.unpack('<IIIIIIQ', head)
        if sig != 0x504D444D:
            raise ValueError('not a minidump')
        f.seek(dir_rva)
        for _ in range(nstreams):
            st, dsz, rva = struct.unpack('<III', f.read(12))
            if st == MEM64:
                f.seek(rva)
                nranges, base_rva = struct.unpack('<QQ', f.read(16))
                descs = []
                for _ in range(nranges):
                    start, size = struct.unpack('<QQ', f.read(16))
                    descs.append((start, size))
                # 按需逐个产出 (start, size, file_offset)
                off = base_rva
                for start, size in descs:
                    yield start, size, off
                    off += size


def read_range(path, off, size):
    with open(path, 'rb') as f:
        f.seek(off)
        return f.read(size)


def fb_check(buf, o, max_str_desc='Net'):
    """校验偏移 o 处是否为合法 flatbuffer 根表；返回 (ok, fields, biz_code)"""
    n = len(buf)
    if o + 8 > n:
        return False, 0, b''
    root_rel = struct.unpack_from('<I', buf, o)[0]
    if root_rel > 0x40000 or root_rel < 4:
        return False, 0, b''
    rp = o + root_rel
    if rp + 8 > n:
        return False, 0, b''
    soff = struct.unpack_from('<i', buf, rp)[0]
    vt = rp - soff
    if vt < o or vt + 4 > n:
        return False, 0, b''
    vtsize, tsize = struct.unpack_from('<HH', buf, vt)
    if vtsize < 8 or vtsize > 512 or vtsize % 2:
        return False, 0, b''
    nfields = (vtsize - 4) // 2
    if nfields < 8:
        return False, 0, b''
    if tsize < 8 or tsize > 4096:
        return False, 0, b''
    # 字段0：字符串
    fo = struct.unpack_from('<H', buf, vt + 4)[0]
    if fo == 0:
        return False, nfields, b''
    p = rp + fo
    if p + 4 > n:
        return False, nfields, b''
    srel = struct.unpack_from('<I', buf, p)[0]
    sp = p + srel
    if sp + 4 > n:
        return False, nfields, b''
    slen = struct.unpack_from('<I', buf, sp)[0]
    if slen < 1 or slen > 64 or sp + 4 + slen > n:
        return False, nfields, b''
    s = buf[sp + 4:sp + 4 + slen]
    if not all(32 <= c < 127 for c in s):
        return False, nfields, b''
    return True, nfields, s


def scan(path):
    results = []
    mnn_hits = 0
    total = 0
    for start, size, off in iter_memory64(path):
        total += size
        if size < 1024:
            continue
        try:
            buf = read_range(path, off, size)
        except Exception:
            continue
        if len(buf) < 1024:
            continue
        mnn_hits += buf.count(b'MNN')
        arr = np.frombuffer(buf, dtype=np.uint8)
        # 16 字节对齐处的 u32
        n16 = (len(buf) // 16) * 16
        if n16 < 16384:
            continue
        small = arr[0:n16:16].astype(np.uint64) | (arr[1:n16:16].astype(np.uint64) << 8) \
            | (arr[2:n16:16].astype(np.uint64) << 16) | (arr[3:n16:16].astype(np.uint64) << 24)
        idx = np.nonzero((small >= 8) & (small <= 0x4000))[0]
        for i in idx:
            o = int(i) * 16
            ok, nf, s = fb_check(buf, o)
            if ok:
                results.append({'base': start + o, 'fields': nf,
                                'biz': s.decode('latin1'),
                                'head': buf[o:o + 64].hex()})
    return {'file': os.path.basename(path), 'bytes': total,
            'mnn_str': mnn_hits, 'candidates': results}


def main():
    for p in sys.argv[1:]:
        print('scanning', os.path.basename(p), flush=True)
        r = scan(p)
        outp = os.path.join(OUT, 'scan-' + os.path.basename(p)[:-4] + '.json')
        with open(outp, 'w', encoding='utf-8') as f:
            json.dump(r, f, ensure_ascii=False, indent=1)
        print(f"  bytes={r['bytes']/1048576:.0f}MB mnn_str={r['mnn_str']} candidates={len(r['candidates'])}")
        for c in r['candidates'][:8]:
            print('   ', hex(c['base']), 'fields=', c['fields'], 'biz=', c['biz'])


if __name__ == '__main__':
    main()
