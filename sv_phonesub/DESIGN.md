# sv_phonesub: phone as NABLA's settings sub screen

Approved 2026-12-28. Started as settings only; the keypad and song finder came later.

## Intent
Change game settings from an Android phone with native controls, without the
sub screen overlay covering the only monitor, and without mirroring video.

## Goals
- Landscape Android app: lane speed, judgment timing, gauge, note arrangement,
  early/late display, background brightness, headphone volume.
- Shows the game's current values and follows changes made in game.
- `sv_phonesub.dll` is delivered in `dll output`; the user installs it.

## Not in scope
Chart viewer, appeal cards, drawing the sub screen in the
main window (the plan in the nabla-subscreen repo).

## Must never happen
- Editing game files. The mod only changes memory while the game runs.
- Guessing on an unknown game build: it logs one line and does nothing.
- Touching game objects from the network thread.

## Approaches considered
1. **Use the game's own settings objects (chosen).** Exact values, two-way.
   Addresses are in `places.h`; on an unknown build they are searched for (SONG_FINDER.md).
2. Send fake touches to the hidden sub screen. Less reverse engineering, but
   blind: the phone cannot know the current values.
3. Stream the sub screen as video. Rejected by the user (mirroring).

## How it works
- Mod: replaces one entry in the sub screen process's function table (per-frame
  update). The network thread only leaves a request; the game thread applies it.
- Connection: HTTP + JSON on port 5730. Only private LAN addresses are answered,
  so the mod is not reachable through a VPN or the internet. Over the network every
  request needs an 8-digit code, generated on first run. Through the USB cable
  (127.0.0.1) none is needed, but `X-Code` must be present and `Host` must be ours,
  which keeps web pages open on the PC out.
- My call: HTTP, because a phone browser can then test the mod before the
  Android app exists.

## Verified facts, soundvoltex.dll 2026122101
Timestamp `0x6B2265BA`, SizeOfImage `0x13B7000`. All from static reading.

| RVA / offset | what |
|---|---|
| `0x965968` | `CSubmoniProcess` vtable; slot 2 (`0x58a650`) is the per-frame update |
| process `+0x100` | pointer to the settings page |
| `0x97d5f0` | `CSubmoniSettingPage` vtable; slot 1 get lane speed, slot 2 set (clamps, then notifies) |
| page `+0xa660 / +0xa664 / +0xa668` | lane speed min / max / value. Speed x100, 100 to 1000 |
| page `+0xa3c0`, `+0xa4c8` | judge sound and judge draw sliders, same layout (`+0x90` min, `+0x94` max, `+0x98` value) |
| `0x61c7f0` | `get(category, id)` for saved options; the page refreshes toggles from it |

Lane speed confirmed by the user in the running game, in menus and during a song.

The other settings: addresses are in `sv_phonesub.c`, next to the code using them.

## When changes are allowed
- Offset finder (lane preview): `Game::GamePreview` (`0x959000`, slot 1), owned by music select and
  skill level select, runs the same lane speed updater as a song. The mod notes when the updater
  runs inside it and counts that as the select screen, so nothing locks there.
- Lane speed, headphone volume: any time the settings page exists.
- S-Critical, note arrangement, lane preview: music select only.
- Gauge type, ARS: not during a song.
- The game runs the offset finder only while its own settings tab is open (page `+0xBEF8`,
  checked every frame at `0x53A864`). When the tablet starts it, the mod holds that flag until
  the finder is off or music select is gone (`hold()`). Page `+0xB998` tells if the tab is really open.
- Everything else: any time the player's data is loaded. It used to need a recognised
  screen, which locked it on other select screens.
- During a song the game re-reads lane speed and both timings. It reads
  the early/late style and ms display when a song starts, so those affect the next song.

## Keypad
- Sets "pressed just now" (`+0xA8`, 0x210 apart) on the sub screen's own keypad for one
  frame per tap, after `CSubmoniProcess` updates. Object: process `+0xE8`, `+0x30`.
- Keys are never logged.

## Connection
- One thread per connection, at most 32. Browsers keep spare idle connections open; with a
  single thread each one stalled the tablet for a second, and three made the page give up.

## Phone page
Copies the subscreen's settings page. `make_art.py` reads the artwork and exact
positions from `data/graphics/ver07/submonitor*.ifs` (read only) and writes
`bg.webp`, `art.webp` and the sprite table in `page.html`; all three are built
into the DLL. The images belong to the game: do not publish them or the DLL.

Own background: a picture or MP4 picked on the phone, kept in the phone's browser
database and never sent to the PC. `ui.webp` is the see-through version of the
page, used only then. Pictures are shrunk first. A video that keeps dropping
frames is paused.

Weak phones: redraw only on change, one request at a time, at most 30 updates a
second while dragging, nothing while the page is hidden.

Left out: the other tabs and the cabinet lighting page.

## Order
1. Lane speed proof: done, confirmed in game.
2. All settings on the subscreen page, same layout: built and tested outside the
   game; in-game check pending.
3. Android app (needs Java and the Android SDK; ask first).

Android app (`android/`): a full-screen WebView of the same page at a made-up fixed
address; the app finds the PC (USB `adb reverse`, set up by `connect_tablet.bat`, last address, then the 254 neighbours)
and passes requests on. Build: `python build_apk.py ../../android-tools`. Keep
`signing.keystore` private and safe: updates need the same key.
