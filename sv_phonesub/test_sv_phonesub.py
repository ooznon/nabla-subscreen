"""Checks sv_phonesub.dll outside the game. Run: python test_sv_phonesub.py

Maps the real soundvoltex.dll read-only-on-disk (DONT_RESOLVE_DLL_REFERENCES: none
of its startup code runs), stubs a few functions in this process's memory copy, and
drives the hook by hand. The game's own setters and getters run for real.
"""
import ctypes as C, os, re, shutil, subprocess, sys, tempfile, time, urllib.error, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
DLL = os.environ.get("PHONESUB_DLL") or os.path.join(HERE, "..", "sv_phonesub.dll")
GAME = os.path.join(HERE, "..", "..", "modules", "soundvoltex.dll")
PROC_VT, PROC_UPDATE, PAGE_VT, SLIDER_DRAW = 0x965968, 0x58A650, 0x97D5F0, 0x219520
SELECT_VT, SELECT_UPDATE = 0x972B90, 0x66BD40       # music select scene
SONG_VT, SONG_UPDATE = 0x96C418, 0x49DFF0           # lane speed updater, exists only during a song
PHONES_APPLY = 0x2A1450
PRACTICE_VT, PRACTICE_UPDATE = 0x959000, 0x3B4D80    # offset finder on music select; runs the lane speed updater
ASK_VT, SONG, SONG_OK, WHEEL_AT = 0x927610, 0x6158C0, 0x615E80, 0x2A8440   # music select asking for a song
RETURN_1, RETURN_0 = (0x2013A0, 0x60A0A0), (0x60E410, 0x66D6F0)   # card in, item owned; special mode, sound effect
VOICE = (0x3376E0, 0x50B860)                                      # mute / unmute the announcer
CODE = "12345678"

k = C.WinDLL("kernel32", use_last_error=True)
k.LoadLibraryExW.restype = C.c_void_p
k.LoadLibraryExW.argtypes = [C.c_wchar_p, C.c_void_p, C.c_uint32]
k.VirtualProtect.argtypes = [C.c_void_p, C.c_size_t, C.c_uint32, C.POINTER(C.c_uint32)]


def u64(a): return C.c_uint64.from_address(a)
def i32(a): return C.c_int32.from_address(a)


def setup(port):
    d = tempfile.mkdtemp(prefix="phonesub_")
    shutil.copy(DLL, os.path.join(d, "sv_phonesub.dll"))
    with open(os.path.join(d, "sv_phonesub.ini"), "w") as f:
        f.write(f"[phonesub]\nport={port}\ncode={CODE}\n")
    return d


def log(d):
    p = os.path.join(d, "sv_phonesub.log")
    return open(p).read() if os.path.exists(p) else ""


def wait(fn, what, t=8):
    end = time.time() + t
    while time.time() < end:
        if fn(): return
        time.sleep(0.02)
    raise AssertionError("timed out: " + what)


