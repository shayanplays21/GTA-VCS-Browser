# GTA VCS Recomp — Browser Port

A browser port effort for the actual [gothamor/gta-vcs-recomp](https://github.com/gothamor/gta-vcs-recomp) native static recompilation. The intended runtime is the recompilation's generated C++ game code compiled to WebAssembly—not PCSX2, Play!, or another emulator.

## Current state

**Not playable yet.** This repository currently has the PWA shell, local ISO preflight, an Emscripten toolchain baseline, and an automated configure check against the upstream source. It does not yet contain the browser platform implementation, WebGL 2 RHI, GLSL ES shader pipeline, browser ISO streaming, or IndexedDB save integration.

See [porting/emscripten/README.md](porting/emscripten/README.md) for the source-level work list and [porting/STATUS.md](porting/STATUS.md) for the current checklist.

## Build prerequisites and game data

The upstream recompilation generates C++ from the user's own supported PS2 executable. That generated code is not committed or distributed here. The eventual browser build must be generated locally from the user's own legally obtained game files.

This repository does not contain a game ISO, ELF, BIOS, generated game code, extracted assets, or copyrighted game data.

## Repository layout

- `web/` — GitHub Pages PWA frontend.
- `porting/emscripten/` — Emscripten toolchain baseline and port notes.
- `.github/workflows/wasm-port-check.yml` — configures the upstream source with the Emscripten toolchain as a bring-up check.
- `.github/workflows/pages.yml` — deploys the frontend.

## Legal

Independent community project; not affiliated with Rockstar Games, Take-Two Interactive, or Sony.
