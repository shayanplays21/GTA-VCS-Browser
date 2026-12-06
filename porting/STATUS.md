# Porting status

## Compiled and wired

- [x] Static PWA shell and local ISO 9660 / SYSTEM.CNF / USA v1.00 executable verification.
- [x] Emscripten WebGL 2 toolchain baseline with pthreads, Asyncify, SIMD128, OffscreenCanvas, WORKERFS and IDBFS.
- [x] Upstream SDL3 platform library compiles with the browser window/context adaptation.
- [x] WebGL 2 RHI backend compiles, including textures, buffers, samplers, pipelines, render passes, copies/resolves/readback, drawing, presentation and ImGui OpenGL.
- [x] Non-dual-source upstream HLSL variants convert to GLSL ES 3.00 headers and the upstream renderer compiles against them.
- [x] Upstream PS2 runtime core compiles for WebAssembly SIMD128.
- [x] Worker loader wires OffscreenCanvas, lazy WORKERFS ISO access, IDBFS save mounting and an IDBFS flush on normal launcher exit.
- [x] Main-thread keyboard and on-screen touch keys are bridged into the SDL worker input snapshot; a stop request exits the main loop and flushes IDBFS before notifying the page.
- [x] Local private build script generates game-specific code from the user's own ISO and builds the WebAssembly launcher. (The script is not yet validated end-to-end against a real ISO.)

## Still unverified / incomplete

- [ ] Full `ps2EntryRunner` build and link with private generated EE/VU1 game code.
- [ ] Real browser boot and title-screen rendering.
- [ ] Browser event loop, resize, keyboard/gamepad/touch input, audio, frame pacing and shutdown behavior.
- [ ] Exact dual-source blending: browsers without the extension currently use an approximate source-alpha fallback.
- [ ] Runtime testing of WORKERFS reads, IDBFS saves and persistence across reloads.
- [ ] Gameplay verification: world rendering, cutscenes, sound, missions and save/load.

## Important boundaries

- This project targets the actual native static recompilation, not a PS2 emulator.
- The CI generated-code sentinel is empty. CI can compile host/runtime components but cannot prove game boot.
- The supported game executable and generated C++ are private user inputs. No ISO, ELF, BIOS, extracted assets, generated code or game-specific WebAssembly runtime is included or should be committed.
- GitHub Pages deploys the PWA shell only. The game-specific runtime is generated locally and remains on a host the user controls.

## Browser hosting notes

- The PWA service worker adds COOP `same-origin` and COEP `require-corp` headers to navigation responses so the app can establish cross-origin isolation for pthreads.
- The runtime executes in a dedicated worker with an OffscreenCanvas; the game thread uses pthreads inside that worker.
- Large ISO images are mounted through WORKERFS for lazy reads rather than copied into one giant WebAssembly allocation.
- iOS Safari support is not verified; desktop browser boot and rendering come first.

See [the Emscripten port notes](emscripten/README.md) for the build and remaining work.
