# GTA VCS Browser

A browser-port development project based on [gta-vcs-recomp](https://github.com/gothamor/gta-vcs-recomp).

**Status: early development scaffold — not playable yet.** The upstream project is a native C++ recompilation. A browser build requires porting its platform layer and renderer to browser-compatible APIs; simply compiling the existing desktop target to WebAssembly is not sufficient.

## Goals

- Run in current desktop and mobile browsers without a native install.
- Host the web client on GitHub Pages.
- Support keyboard, gamepad, and touch input.
- Let each player provide their own legally obtained compatible game image locally; game data is not included or hosted here.
- Keep upstream source attribution and changes isolated from the original repository.

## Planned architecture

1. **Core:** adapt the recompiled game core for Emscripten/WebAssembly.
2. **Platform:** replace native window, filesystem, input, and audio assumptions with browser integrations.
3. **Graphics:** implement a browser graphics backend (prefer WebGPU with a WebGL2 fallback if feasible).
4. **Storage:** import user-provided game data into browser-managed storage (IndexedDB/OPFS where supported).
5. **Frontend:** responsive PWA shell, input mapping, save management, and loading/error reporting.

## Repository layout

- `web/` — static PWA frontend served by GitHub Pages.
- `porting/` — design notes and compatibility checklist for the native-to-web work.
- `.github/workflows/pages.yml` — deploys the static frontend to GitHub Pages.

The frontend scaffold is not an emulator and does not yet execute the game.

## Local preview

From the repository root, run a local static server, for example:

```bash
python -m http.server 8000 --directory web
```

Then open http://localhost:8000.

## Build status

The Emscripten game target is **not implemented** yet. The upstream build currently depends on native platform and graphics backends. See [porting/STATUS.md](porting/STATUS.md) before attempting a build.

## Legal

This repository does not contain the game executable, ISO, assets, or copyrighted game data. Users must supply their own legally obtained copy. This project is an independent technical effort and is not affiliated with or endorsed by Rockstar Games or Take-Two Interactive.