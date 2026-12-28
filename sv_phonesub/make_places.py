"""Writes places.h: where things are in the game build this mod was made for, and a pattern
of the code around each, so the mod can find them again in a build it has never seen.
Run it only when moving the mod to a new known build. Needs capstone.

Patterns keep the memory offsets the mod relies on and blank out addresses, which change
in every build. The `check` entries exist only to pin down such offsets."""
import os, re, struct
from capstone import Cs, CS_ARCH_X86, CS_MODE_64

HERE = os.path.dirname(os.path.abspath(__file__))
raw = open(os.path.join(HERE, "..", "..", "modules", "soundvoltex.dll"), "rb").read()
nt = struct.unpack_from("<I", raw, 60)[0]
assert struct.unpack_from("<I", raw, nt + 8)[0] == 0x6B2265BA, "edit the addresses below for this build first"
nsec, opt = struct.unpack_from("<H", raw, nt + 6)[0], struct.unpack_from("<H", raw, nt + 20)[0]
M = bytearray(struct.unpack_from("<I", raw, nt + 80)[0])
for i in range(nsec):
    _, va, n, p = struct.unpack_from("<4I", raw, nt + 24 + opt + 40 * i + 8)
    M[va:va + n] = raw[p:p + n]
    if i == 0: TEXT = bytes(M[va:va + n]); T0 = va
