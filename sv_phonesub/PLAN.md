# sv_phonesub lane speed proof: implementation plan

**Goal:** change NABLA's lane speed from a phone browser on the same Wi-Fi.
**Architecture:** one C file. A game-thread hook applies requests and publishes
state; a low-priority network thread serves HTTP.
**Tech stack:** C, Zig 0.17.1, Win32, Winsock. Test: Python ctypes.
**Spec:** `DESIGN.md`

## Constraints
- Only `0x6B2265BA` / `0x13B7000` is supported; anything else logs and stops.
- No game file is written. Everything lives in `dll output`.
- Network thread never dereferences game objects.

## Interfaces
- `GET /` test page (no code needed; contains no game data)
- `GET /state` -> `{"run":pid,"ready":bool,"open":bool,"menu":bool,"song":bool,"keys":bool,"v":{"<key>":[value,min,max],...}}`
- `POST /set?k=<key>&v=N` -> 200 with state, 400 bad key or number, 409 not allowed now
- `POST /key?k=0..10 or 12` presses a keypad key (10 is 00, 12 is correct)
- Header `X-Code: <8 digits>` on both API calls, else 403 (any value through USB)
- `sv_phonesub.ini` next to the DLL: `port=5730`, `code=<generated>`

## Tasks
- [x] **1. Test** `test_sv_phonesub.py`: maps the real `soundvoltex.dll` without
  running it, so the game's own setter code is exercised in the test process.
  Asserts: hook lands in slot 2; original still called; 650 applies; 5000 clamps
  to 1000; 1 clamps to 100.
- [x] **2. DLL** `sv_phonesub.c`, built to `dll output\sv_phonesub.dll`.
- [x] **3. User check in game**: lane speed works.
- [x] **4. Remaining settings**, `page.html` (built into the DLL).
- [x] **4b. Real subscreen layout** and its remaining settings (`make_art.py`).
- [x] **4c. Keypad**, one thread per connection, settings open on every screen.
- [ ] **5. User check in game** of the remaining settings and the keypad.
- [x] **6. Song finder** and search by code pattern: see SONG_FINDER.md. Jump confirmed in the real game on 2026-12-28.

## Review focus (each has an assertion in the test)
- Game not on a screen with settings, or frozen: 409, never a queued change.
- Settings page missing or a different object: `ready` is false, no write.
- Wrong or missing code: 403 and no change.
- Garbage, negative or huge numbers: 400.
- Different game version: no port opened, one log line.
