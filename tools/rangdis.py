"""Disassemble an RVA range of a PE.

usage: dis.py <exe> <lo-rva-hex> <hi-rva-hex>
"""
import sys
import pefile
import capstone

path, lo_s, hi_s = sys.argv[1:4]
lo, hi = int(lo_s, 16), int(hi_s, 16)

data = open(path, "rb").read()
pe = pefile.PE(path, fast_load=True)
IB = pe.OPTIONAL_HEADER.ImageBase
md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)

for s in pe.sections:
    if not (s.Characteristics & 0x20000000):
        continue
    va0 = IB + s.VirtualAddress
    va1 = va0 + s.SizeOfRawData
    if not (va0 <= IB + lo < va1):
        continue
    raw = data[s.PointerToRawData:s.PointerToRawData + s.SizeOfRawData]
    start = lo - s.VirtualAddress
    end = min(len(raw), hi - s.VirtualAddress)
    for ins in md.disasm(raw[start:end], IB + lo):
        o = start + ins.address - (IB + lo)
        print("0x%x: %-24s %s %s" % (ins.address - IB, raw[o:o + ins.size].hex(),
                                     ins.mnemonic, ins.op_str))