M = bytes(M)
pd, pn = struct.unpack_from("<II", raw, nt + 24 + 112 + 24)               # .pdata: where functions end
ENDS = {s: e for s, e, _ in struct.iter_unpack("<III", M[pd:pd + pn // 12 * 12])}
md = Cs(CS_ARCH_X86, CS_MODE_64); md.detail = True


def pattern(a, end, least=24, want=None):
    """Smallest pattern from `a` that occurs once. Returns [(byte, known)]."""
    out = []
    for i in md.disasm(M[a:end], a):
        b = [(x, True) for x in i.bytes]
        def blank(o, n=4):
            for k in range(o, o + n): b[k] = (0, False)
        mem = [o for o in i.operands if o.type == 3]
        if mem and i.disp_size == 4 and (mem[0].mem.base == 41 or 0x40000 <= i.disp < len(M)): blank(i.disp_offset)
        if i.mnemonic == "call" and i.bytes[0] == 0xE8 or i.mnemonic[0] == "j" and i.imm_size == 4: blank(i.imm_offset)
        out += b
        if sum(k for _, k in out) >= least and (not want or i.address >= want) and once(out): return out
    assert once(out), f"{a:x}: not unique, even to its end"
    return out


def once(p):
    rx = b"".join(re.escape(bytes([x])) if k else b"." for x, k in p)
    return len(re.findall(b"(?=" + rx + b")", TEXT, re.S)) == 1


def end(a): return ENDS.get(a) or next(i.address + i.size for i in md.disasm(M[a:a + 400], a) if i.mnemonic in ("ret", "jmp"))


entries = []
def add(name, rva, kind, off, find): entries.append((name, rva, kind, off, find))
def hexed(p): return "".join(f"{x:02X}" if k else "??" for x, k in p)
def code(name, rva): add(name, rva, "CODE", 0, hexed(pattern(rva, end(rva))))
def table(name, rva):
    col = struct.unpack_from("<Q", M, rva - 8)[0] - struct.unpack_from("<Q", raw, nt + 48)[0]
    _, off, _, td = struct.unpack_from("<4I", M, col)
    add(name, rva, "TABLE", off, M[td + 16:M.index(0, td + 16)].decode())
def data(name, rva, inside):
    """An address, taken from an instruction of the function `inside` that uses it."""
    start = max(e for e in ENDS if e <= inside)
    for i in md.disasm(M[start:ENDS[start]], start):
        if i.address >= inside and any(o.type == 3 and o.mem.base == 41 for o in i.operands) and i.address + i.size + i.disp == rva and not i.imm_size:
            for a in (i.address, start):
                try: p = pattern(a, ENDS[start], want=i.address)
                except AssertionError: continue
                add(name, rva, "DATA", i.address - a + i.disp_offset, hexed(p)); return
    raise AssertionError(name)
def check(name, start, stop=0): add(name, 0, "CHECK", 0, hexed(pattern(start, stop or ENDS[start], 1 << 30)))


add("NONE", 0, "CHECK", 0, "")
for n, a in dict(PAGE_VT=0x97D5F0, PROC_VT=0x965968, SELECT_VT=0x972B90, SPEED_VT=0x96C418, FRAME_VT=0x9272F8,
                 TENKEY_VT=0x929938, WINDOW_VT=0x927610, PRACTICE_VT=0x959000).items(): table(n, a)
for n, a in dict(SL_DRAW=0x219520, CAST=0x81F800, GET=0x61C7F0, GET_GAUGE=0x61C570, SET_PHONES=0x2A16D0, ARS_OK=0x60E350,
                 SCRIT=0x1B6000, SET_SCRIT=0x1B6080, SCORE=0x1B6110, BEST=0x2AD210, AVG=0x231130, SAVE_LANE=0x61CE70,
                 PLAYER_ID=0x682870, CARD_IN=0x2013A0, PRESS=0x594860, SONG=0x6158C0, SONG_OK=0x615E80, WHEEL_AT=0x2A8440,
                 C_GAUGE=0x593F90, C_ARRANGE=0x593F10, C_ELPOS=0x593B60, C_ELSTYLE=0x593C90, C_ELMS=0x593BF0, C_BG=0x594210,
                 C_LINE=0x593DE0, C_CHAL=0x5940A0, C_TARGET=0x594170, C_BEST=0x5943C0, C_SCORE=0x594260, C_VALK=0x5942F0, C_VOICE=0x594270,
                 C_AVG=0x594430, C_ELCOLOR=0x5944C0, C_RANK=0x594500).items(): code(n, a)
for n, a in dict(PROC_UPDATE=0x58A650, SELECT_UPDATE=0x66BD40, SPEED_UPDATE=0x49DFF0, ASK=0x20E3C0, PRACTICE_UPDATE=0x3B4D80).items(): code(n, a)   # what the hooks replace
data("PARAMS", 0xBFC118, 0x61D030)
data("SESSION", 0xBFC138, 0x507E40)
data("BASE_TI", 0xBB6D50, 0x507E40)
data("SESS_TI", 0xBCAFA8, 0x507E40)
data("PLAYER", 0xBFC130, 0x57E340)
data("MODE", 0xBFC4D4, 0xF68EA)
data("PHONES", 0x12D1FA0, 0x2314ED)
check("page layout", 0x5884C0)              # sliders, switches and preview in the settings page
check("page options", 0x232C90)             # option numbers and what their values mean
check("lane speed", 0x235570)               # slider layout
check("preview", 0x2355E0)
check("finder start", 0x53A7E0, 0x53A87D)    # the finder needs the settings tab
check("tab closing", 0x232B72, 0x232BAD)     # what closing that tab clears
check("sound range", 0x583740)
check("visual range", 0x583510)
check("song speed", 0x49E0AA, 0x49E18F)     # the page's place in the sub screen
check("gauge", 0x61C570)                    # the session's fields, one function each
check("arrange", 0x593EA0)
check("early/late", 0x593AF0)
check("lines", 0x593CE0)
check("ars", 0x594B70)
check("keypad", 0x29FFA1, 0x29FFD3)
check("song request", 0x5322E7, 0x53236F)   # the wheel in music select

with open(os.path.join(HERE, "places.h"), "w", newline="\n") as f:
    f.write("/* Written by make_places.py. */\nenum { " + ", ".join("P_" + n for n, _, k, *_ in entries if k != "CHECK" or n == "NONE")
            + ",\n       PLACES = " + str(len(entries)) + " };\n")
    f.write("static const struct { const char *name; DWORD rva; int kind, off; const char *find; } PLACE[PLACES] = {\n")
    for n, r, k, o, p in entries: f.write(f'    {{"{n}", 0x{r:X}, {k}, {o}, "{p}"}},\n')
    f.write("};\n")
print(len(entries), "places,", sum(len(e[4]) for e in entries) // 2, "bytes of pattern")
