"""Find code refs to a string in a PE, disassemble around them.

usage: refs.py <exe> <string-hex-or-literal> [context-bytes]
"""
import sys
import pefile
import capstone

path, needle = sys.argv[1], sys.argv[2]
ctx = int(sys.argv[3], 0) if len(sys.argv) > 3 else 0x60
if needle.startswith("0x"):
    needle_b = bytes.fromhex(needle[2:])
else:
    needle_b = needle.encode()

data = open(path, "rb").read()
pe = pefile.PE(path, fast_load=True)
IB = pe.OPTIONAL_HEADER.ImageBase
off = data.find(needle_b)
if off < 0:
    sys.exit("string not found")
rva = pe.get_rva_from_offset(off)
va = IB + rva
print("string rva 0x%x va 0x%x" % (rva, va))

texts = [s for s in pe.sections if s.Characteristics & 0x20000000]
if not texts:
    sys.exit("no executable section")
refs = []
for text in texts:
    raw = data[text.PointerToRawData:text.PointerToRawData + text.SizeOfRawData]
    base = IB + text.VirtualAddress

    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    for i in range(len(raw) - 7):
        b = raw[i:i + 7]
        # lea r64, [rip+disp32] : 48/4C 8D 05/0D/15/1D/25/2D/35/3D
        if 0x48 <= b[0] <= 0x4F and b[1] == 0x8D and (b[2] & 0xC7) == 0x05:
            disp = int.from_bytes(b[3:7], "little", signed=True)
            if base + i + 7 + disp == va:
                refs.append((text, i))
print("refs:", [hex(t.VirtualAddress + r) for t, r in refs])

md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
for text, r in refs:
    raw = data[text.PointerToRawData:text.PointerToRawData + text.SizeOfRawData]
    base = IB + text.VirtualAddress
    start = max(0, r - ctx)
    print("--- around rva 0x%x" % (text.VirtualAddress + r))
    for ins in md.disasm(raw[start:r + ctx], base + start):
        addr = ins.address - IB
        o = start + (ins.address - (base + start))
        mark = " <== REF" if ins.address == base + r else ""
        print("  0x%x: %-24s %s %s%s" % (addr, raw[o:o + ins.size].hex(),
                                         ins.mnemonic, ins.op_str, mark))
