# nabla-subscreen

Render SOUND VOLTEX **NABLA**'s sub screen **inside the main game window** —
the way konasute does — instead of spice2x's moveable overlay window.

**Status: reverse engineering done, mod not yet written.** Everything known and
planned lives in **[PROJECT.md](PROJECT.md)**: konasute vs NABLA architecture
comparison, all RVAs and string offsets, D3D9 vtable slots, the `sv_subscreen.dll`
hook plan, open questions, and the RE tooling.

Companion project (finished): [ooznon/60fps-novsync](https://github.com/ooznon/60fps-novsync)
— removes the vsync frame of latency and caps NABLA at 60fps. Both DLLs are
meant to be injected together:

```
spice64.exe -k sv_novsync.dll -k sv_subscreen.dll ...
```

## Layout

| path | what |
|---|---|
| `PROJECT.md` | the whole project: findings, plan, open questions |
| `tools/` | PE RE helpers (string refs, D3D call sites, disasm, jumps) — see PROJECT.md §7 |
