"""Find jumps/calls whose target equals a given RVA.

usage: jumpto.py <exe> <target-rva-hex>
"""
import sys
import pefile

path, tgt_s = sys.argv[1:3]
tgt = int(tgt_s, 16)

data = open(path, "rb").read()
pe = pefile.PE(path, fast_load=True)
IB = pe.OPTIONAL_HEADER.ImageBase

hits = []
for s in pe.sections:
    if not (s.Characteristics & 0x20000000):
        continue
    raw = data[s.PointerToRawData:s.PointerToRawData + s.SizeOfRawData]
    rva0 = s.VirtualAddress
    for i in range(len(raw) - 6):
        src = rva0 + i
        b = raw[i]
        # rel8: eb / 70-7f / e0-e7
        if b == 0xEB or (0x70 <= b <= 0x7F) or (0xE0 <= b <= 0xE7):
            if src + 2 + int.from_bytes(raw[i + 1:i + 2], "little", signed=True) == tgt:
                hits.append((src, raw[i:i + 2].hex(), "rel8"))
        # rel32: e9 / e8 / 0f 80-8f
        if b in (0xE9, 0xE8):
            if src + 5 + int.from_bytes(raw[i + 1:i + 5], "little", signed=True) == tgt:
                hits.append((src, raw[i:i + 5].hex(), "rel32"))
        if b == 0x0F and i + 6 <= len(raw) and 0x80 <= raw[i + 1] <= 0x8F:
            if src + 6 + int.from_bytes(raw[i + 2:i + 6], "little", signed=True) == tgt:
                hits.append((src, raw[i:i + 6].hex(), "jcc32"))

print("target rva 0x%x : %d refs" % (tgt, len(hits)))
for src, hx, kind in sorted(hits):
    print("  0x%x  %-14s %s" % (src, hx, kind))
