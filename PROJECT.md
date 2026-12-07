# nabla-subscreen — sub screen inside the main window (planned, RE in progress)

Goal: make SOUND VOLTEX **NABLA** (`soundvoltex.dll`, KFC builds, running under
spice2x) render its **sub screen inside the single main game window**, the way
konasute (`sv6c.exe`, standalone) does — no second window, no moveable spice
overlay.

Status: **reverse engineering done enough to start the mod; no DLL written yet.**
Everything known and planned is in this file. Companion project (finished):
[`ooznon/60fps-novsync`](https://github.com/ooznon/60fps-novsync) — vsync-latency
removal + 60fps cap, injected alongside this mod.

---

## 1. Behavior to reproduce

| | konasute (reference) | NABLA (target) |
|---|---|---|
| window | **one window** — sub content composited into it | main window + second swapchain/window ` - Sub Screen`; under spice fullscreen that fails → `FakeIDirect3DSwapChain9::Present` → moveable overlay window |
| main RT | `CreateTexture(1080×1920)` → `CreateRenderTarget(1080×1920, A8R8G8B8, Lockable)` | `CreateRenderTarget(1080×1920, X8R8G8B8)` |
| sub RT | `CreateTexture(1920×1080, RENDERTARGET)` → `GetSurfaceLevel(0)` → surface at struct+`0x90` | `CreateAdditionalSwapChain` / `GetSwapChain(1)` → sub backbuffer |
| sub present | **none** — no 2nd swapchain, no `StretchRect` in `0x3a0000–0x3b2000`; drawn into the main RT (likely a textured quad via BM2D) | `Present` on the sub swapchain (this is what lands in the overlay) |
| window size | unknown — lives in `libsettings.dll` (`DisplayResolutionX/Y`) | main window **768×1360** portrait, design RT 1080×1920 |

User-confirmed: konasute shows sub content *inside the konasute window* ("there
is no additional windows outside konasute"); konasute runs standalone, NABLA runs
under spice2x (`-k` DLL injection).

Sub-screen design resolution is **1920×1080 landscape**: NABLA ships
`data\graphics\submonitor_bg\subbg_0001..0840.png`, all 840 files 1920×1080.

## 2. konasute findings (`sv6c.exe`, imagebase 0x140000000)

Target: `D:\Ladder\konasute\game\game\modules\sv6c.exe` (16,338,056 B;
backup `sv6c.exe.bak_pre_install`).

D3D init (function around `0x3a5c00`):

| RVA | what |
|---|---|
| `0x3a5c38` / `0x3a5c71` | `CreateDevice`; main `D3DPRESENT_PARAMETERS` at `[rbp-0x10]` — **not yet read** (gives konasute's window/backbuffer size) |
| `0x3a5d80` | `CreateTexture(1080×1920)` main |
| `0x3a5e0e` | `CreateRenderTarget(1080×1920, A8R8G8B8, Lockable)` main |
| `0x3a5e47` | `CreateDepthStencilSurface(1080×1920, D24S8)` main; failure → non-sub error entry `0x3a61aa` |
| `0x3a5ee4` | `CreateTexture(1920×1080, RENDERTARGET)` sub |
| `0x3a5f0x` | `GetSurfaceLevel(0)` → surface stored at struct+`0x90` |
| `0x3a5f4a` | `CreateDepthStencilSurface(1920×1080, D24S8)` sub; failure → `(Sub.)` error entry `0x3a617a` (jumps from `0x3a5f56`, `0x3a5f61`) |

Sub rendering: function profiled **`BM2D RenderSub`** (string ref `0x3a8e7a`)
does `SetRenderTarget(0, [rsi+0x90])` at `0x3a8eb5` + `SetDepthStencilSurface([rsi+0x98])`.
→ konasute renders sub content into an offscreen RT and composites it in-window;
the exact composite (probably a BM2D textured quad) is **not yet pinned down**.

RTTI (in-window sub-monitor UI, no second window): `CSubMonitorProcess`,
`SubMonitorViewer`, `SubMonitorButton`, `CSubMonitorSettingPageImpl`,
`PseudoSubMonitorTouchGenerator`. konasute has **zero**
`SubScreen`/`SUB_SCREEN`/`ENABLE_SUB`/`Sub Screen` strings — it never creates a
sub window.

## 3. NABLA findings (`soundvoltex.dll`)

Targets: `C:\Users\ooz\Downloads\soundvoltex.dll` (KFC-2026102700) and
`D:\Ladder\KFC-2026071400 (1)\SOUND VOLTEX NABLA\soundvoltex.dll`.

Init / sub path:

| RVA | what |
|---|---|
| `0x5b264e` / `0x5b268f` | `CreateRenderTarget(1080×1920, X8R8G8B8)` main → `[rsi+0xA8]`, `[rsi+0xB0]` |
| `0x5b26dd` | `CreateDepthStencilSurface(1080×1920, D24S8)` main → `[rsi+0xB8]` |
| `0x5b275d` | sub swapchain acquisition: `GetSwapChain(1)` (if `r12b`, `edx=[r14+1]`) **else** `CreateAdditionalSwapChain(&params=[rsp+0x60]+0x40)`; null → error entry `0x5b2794` |
| `0x5b2794` | `FAILED TO GetSwapChain/CreateAdditionalSwapChain (Sub).` |
| after | `GetBackBuffer` (vtable `0x28`) → `[rsi+0x98]`, `SetRenderTarget(0, subBB)` `0x5b27d2`, `Clear` (`0x158`), render, `Present` on sub swapchain |

The sub `D3DPRESENT_PARAMETERS` at `[rsp+0x60]+0x40` are **not yet read** — that
gives NABLA's sub surface size (expected 1920×1080).

String table (RVA in `soundvoltex.dll`):

| RVA | string |
|---|---|
| `0x954e17` | `SOUND VOLTEX ` + ` - Main Screen` (window title) |
| `0x954e37` | ` - Sub Screen` (window title) |
| `0x954e48` | `NumberOfAdaptersInGroup=%d` |
| `0x954e68` | `Device does not support multi-head mode.` |
| `0x954b18` | `env/ENABLE_SUB_SCREEN_VSYNC` |
| `0x954c90` | `FAILED TO CreateRenderTarget/CreateDepthStencilSurface (Sub.` |
| `0x954d18` | `FAILED TO GetBackBuffer (Sub).` |
| `0x954fc0` | `BM2D RenderSub` |
| — | `Main display not supported TARGET FRAMERATE.`, `InitD3D`, `Create D3D failed` |

NABLA has **no** `CSubMonitorProcess`/`SubMonitorViewer` RTTI — unlike konasute,
its sub screen is a second swapchain/window (multi-head), not an in-window UI.

Runtime evidence (spice2x log): frame path is
`WrappedIDirect3DDevice9::BeginScene/EndScene` → `WrappedIDirect3DSwapChain9::Present`
(main) + `FakeIDirect3DSwapChain9::Present` (sub) — **never**
`WrappedIDirect3DDevice9::Present`. The game flips frames through
`IDirect3DSwapChain9::Present`; sub swapchain creation fails under spice
fullscreen (`hr=0x8876086c` D3DERR_INVALIDCALL) and spice's fake chain renders
the overlay window. spice2x wraps the whole D3D9 chain (hooks
`Direct3DCreate9Ex`, `CreateDeviceEx`, device + swapchain vtables), so mod hooks
insert *in the chain*: each saves the previous slot holder and calls it.

Also: spice patch manager auto-applies `Disable Subscreen in Valkyrie mode = ON`
(from `patches/KFC-6adae954_7c5308.json`) in Valkyrie mode — sub screen dead
until that patch is off (separate issue, unrelated to this mod).

## 4. D3D9 vtable slots (byte offsets; idx = slot number)

Calibrated via Itanium pointer-to-member (`tools/idxtest.cpp`, verified
Present=17 / EndScene=42 / CreateQuery=118).

Device (`IDirect3DDevice9`):

| method | idx | off |
|---|---|---|
| `CreateAdditionalSwapChain` | 13 | `0x68` |
| `GetSwapChain` | 14 | `0x70` |
| `Present` | 17 | `0x88` |
| `GetBackBuffer` | 18 | `0x90` |
| `CreateRenderTarget` | 28 | `0xE0` |
| `CreateDepthStencilSurface` | 29 | `0xE8` |
| `StretchRect` | 34 | `0x110` |
| `SetRenderTarget` | 37 | `0x128` |
| `SetDepthStencilSurface` | 39 | `0x138` |
| `Clear` | 43 | `0x158` |
| `SetTexture` | 65 | `0x208` |
| `DrawPrimitive` | 81 | `0x288` |

`IDirect3D9::CreateDevice` = `0x80`; `IDirect3D9Ex::CreateDeviceEx` = idx 20.

Swapchain (`IDirect3DSwapChain9`): `Present` `0x18` (idx 3), `GetDevice` `0x20`,
`GetBackBuffer` `0x28`, `GetDisplayMode` `0x30`, `GetLastPresentCount` `0x38`,
`GetPresentStats` `0x40`, `GetContainer` `0x48`.

## 5. Mod plan — `sv_subscreen.dll` (separate DLL, next to `sv_novsync.dll`)

Inject both with spice2x: `-k sv_novsync.dll -k sv_subscreen.dll`.

1. Hook `IDirect3DDevice9::GetSwapChain` (`0x70`) **and**
   `CreateAdditionalSwapChain` (`0x68`) on the real device (chain under spice's
   wrappers, same pattern as `sv_novsync.c`): for sub index **1**, return our own
   **fake swapchain** backed by a real offscreen surface (size taken from the
   `CreateAdditionalSwapChain` params, else main backbuffer size).
2. Fake swapchain:
   - `GetBackBuffer` → our offscreen surface (game renders sub content into it,
     exactly as today);
   - `Present` → `StretchRect` our surface into the **main backbuffer** at a
     fixed rect, return `S_OK` **without chaining to spice** — that kills the
     overlay window.
3. Reuse the `sv_novsync.c` skeleton (DllMain worker thread, waits for
   `soundvoltex.dll`, appends `sv_subscreen.log` next to the DLL — one line per
   run so a version mismatch is visible).

Open design decision — **placement rect**: where should the 1920×1080 sub content
sit inside NABLA's 768×1360 main window? Options: (a) letterbox band top/bottom,
(b) background behind the play field, (c) scaled to fill, (d) enlarge the window.
Not decided yet — ask before implementing step 2.

## 6. Next steps (in order)

1. Read konasute's main `D3DPRESENT_PARAMETERS` at `[rbp-0x10]` before
   `CreateDevice` `0x3a5c38`/`0x3a5c71` → konasute's window/backbuffer size
   (tells us how play field + sub share one window there).
2. Read NABLA's sub `D3DPRESENT_PARAMETERS` at `[rsp+0x60]+0x40` → sub surface
   size.
3. Ask the user for the placement rect (§5).
4. Pin down konasute's composite (BM2D quad?) — optional, only if the simple
   `StretchRect` in NABLA looks wrong.
5. Write `sv_subscreen.c` per §5, build, test with both DLLs injected.

## 7. Tooling (`tools/`, Python + `pefile` + `capstone`)

| script | use |
|---|---|
| `refs.py <exe> <string-or-0xhex> [ctx]` | find RIP-relative `lea` refs to a string, disasm around each |
| `d3dcalls.py <exe> <disp-hex> <lo-rva> <hi-rva> [ctx]` | find D3D device-method call sites by vtable disp in an RVA range |
| `rangdis.py <exe> <lo-rva> <hi-rva>` | disassemble an RVA range |
| `jumpto.py <exe> <target-rva-hex>` | jumps/calls targeting an RVA |
| `idxtest.cpp` | print vtable indices of COM methods (compile with any C++ compiler + d3d9.h) |

Known-bad tools (not included, do not rebuild): `d3dscan.py` (D3D vtable
scanner — false positives, do not trust); `wintrace.py` (CreateWindowEx tracer —
returns zero on `sv6c.exe` because imports are resolved dynamically).

sv6c.exe notes: dynamic import resolution blocks IAT tracing; runtime log is 0
bytes — use string refs / structural analysis. Sections are scrambled: `.00cfg`
= real `.text`, `.xtls` = strings; `file_off = rva - 0xA00` for `.text`.

## 8. Build & environment

- Zig 0.17.1 (winget): `zig cc -target x86_64-windows-gnu -shared -Os -o sv_subscreen.dll sv_subscreen.c`
- Python 3.15 + `pefile` + `capstone` for tools/tests.
- Test pattern from `60fps-novsync/test.py`: stand-in game DLL + real D3D9Ex
  device, assert hook behavior; port it for the sub swapchain fake.
- Git identity for these repos: `ooznon` /
  `206604014+ooznon@users.noreply.github.com`; credentials via
  `git credential fill` (token never printed); repos private by default;
  `gh` CLI not installed — repo creation via GitHub REST API with the stored
  token.

## 9. Risks / unknowns

- konasute's composite path is still inferred (no `StretchRect`, no 2nd
  swapchain → BM2D quad). If NABLA's content needs the same trick, re-check.
- Placement rect undecided (§5).
- spice2x wraps every D3D9 object — hooks must chain in order or spice's
  overlay/wrapping breaks; `sv_novsync.c` is the reference for doing this right.
- If NABLA ever presents the sub via device `Present` instead of the swapchain,
  the fake swapchain hook never fires (same failure mode as the novsync cap —
  watch `sv_subscreen.log`).
- Game updates can move every RVA here; nothing is signature-scanned yet, so
  expect to re-derive on a new KFC build.
