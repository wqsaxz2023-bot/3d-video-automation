#!/usr/bin/env python3
"""从系统 .ttc 字体集合中取出单个字面，写成独立 .ttf（纯标准库，不改原字体文件）。

浏览器 @font-face/FontFace 只读集合里的第 0 个字面，兰亭黑 Heavy 在第 2 个，所以需要拆出来。
用法: python3 tools/extract_ttc.py <src.ttc> <index> <out.ttf>
"""
import struct
import sys


def extract(src, index, out):
    data = open(src, "rb").read()
    assert data[:4] == b"ttcf", "不是 TTC 文件"
    num = struct.unpack(">I", data[8:12])[0]
    assert 0 <= index < num, f"字面序号越界（共 {num} 个）"
    off = struct.unpack(">I", data[12 + 4 * index:16 + 4 * index])[0]
    sfnt, ntab = struct.unpack(">IH", data[off:off + 6])
    recs = [struct.unpack(">4sIII", data[off + 12 + 16 * i:off + 28 + 16 * i]) for i in range(ntab)]
    head = bytearray(data[off:off + 12])
    body = bytearray()
    table_dir = bytearray()
    pos = 12 + 16 * ntab
    for tag, csum, toff, tlen in recs:
        table_dir += struct.pack(">4sIII", tag, csum, pos + len(body), tlen)
        body += data[toff:toff + tlen]
        body += b"\0" * ((4 - tlen % 4) % 4)
    open(out, "wb").write(bytes(head + table_dir + body))


if __name__ == "__main__":
    extract(sys.argv[1], int(sys.argv[2]), sys.argv[3])
    print("写入", sys.argv[3])
