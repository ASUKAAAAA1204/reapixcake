#!/usr/bin/env python3
"""P2 probes: Qt RCC (qres) unpack, pixcook header/entropy scan, effect.json stats."""
import json
import math
import os
import struct
import zlib
from collections import Counter

INSTALL = r"D:\programss\REA\像素蛋糕\pixcake_2"
RES = os.path.join(INSTALL, "Resources")
EXPORTS = r"D:\programss\REA\REA\exports"

F_DIR, F_COMP, F_EMPTY = 0x01, 0x02, 0x04


def be32(b, o):
    return struct.unpack_from(">I", b, o)[0]


def parse_rcc(path):
    d = open(path, "rb").read()
    assert d[:4] == b"qres", "not qres"
    version = be32(d, 4)
    tree_off = be32(d, 8)
    data_off = be32(d, 12)
    name_off = be32(d, 16)
    flags = be32(d, 20) if version >= 3 else 0

    entries = []

    def name_at(off):
        raw = d[name_off + off:]
        # UTF-16BE until zero terminator
        end = 0
        while end + 1 < len(raw) and raw[end] != 0:
            end += 2
        return raw[:end].decode("utf-16-be", "replace")

    def walk(node_idx, prefix):
        flags_ = be32(d, tree_off + node_idx * 16 + 4)
        count = be32(d, tree_off + node_idx * 16 + 8)
        val = be32(d, tree_off + node_idx * 16 + 12)
        if not (flags_ & F_DIR):
            name = name_at(be32(d, tree_off + node_idx * 16)) if be32(d, tree_off + node_idx * 16) else ""
            if count:
                # directory node: children
                pass
            return
        for i in range(count):
            child = node_idx + 1 + i
            cname_off = be32(d, tree_off + child * 16)
            cflags = be32(d, tree_off + child * 16 + 4)
            ccount = be32(d, tree_off + child * 16 + 8)
            cval = be32(d, tree_off + child * 16 + 12)
            cname = name_at(cname_off) if cname_off else ""
            rel = (prefix + "/" + cname) if prefix else cname
            if cflags & F_DIR:
                entries.append({"type": "dir", "path": rel})
                # direct children only when count>0
                if ccount:
                    walk_children(child, rel, ccount)
            elif cflags & F_COMP:
                blob = d[data_off + cval:]
                # 4-byte BE uncompressed size + zlib data
                ucomp = be32(blob, 0)
                try:
                    payload = zlib.decompress(blob[4:])
                except Exception:
                    payload = b""
                entries.append({"type": "file", "path": rel, "compressed": True,
                                "usize": ucomp, "size": len(payload), "data": payload})
            else:
                size = name_off_payload_size(child)
                payload = d[data_off + cval: data_off + cval + size]
                entries.append({"type": "file", "path": rel, "compressed": False,
                                "usize": size, "size": len(payload), "data": payload})

    # Qt stores a flat tree; compute payload size of a file node by next node offset
    def name_off_payload_size(_child):
        return 0  # replaced below

    def walk_children(node_idx, prefix, count):
        for i in range(count):
            child = node_idx + 1 + i
            cname_off = be32(d, tree_off + child * 16)
            cflags = be32(d, tree_off + child * 16 + 4)
            ccount = be32(d, tree_off + child * 16 + 8)
            cval = be32(d, tree_off + child * 16 + 12)
            cname = name_at(cname_off) if cname_off else ""
            rel = (prefix + "/" + cname) if prefix else cname
            if cflags & F_DIR:
                entries.append({"type": "dir", "path": rel})
                if ccount:
                    walk_children(child, rel, ccount)
            else:
                entries.append({"type": "file", "path": rel, "compressed": bool(cflags & F_COMP),
                                "usize": cval, "size": cval, "data": b""})

    # NOTE: payload size needs the *next* file offset; recompute after walk
    walk_root_placeholder = None
    return {"version": version, "tree_off": tree_off, "data_off": data_off,
            "name_off": name_off, "flags": flags, "size": len(d)}
