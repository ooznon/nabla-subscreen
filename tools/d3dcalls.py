"""Find D3D device-method call sites by vtable disp in a byte range.

usage: d3dcalls.py <exe> <disp-hex> <lo-rva-hex> <hi-rva-hex> [ctx]
disp: CreateRenderTarget=0xE0 CreateDepthStencilSurface=0xE8 StretchRect=0x110
      SetRenderTarget=0x128 Present=0x88 GetBackBuffer(dev)=0x90
"""
import sys
import pefile
import capstone

path, disp_s, lo_s, hi_s = sys.argv[1:5]
disp = int(disp_s, 16)
lo, hi = int(lo_s, 16), int(hi_s, 16)
ctx = int(sys.argv[5], 0) if len(sys.argv) > 5 else 0x30

data = open(path, "rb").read()
pe = pefile.PE(path, fast_load=True)
IB = pe.OPTIONAL_HEADER.ImageBase
md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)

d32 = disp.to_bytes(4, "little")

hits = []
for s in pe.sections:
    if not (s.Characteristics & 0x20000000):
        continue
    raw = data[s.PointerToRawData:s.PointerToRawData + s.SizeOfRawData]
    base = IB + s.VirtualAddress
    for i in range(len(raw) - 8):
        rva = base + i - IB
        if not (lo <= rva < hi):
            continue
        if raw[i] != 0xFF:
            continue
        j = i + 1
        if j < len(raw) and 0x40 <= raw[j] <= 0x4F:
            j += 1  # REX between opcode and modrm
        if j >= len(raw):
            continue
        m = raw[j]
        if (m >> 3) & 7 != 2:  # /2 = call
            continue
        if disp <= 0xFF and j + 1 < len(raw) and (m & 0xC7) == 0x40 and raw[j + 1] == disp:
            hits.append((raw, base, i))                              # [reg+disp8]
        elif j + 5 <= len(raw) and (m & 0xC7) == 0x80 and raw[j + 1:j + 5] == d32:
            hits.append((raw, base, i))                              # [reg+disp32]

print("%d hits for disp 0x%x in rva [0x%x,0x%x)" % (len(hits), disp, lo, hi))
for raw, base, i in hits:
    print("--- rva 0x%x" % (base + i - IB))
    st = max(0, i - ctx)
    for ins in md.disasm(raw[st:i + 6], base + st):
        o = st + ins.address - (base + st)
        mark = " <== CALL" if ins.address == base + i else ""
        print("    0x%x: %-24s %s %s%s" % (ins.address - IB, raw[o:o + ins.size].hex(),
                                           ins.mnemonic, ins.op_str, mark))
