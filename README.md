# GTA VCS Browser

A browser-facing experiment around [gta-vcs-recomp](https://github.com/gothamor/gta-vcs-recomp).

## Try playing in a browser now (separate emulator)

The site links to [TabStationToo](https://tabstationtoo.github.io/TabStationToo/), an independent PCSX2-to-WebAssembly browser project. It can boot user-supplied PS2 disc images in desktop browsers. You must supply your own legally obtained game image and a BIOS dumped from your own PS2.

**GTA Vice City Stories has not been verified in TabStationToo.** The link is an experimental way to try browser PS2 emulation, not a claim that VCS is confirmed playable there. TabStationToo currently documents desktop Chrome/Edge/Firefox use and says phones are not supported yet. See its [upstream README](https://github.com/TabStationToo/TabStationToo) for requirements and controls.

## Status of this repository's own recompilation port

**The gothamor/gta-vcs-recomp code is not playable in this browser project yet.** Its current build is a native C++ application with native host graphics/audio backends. A real browser port still needs an Emscripten-compatible core build, browser platform services, graphics, audio, input, and persistent storage.

The page includes a local-only verifier for the supported USA PS2 ISO. It checks ISO structure, the SYSTEM.CNF boot ID, and the executable SHA-1. It does not upload the image and does not execute the game.

## Goals

- Keep the web client on GitHub Pages.
- Support keyboard, gamepad, and touch input in a future native-recomp browser build.
- Let players provide their own compatible game image locally; no game data is included or hosted.
- Keep upstream source attribution and changes isolated from the original repository.

## Repository layout

- web/ — static PWA frontend served by GitHub Pages.
- porting/ — design notes and compatibility checklist for native-to-web work.
- .github/workflows/pages.yml — deploys the static frontend to GitHub Pages.

## Local preview

From the repository root:

    python -m http.server 8000 --directory web

Then open http://localhost:8000.

## Legal

This repository does not contain the game executable, ISO, BIOS, assets, or copyrighted game data. Users must supply their own legally obtained game and BIOS files where required. This is an independent technical effort and is not affiliated with or endorsed by Rockstar Games, Take-Two Interactive, or Sony.