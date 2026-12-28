# nabla-subscreen

Use an Android tablet or phone as the sub screen of SOUND VOLTEX **NABLA** on PC, without
mirroring video. A small mod runs inside the game and the tablet talks to it directly, so the
controls are native and always show the game's real values.

- **Settings**, laid out like the real sub screen: lane speed, judgment timing, gauge, note
  arrangement, early/late, volume and more. Most of them also work during a song.
- **Keypad**
- **Song finder**: search by title, artist or reading, then tap a song to jump to it.
  Unreleased songs stay hidden until their release date.
- **Your own background**, a picture or an MP4.

The mod changes memory only, never game files. If it does not recognise the game version and cannot
find everything it needs, it writes one line to its log and does nothing.

**This repo contains no game files.** The page uses artwork from the game, so you build the mod
yourself from your own copy. Do not share the built DLL, the `.webp` files or `preview.html`.

## Build the mod

Needs Windows, Python 3 with Pillow (`pip install pillow`) and [Zig](https://ziglang.org/download/) 0.17.1.

1. Clone this repo **into your game folder**, so that `data`, `modules` and `nabla-subscreen` are side by side.
2. In `nabla-subscreen\sv_phonesub`:

```
python make_art.py
zig cc -std=c23 -target x86_64-windows-gnu -shared -O2 -s -Wno-date-time -o ../sv_phonesub.dll sv_phonesub.c -lws2_32
```

3. Optional, checks the DLL without starting the game: `python test_sv_phonesub.py`

## Use it

1. Copy `sv_phonesub.dll` into the game's `modules` folder and add `-k sv_phonesub.dll` to spice2x.
2. Install `nabla-subscreen.apk` on the tablet.
3. Connect the two:
   - **USB cable**, no code needed: turn on USB debugging on the tablet, unpack Google's
     [platform-tools](https://developer.android.com/tools/releases/platform-tools) to
     `android-tools\pt\platform-tools` here, and keep `connect_tablet.bat` open while you play.
   - **Wi-Fi**: type the 8-digit code from `sv_phonesub.ini`, which appears next to the DLL after the first run.
     A browser on `http://<PC address>:5730` works too.

The app only shows the page the mod sends, so updating the mod does not need a new app.

To build the app yourself: `python sv_phonesub/android/build_apk.py <folder with JDK 17, Android build-tools and platform>`.
This makes your own signing key, so uninstall the other app first.

## Layout

| path | what |
|---|---|
| `sv_phonesub/` | the mod, its page, build scripts and test |
| `sv_phonesub/DESIGN.md`, `SONG_FINDER.md` | how it works, and what was found in the game |
| `sv_phonesub/android/` | the Android app |
| `PROJECT.md`, `tools/` | earlier research for drawing the sub screen inside the main window (not built) |

Related: [ooznon/60fps-novsync](https://github.com/ooznon/60fps-novsync)