def http(port, path, method="GET", code=CODE, host=None, raw=False):
    r = urllib.request.Request(f"http://127.0.0.1:{port}{path}", method=method,
                               headers={**({"X-Code": code} if code is not None else {}), **({"Host": host} if host else {})})
    try:
        with urllib.request.urlopen(r, timeout=5) as x: return x.read() if raw else (x.status, x.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


def poke(addr, data):
    old = C.c_uint32()
    assert k.VirtualProtect(addr, len(data), 0x40, C.byref(old))
    C.memmove(addr, data, len(data))


def supported(port, searched=False):
    import json
    base = k.LoadLibraryExW(os.path.abspath(GAME), None, 1)
    assert base, C.get_last_error()
    nt = base + i32(base + 60).value
    if searched:                                                  # pretend to be a build it has never seen
        poke(nt + 8, b"\1\2\3\4")
    d = setup(port)
    assert k.LoadLibraryExW(os.path.join(d, "sv_phonesub.dll"), None, 0), C.get_last_error()
    t = time.time(); wait(lambda: "hooks installed" in log(d) or "doing nothing" in log(d), "mod started", 30)
    assert ("found everything" if searched else "version ok") in log(d), log(d)
    if searched: print(f"  found everything by pattern in {time.time() - t:.1f} s")
    counter = C.c_uint64(0)
    # per-frame originals -> "count the call and return"
    for rva in (PROC_UPDATE, SELECT_UPDATE, SONG_UPDATE):
        poke(base + rva, b"\x48\xb8" + C.addressof(counter).to_bytes(8, "little") + b"\x48\xff\x00\xc3")
    for rva in (SLIDER_DRAW, PHONES_APPLY, 0x682870, 0xBD150) + VOICE: poke(base + rva, b"\xc3")
    # sub rsp,28h / mov rax,&slot / call [rax] / add rsp,28h / ret, like the real one
    poke(base + PRACTICE_UPDATE, b"\x48\x83\xEC\x28\x48\xB8" + (base + SONG_VT + 8).to_bytes(8, "little") + b"\xFF\x10\x48\x83\xC4\x28\xC3")
    poke(base + SONG, bytes.fromhex("31c081f9e703000074034889c8c3"))          # song 999 does not exist
    poke(base + SONG_OK, bytes.fromhex("81f9e60300000f95c0c3"))              # song 998 is locked
    poke(base + WHEEL_AT, bytes.fromhex("8b028901c3"))                       # the test keeps the song number there
    for rva in RETURN_1: poke(base + rva, b"\xb0\x01\xc3")
    for rva in RETURN_0: poke(base + rva, b"\x31\xc0\xc3")

    # Stand-ins for the game's data objects, with the game's own type info, so its real
    # lookup, getter and setter functions run against them.
    params, sess, player, node, card, head = (C.create_string_buffer(n) for n in (0x400, 0x400, 0x400, 0x2000, 0x2000, 0x100))
    A = C.addressof
    u64(A(params)).value, u64(A(sess)).value = base + 0x9465D0, base + 0x9467F0
    u64(A(params) + 8).value = A(head)
    for n, key in ((node, 1), (card, 3)):                      # a two-node std::map: option records 1 and 3
        i32(A(n) + 0x20).value, i32(A(n) + 0x24).value = 2, key
        for off in (0, 8, 16): u64(A(n) + off).value = A(head)
    for off, n in ((0, node), (8, node), (16, card)): u64(A(head) + off).value = A(n)
    u64(A(node) + 16).value, u64(A(card) + 8).value = A(card), A(node)
    head[0x19] = b"\x01"
    u64(A(player)).value = base + 0x946768                       # CPlayerInfoGameData
    i32(A(player) + 0x138).value, i32(A(player) + 0xCC).value = 9, 1
    u64(base + 0xBFC118).value, u64(base + 0xBFC138).value, u64(base + 0xBFC130).value = A(params), A(sess), A(player)
    i32(base + 0xBFC4D0).value, i32(base + 0xBFC4D4).value = 1, 2       # a normal game mode
    C.c_uint8.from_address(base + 0xBFC49B).value = 1                    # ARS offered
    saved = lambda i, cat=1: C.CFUNCTYPE(C.c_int, C.c_int, C.c_int)(base + 0x61C7F0)(cat, i)
    C.CFUNCTYPE(None, C.c_int, C.c_int, C.c_int)(base + 0x61C870)(1, 0x40, 2)   # S-Critical on: Maxxive and EX score need it
    i32(base + 0x12D1F90).value, i32(base + 0x12D1FA0).value = 1, 5     # headphone volume, initialised

    slot = base + PROC_VT + 16
    assert u64(slot).value != base + PROC_UPDATE

    page, proc = C.create_string_buffer(0xC208), C.create_string_buffer(0x400)
    P, R = A(page), A(proc)
    u64(P).value = base + PAGE_VT
    i32(P + 0xA660).value, i32(P + 0xA664).value, i32(P + 0xA668).value = 100, 1000, 500
    for s in (0xA3C0, 0xA4C8): i32(P + s + 0x90).value, i32(P + s + 0x94).value = -16, 16
    u64(R + 0x100).value = P
    # The two "fine range" switches keep the game's own change callbacks: {function table, page}.
    cbs = [(C.c_uint64 * 8)(base + vt, P) for vt in (0x97D008, 0x97D158)]
    for sw, cb in zip((0xAA10, 0xA708), cbs): u64(P + sw + 0x2D0).value = A(cb)
    call = lambda at: C.CFUNCTYPE(None, C.c_void_p)(u64(at).value)(R)
    frame = lambda: call(slot)
    select = lambda: call(base + SELECT_VT + 16)
    song = lambda: call(base + SONG_VT + 8)
    practice = lambda: call(base + PRACTICE_VT + 8)
    def tick(): select(); frame()
    lane = lambda: i32(P + 0xA668).value
    def settle(step=tick):                                       # frames until the glide has ended
        seen = [lane()]
        for _ in range(150): step(); seen.append(lane()); time.sleep(0.004)
        return seen
    state = lambda: json.loads(http(port, "/state")[1])
    val = lambda key: state()["v"][key][0]
    put = lambda key, v, **kw: http(port, f"/set?k={key}&v={v}", "POST", **kw)[0]

    def up():
        try: return http(port, "/state")[0] == 200
        except OSError: return False
    wait(up, "server up")

    assert not state()["ready"]
    assert put("lane", 650) == 409                               # no frames yet
    tick(); assert counter.value == 2                            # both originals still run
    assert lane() == 500, "refused request must not be queued"
    s = state(); assert s["ready"] and s["menu"] and s["v"]["lane"] == [500, 100, 1000], s

    for sent, want in ((650, 650), (5000, 1000), (1, 100)):
        tick(); assert put("lane", sent) == 200
        assert lane() != want                                    # only the game thread applies it
        tick(); assert val("lane") == want                       # the phone sees where it is going
        settle(); assert lane() == want and val("lane") == want
    i32(P + 0xA668).value = 720; tick(); assert val("lane") == 720       # changed in game

    # A jump becomes many small steps in one direction, and arrives
    assert put("lane", 320) == 200
    seen = settle(); steps = [a - b for a, b in zip(seen, seen[1:])]
    assert seen[-1] == 320 and min(steps) >= 0 and max(steps) < 200 and len(set(seen)) > 15, seen
    # A tap: there in one frame. Sliding on from there glides again.
    for v in (900, 150, 320):
        assert put("lane", f"{v}&now") == 200; tick(); assert lane() == v
    assert put("lane", 900) == 200; tick(); assert lane() < 900; settle(); assert lane() == 900
    assert put("lane", 700) == 200; tick(); assert put("lane", "320&now") == 200; tick(); assert lane() == 320
    settle(); assert lane() == 320
    for bad in ("300&no", "300&now1", "300&now&now", "&now"): assert put("lane", bad) == 400, bad
    assert put("sound", "3&now") == 400
    # Uneven requests, as from a tablet: the speed keeps moving between them
    moved = 0
    for n in range(12):
        assert put("lane", 320 + 20 * n) == 200
        for _ in range(8): was = lane(); tick(); moved += lane() != was; time.sleep(0.004)
    print("  frames that moved during a drag:", moved, "of 96"); assert moved > 60
    settle(); assert lane() == 540
    # Changing it in the game during a glide wins
    put("lane", 900); tick(); time.sleep(0.01); tick(); i32(P + 0xA668).value = 450
    settle(); assert lane() == 450
    # Saving during a glide saves the speed asked for
    put("lane", 700); put("fix", 1); tick(); assert lane() == 700 == saved(2, 3)
    put("fix", 0); tick()

    # every value of every setting lands in the field the game itself reads
    P_byte = lambda off: C.c_uint8.from_address(P + off).value
    fields = {
        "gauge": (range(3), lambda: i32(A(sess) + 0x10).value),
        "arrange": (range(5), lambda: i32(A(sess) + 0x18).value),
        "elpos": (range(5), lambda: i32(A(sess) + 0x1C).value),
        "elstyle": (range(3), lambda: saved(0x38)),
        "elms": (range(4), lambda: saved(0x39)),
        "bg": (range(3), lambda: saved(0x51)),
        "phones": (range(1, 11), lambda: i32(base + 0x12D1FA0).value),
        "sound": ((-16, -3, 0, 16), lambda: i32(P + 0xA3C0 + 0x98).value),
        "draw": ((-16, 7, 0, 16), lambda: i32(P + 0xA4C8 + 0x98).value),
        "linel": (range(4), lambda: i32(A(sess) + 0x24).value),
        "liner": (range(4), lambda: i32(A(sess) + 0x28).value),
        "ars": (range(2), lambda: i32(A(sess) + 0x14).value),
        "chal": (range(4), lambda: {0: 0, 6: 1, 5: 2, 4: 3}[saved(0x35)]),
        "target": (range(5), lambda: saved(0x67)),
        "best": (range(3), lambda: {1: 0, 3: 1, 4: 2}[saved(0x74)]),
        "voice": (range(2), lambda: saved(0x43) - 1),
        "valk": (range(2), lambda: saved(0x41) - 1),
        "avg": (range(2), lambda: saved(0x73) - 1),
        "elcolor": (range(2), lambda: 2 - saved(0x4F)),
        "rank": (range(2), lambda: 2 - saved(0x55)),
        "score": (range(2), lambda: saved(0x56) - 1),
        "preview": (range(2), lambda: P_byte(0xBC20 + 0x210)),
        "soundms": (range(2), lambda: saved(9, 3)),
        "drawms": (range(2), lambda: saved(8, 3)),
        "scrit": (range(2), lambda: saved(0x40) - 1),            # last: turning it off turns others off
    }
    assert set(state()["v"]) == set(fields) | {"lane", "fix"}
    for key, (values, read) in fields.items():
        for v in reversed(list(values)):
            tick(); assert put(key, v) == 200, (key, v)
            tick(); assert read() == v and val(key) == v, (key, v, read(), val(key))
    before = {key: read() for key, (_, read) in fields.items()}
    for key, bad in (("gauge", 3), ("gauge", -1), ("arrange", 5), ("elpos", 5), ("elstyle", 3), ("elms", 4),
                     ("bg", 3), ("liner", 4), ("chal", 4), ("target", 5), ("best", 3), ("valk", 2), ("voice", 2), ("fix", 2), ("phones", 0), ("phones", 11), ("sound", 17), ("draw", -17)):
        tick(); assert put(key, bad) == 400, (key, bad)
        tick()
    assert before == {key: read() for key, (_, read) in fields.items()}

    # Saving the lane speed, and forgetting it again
    speed = lane()
    assert put("fix", 1) == 200; tick(); assert val("fix") == speed == saved(2, 3)
    tick(); assert put("fix", 0) == 200; tick(); assert val("fix") == 0 == saved(2, 3)
    # The fine range widens both sliders to 64 and back to 16
    for key, at in (("soundms", 0xA3C0), ("drawms", 0xA4C8)):
        for on, limit in ((1, 64), (0, 16)):
            tick(); assert put(key, on) == 200; tick(); assert state()["v"][key[:-2]][1:] == [-limit, limit], key
    # ARS not offered in this mode: shown as -1 and cannot be set
    i32(base + 0xBFC4D0).value = 3; tick(); assert val("ars") == -1 and put("ars", 1) == 200
    tick(); assert i32(A(sess) + 0x14).value == 0
    i32(base + 0xBFC4D0).value = 1; tick(); assert val("ars") == 0

    # Offset finder: it runs song code too, but nothing may lock, or it could not be left again.
    # With and without music select's own update running beside it (skill level select has it as well).
    for beside in (select, lambda: None):
        time.sleep(0.6)
        beside(); practice(); frame(); assert put("scrit", 1) == 200; beside(); practice(); frame(); assert val("scrit") == 1   # EX score needs it
        for key, (values, read) in fields.items():
            for v in reversed(list(values)):
                beside(); practice(); frame(); s = state(); assert s["menu"] and not s["song"], s
                assert put(key, v) == 200, key
                beside(); practice(); frame(); assert read() == v, key
    # The finder with the game's settings tab closed: the mod keeps the "tab is open" flag up while it is on.
    flags = lambda: (P_byte(0xBEF8), P_byte(0xBC70), P_byte(0xBC20 + 0x210))         # tab, button touchable, switch
    def flag(at, v): C.c_uint8.from_address(P + at).value = v
    practise = lambda: (select(), practice(), frame())
    flag(0xB998, 0); flag(0xBEF8, 0)
    practise(); assert put("preview", 1) == 200; practise(); assert flags() == (1, 0, 1)
    flag(0xBEF8, 0); flag(0xBC70, 1); practise(); assert flags() == (1, 0, 1)        # the tab closed once more
    assert put("preview", 0) == 200; practise(); assert flags() == (0, 0, 0)
    practise(); assert flags() == (0, 0, 0)
    assert put("preview", 1) == 200; practise(); flag(0xBC20 + 0x210, 0); practise(); assert flags() == (0, 0, 0)  # the game ended it
    flag(0xBC20 + 0x210, 1); practise(); assert flags() == (0, 0, 1); flag(0xBC20 + 0x210, 0)   # not started by the tablet: hands off
    assert put("preview", 1) == 200; practise(); flag(0xB998, 1); flag(0xBC70, 1)    # the player opens the tab meanwhile
    assert put("preview", 0) == 200; practise(); assert flags() == (1, 1, 0)
    flag(0xB998, 0); flag(0xBEF8, 0); assert put("preview", 1) == 200; practise(); assert flags()[0] == 1
    time.sleep(1.5); frame(); assert flags()[0] == 1                                   # a hiccup is not the end
    time.sleep(1.7); frame(); assert flags()[0] == 0                                   # music select is gone
    flag(0xBC20 + 0x210, 0); practise(); assert put("scrit", 1) == 200; practise()
    time.sleep(0.6)
    # During a song: everything except S-Critical, note arrangement, lane preview, gauge and ARS.
    tick(); assert put("scrit", 1) == 200; tick(); assert val("scrit") == 1   # EX score needs it
    time.sleep(0.6)
    song(); frame(); s = state(); assert s["ready"] and s["song"] and not s["menu"]
    locked = {"scrit", "arrange", "preview", "gauge", "ars"}
    for key, (values, read) in fields.items():
        was = read()
        for v in reversed(list(values)):
            song(); frame(); assert put(key, v) == (409 if key in locked else 200), key
            song(); frame(); assert read() == (was if key in locked else v), key
    song(); frame(); assert put("lane", 400) == 200
    settle(lambda: (song(), frame())); assert lane() == 400
    # Any other screen (other select screens, results): the same, whatever the mod makes of it.
    time.sleep(0.6); frame(); s = state(); assert s["ready"] and s["open"] and not s["song"] and not s["menu"]
    locked -= {"gauge", "ars"}
    for key, (values, read) in fields.items():
        was = read()
        for v in reversed(list(values)):
            frame(); assert put(key, v) == (409 if key in locked else 200), key
            frame(); assert read() == (was if key in locked else v), key

    # Browsers open spare connections and leave them idle: they must not hold anything up.
    import socket
    idle = [socket.create_connection(("127.0.0.1", port)) for _ in range(6)]
    t = time.time(); frame(); assert put("lane", 400) == 200; t = time.time() - t
    print(f"  request with 6 idle connections open: {t * 1000:.0f} ms"); assert t < 0.5
    for x in idle: x.close()
    settle(frame)

    # Keypad: each tap reads as "pressed just now" for one frame, in order, with a free frame between.
    pad = C.create_string_buffer(0x2000); K = A(pad)
    tap = lambda n: http(port, f"/key?k={n}", "POST")[0]
    frame(); assert not state()["keys"] and tap(1) == 409
    u64(K).value, u64(K + 0x30).value, u64(R + 0xE8).value = base + 0x9272F8, base + 0x929938, K
    frame(); assert state()["keys"]
    down = lambda: [n for n in range(14) if i32(K + 0x30 + 0xA8 + n * 0x210).value]
    for n in (7, 7, 0, 10, 12): assert tap(n) == 200
    seen = []
    for _ in range(12): frame(); seen.append(down())
    assert seen == [[7], [], [7], [], [0], [], [10], [], [12], [], [], []], seen
    for bad in ("11", "13", "-1", "", "x", "1x", "99999999999"): assert tap(bad) == 400, bad
    assert http(port, "/key?k=1", "POST", code=None)[0] == 403 and http(port, "/key?k=1")[0] == 404
    assert [tap(1) for _ in range(17)] == [200] * 16 + [409]
    u64(R + 0xE8).value = 0; frame(); u64(R + 0xE8).value = K                 # the keypad went away: forget the taps
    for _ in range(4): frame(); assert not down()
    # Accepted on music select, but a song started before the next frame: dropped.
    time.sleep(0.6); tick(); assert state()["menu"]
    was = i32(A(sess) + 0x18).value
    assert put("arrange", 3) == 200 and was != 3
    song(); select(); frame(); assert i32(A(sess) + 0x18).value == was
    time.sleep(1.1); tick(); assert i32(A(sess) + 0x18).value == was, "late change must be dropped"

    # Jump to a song: music select is given the number until its wheel is there.
    scene, wheel, window = (C.create_string_buffer(0x400) for _ in range(3))
    u64(A(scene) + 0x1D0).value = A(wheel)
    def ask():
        out = (C.c_int32 * 4)()
        C.CFUNCTYPE(C.c_void_p, C.c_void_p, C.c_void_p)(u64(base + ASK_VT + 40).value)(A(window), A(out))
        return out[0] if out[1] & 0xFF else 0
    def pick(): C.CFUNCTYPE(None, C.c_void_p)(u64(base + SELECT_VT + 16).value)(A(scene)); frame()
    go = lambda n: http(port, f"/song?id={n}", "POST")[0]
    pick(); assert ask() == 0
    for mode, at in ((0x9D, 0x268), (0xA0, 0x268), (0x9C, 0x258), (0xA1, 0x258)):
        i32(A(wheel) + 0x314).value = mode
        i32(A(wheel) + 0x268).value = i32(A(wheel) + 0x258).value = 5
        assert go(1234) == 200 and state()["jump"] == 0
        pick(); assert ask() == ask() == 1234 and state()["jump"] == 0
        i32(A(wheel) + at).value = 1234
        pick(); assert ask() == 0 and state()["jump"] == 1, hex(mode)
    for n in (998, 999): assert go(n) == 200; pick(); assert ask() == 0 and state()["jump"] == 2, n
    assert go(77) == 200; pick(); time.sleep(1.6); pick(); assert ask() == 0 and state()["jump"] == 3    # music select is busy
    for bad in ("", "0", "-1", "x", "12x", "100000", "99999999999"): assert go(bad) == 400, bad
    time.sleep(0.6); frame(); assert go(5) == 409                             # not on music select
    pick()

    # Song list and jackets come from the game's folder
    # Songs stay out of it until their release date, also when that comes while the game is running.
    k.GetProcAddress.restype, k.GetProcAddress.argtypes = C.c_void_p, (C.c_void_p, C.c_char_p)
    k.GetModuleHandleW.restype = C.c_void_p
    clock = k.GetProcAddress(k.GetModuleHandleW("kernel32"), b"GetSystemTime")
    def songs(y, m, day):                                        # with the PC's clock on that day
        poke(clock, b"\x48\xB8" + b"".join(n.to_bytes(2, "little") for n in (y, m, 0, day)) + b"\x48\x89\x01\xC3")
        return [l.split("\t") for l in http(port, "/songs", raw=True).decode("cp932").splitlines()]
    for day in ((2026, 12, 23), (2026, 12, 28), (2027, 1, 6), (2027, 1, 7), (2027, 1, 12)):
        got, date = songs(*day), day[0] * 10000 + day[1] * 100 + day[2]
        assert max(int(l[7]) for l in got) <= date, day
        assert ("2439" in {l[0] for l in got}) == (date >= 20270107) and ("2490" in {l[0] for l in got}) == (date >= 20261224), day
        if os.environ.get("SONGS_OUT") and day == (2026, 12, 28): open(os.environ["SONGS_OUT"], "wb").write(http(port, "/songs", raw=True))
    lines = songs(2099, 1, 1)
    xml = open(os.path.join(HERE, "..", "..", "data", "others", "music_db.xml"), "rb").read().decode("cp932")
    blocks = re.findall(r'<music id="(\d+)">(.*?)</music>', xml, re.S)
    assert len(lines) == len(blocks) > 2000 and {len(l) for l in lines} == {16}
    for l, (n, b) in zip(lines, blocks):
        info = [re.search(rf"<{t}[^>]*>(.*?)</{t}>", b, re.S)[1] for t in ("title_name", "title_yomigana", "artist_name",
                "artist_yomigana", "ascii", "bpm_max", "distribution_date", "version", "inf_ver")]
        levels = [(re.search(rf"<{t}>.*?<difnum[^>]*>(\d+)", b, re.S) or ["", ""])[1] for t in ("novice", "advanced", "exhaust", "infinite", "maximum", "ultimate")]
        assert l == [n, *info, *levels], (l, info, levels)
    assert all(http(port, f"/jacket?id={n}", raw=True).startswith(b"\x89PNG") for n in (1, 358, 2495))
    # The jacket is the highest difficulty's. A few songs of every kind of set, compared with the files.
    music, kinds = os.path.join(HERE, "..", "..", "data", "music"), {}
    for folder in os.listdir(music):
        if not re.match(r"\d{4}_", folder): continue
        pics = sorted(p for p in os.listdir(os.path.join(music, folder)) if re.fullmatch(r"jk_\d{4}_\d_s\.png", p))
        kinds.setdefault(tuple(p[8] for p in pics), []).append((folder, pics))
    assert len(kinds) > 8
    for songs_ in kinds.values():
        for folder, pics in songs_[:5]:
            if not pics: assert http(port, f"/jacket?id={int(folder[:4])}")[0] == 404; continue
            assert http(port, f"/jacket?id={int(folder[:4])}", raw=True) == open(os.path.join(music, folder, pics[-1]), "rb").read(), folder
    for bad in ("99998", "0", "-1", "", "1x", "..", "1/../2", "*"): assert http(port, f"/jacket?id={bad}")[0] == 404, bad
    for path in ("/songs", "/jacket?id=1"): assert http(port, path, code=None)[0] == 403
    assert http(port, "/song?id=5", "POST", code=None)[0] == 403

    for bad in ("", "abc", "65x", "--5", "99999999999999999999"):
        tick(); assert put("lane", bad) == 400, bad
    for path in ("/set", "/set?k=nope&v=1", "/set?k=lane", "/set?k=lan&v=300", "/set?k=lanes&v=300"):
        tick(); assert http(port, path, "POST")[0] in (400, 404), path
    # Through the cable any X-Code will do. Without it, or under another Host (what a web page
    # could send), or from another device, the real code is needed.
    for h in (None, f"localhost:{port}"):
        for c in ("0", "", CODE): assert http(port, "/state", code=c, host=h)[0] == 200, (c, h)
    for c, h in ((None, None), ("0", "evil.example"), ("0", f"evil.example:{port}"), ("0", f"127.0.0.1:{port}9"),
                 ("", "x"), ("00000000", "x"), (CODE + "9", "x"), (CODE[:-1], "x")):
        tick(); assert put("lane", 300, code=c, host=h) == 403, (c, h)
        assert http(port, "/state", code=c, host=h)[0] == 403, (c, h)
    assert http(port, "/state", code=CODE, host="x")[0] == 200
    assert http(port, "/set?k=lane&v=300", "OPTIONS", code=None)[0] == 403    # a browser's cross-site question
    ips = [i for i in socket.gethostbyname_ex(socket.gethostname())[2] if i.startswith(("10.", "192.168."))]
    for ip in ips[:1]:                                           # arriving over the network, not the cable
        for c, want in (("0", 403), (CODE, 200)):
            q = urllib.request.Request(f"http://{ip}:{port}/state", headers={"X-Code": c, "Host": f"127.0.0.1:{port}"})
            try: got = urllib.request.urlopen(q, timeout=5).status
            except urllib.error.HTTPError as e: got = e.code
            assert got == want, (ip, c, got)
    print("  network address checked:", bool(ips))
    assert http(port, "/set?k=lane&v=300")[0] == 404              # GET must not change anything
    tick(); assert lane() == 400

    u64(base + 0xBFC138).value = 0; tick()                         # player data not there yet
    s = state(); assert not s["menu"] and not s["open"] and put("gauge", 1) == 409 and s["ready"]
    u64(base + 0xBFC138).value = A(sess)
    u64(base + 0xBFC130).value = 0; tick(); assert not state()["menu"]
    u64(base + 0xBFC130).value = A(player)
    u64(P).value = base + PAGE_VT + 8; tick(); assert not state()["ready"]  # wrong object
    u64(R + 0x100).value = 0; tick(); assert not state()["ready"]           # no page
    assert put("lane", 300) == 409
    u64(P).value = base + PAGE_VT; u64(R + 0x100).value = P
    tick(); assert state()["ready"]
    time.sleep(1.2); assert not state()["ready"], "frozen game must read as not ready"
    st, html = http(port, "/", code=None)
    assert st == 200 and html == open(os.path.join(HERE, "page.html"), encoding="utf-8").read()
    for name in ("bg.webp", "ui.webp", "find.webp", "findui.webp", "art.webp"):
        assert urllib.request.urlopen(f"http://127.0.0.1:{port}/{name}").read() == open(os.path.join(HERE, name), "rb").read()
    assert CODE not in html and CODE not in log(d)
    print("supported build: ok")


def searched(port): supported(port, True)


def damaged(port):
    """An unknown build in which one thing differs must be refused, whatever that thing is."""
    base = k.LoadLibraryExW(os.path.abspath(GAME), None, 1)
    poke(base + i32(base + 60).value + 8, b"\1\2\3\4")
    here = os.path.join(HERE, "places.h")
    # an offset inside the settings page, a class name, a data access, the wheel offset, a second copy of a pattern
    find = lambda name: re.findall("..", re.search(rf'"{name}", 0x[0-9A-F]+, \w+, \d+, "([0-9A-F?]+)"', open(here).read())[1])
    params = re.search(b"".join(b"." if x == "??" else re.escape(bytes.fromhex(x)) for x in find("PARAMS")), C.string_at(base + 0x1000, 0x8C9000), re.S)
    copy = bytes(int(x, 16) if x != "??" else 0 for x in find("PRESS"))
    for name, at, new in (("page layout", 0x588563 + 3, b"\x18"), ("PROC_VT", 0xBD06B0 + 22, b"X"), ("PARAMS", 0x1000 + params.start() + 1, b"\x90"),
                          ("song request", 0x532312 + 3, b"\xd8"), ("PRESS", 0x8C0000, copy)):
        old = C.string_at(base + at, len(new)); poke(base + at, new)
        d = setup(port)
        copy_name = os.path.join(d, name.split()[0] + ".dll"); os.rename(os.path.join(d, "sv_phonesub.dll"), copy_name)
        assert k.LoadLibraryExW(copy_name, None, 0)
        wait(lambda: "doing nothing" in log(d) or "installed" in log(d), "answer", 30)
        assert f'cannot find "{name}"' in log(d), (name, log(d))
        assert u64(base + PROC_VT + 16).value == base + PROC_UPDATE
        poke(base + at, old)
    print("damaged copies refused: ok")


def unsupported(port):
    d = setup(port)
    fake = os.path.join(d, "soundvoltex.dll")
    shutil.copy(DLL, fake)                                       # any DLL that is not this game build
    assert k.LoadLibraryExW(fake, None, 1)
    assert k.LoadLibraryExW(os.path.join(d, "sv_phonesub.dll"), None, 0)
    wait(lambda: "not supported" in log(d), "version refusal logged")
    time.sleep(0.5)
    try: http(port, "/state")
    except OSError: print("unsupported build: ok"); return
    raise AssertionError("server must not start on an unknown build")


def firstrun(port):
    d = tempfile.mkdtemp(prefix="phonesub_")
    shutil.copy(DLL, os.path.join(d, "sv_phonesub.dll"))
    ini = os.path.join(d, "sv_phonesub.ini")
    assert k.LoadLibraryExW(os.path.join(d, "sv_phonesub.dll"), None, 0)
    wait(lambda: os.path.exists(ini) and "code=" in open(ini).read(), "code generated")
    code = open(ini).read().split("code=")[1].split()[0]
    assert len(code) == 8 and code.isdigit(), code
    print("first run code: ok")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        globals()[sys.argv[1]](int(sys.argv[2])); sys.stdout.flush(); os._exit(0)
    runs = [subprocess.Popen([sys.executable, __file__, n, str(p)]) for n, p in
            (("supported", 45731), ("unsupported", 45732), ("firstrun", 45733), ("searched", 45734), ("damaged", 45735))]
    codes = [r.wait(60) for r in runs]
    print("ALL PASSED" if not any(codes) else f"FAILED {codes}")
    sys.exit(any(codes))
