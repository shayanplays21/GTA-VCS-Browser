# Emscripten browser port

This is a port of the **native GTA Vice City Stories recompilation** in [gothamor/gta-vcs-recomp](https://github.com/gothamor/gta-vcs-recomp). It is not a PS2 emulator. The source work is in progress and has not yet produced a verified playable browser build.

## Target architecture

- Compiler: Emscripten / Clang, C++20, WebAssembly SIMD128.
- Graphics: WebGL 2 / OpenGL ES 3.00. D3D11, Vulkan and Metal are disabled for the browser target.
- Main runtime: a dedicated Web Worker with an OffscreenCanvas. The native recomp's game thread uses Emscripten pthreads inside that worker.
- Isolation: the PWA service worker adds COOP `same-origin` and COEP `require-corp` headers to navigations. The runtime checks `crossOriginIsolated` before launching.
- Disc I/O: the selected local ISO is transferred to the runtime worker and mounted with Emscripten WORKERFS for lazy reads. It is not copied into one large WebAssembly buffer.
- Saves: IDBFS is mounted at `/userdata`; the patched launcher flushes it before a normal exit.
- Game data: generated EE/VU1 C++ is private and must be created locally from the user's own supported USA PS2 executable. Never commit or distribute generated code, an ISO, ELF, BIOS files, extracted assets, or the resulting game-specific runtime.

## Implemented and compiled in CI

1. **SDL3 platform bring-up.** Emscripten WebGL2 window/context flags and browser-specific native-window handling are patched into the upstream SDL3 platform layer. Vulkan-only window APIs are guarded. The platform library compiles; browser event forwarding, touch input, audio behavior and full frame lifecycle still need real-browser testing.
2. **WebGL 2 RHI.** An initial backend implements textures (including multisample renderbuffers), buffers, samplers, pipelines, render passes, framebuffer copies/resolves/readback, drawing, presentation and the Dear ImGui OpenGL backend. It compiles in CI. Runtime validation and edge cases remain.
3. **GLSL ES shaders.** The upstream non-dual-source HLSL variants are compiled and converted to GLSL ES 3.00 in CI, then emitted as C++ headers for the renderer. The GS texture-gather path is lowered to four texel fetches; Vulkan demote instructions are lowered to fragment discard. When dual-source blending is unavailable, the current WebGL path uses a source-alpha fallback, which is approximate and not yet pixel-accurate.
4. **WebAssembly runtime core.** The upstream PS2 runtime core compiles with SIMD128 and a WebAssembly floating-point-control fallback. This does not yet include the private generated game code or prove the launcher can boot.
5. **Browser storage and worker loader.** `runtime-worker.js` mounts the selected File with WORKERFS and save storage with IDBFS. `runtime-loader.js` transfers the canvas to OffscreenCanvas and starts the worker. The launch UI only enables itself when a local `web/runtime/vcs.js` and `vcs.wasm` build exists.

## Local private build

Install and activate Emscripten, then run from the repository root on Windows:

```powershell
python porting/emscripten/build_browser.py "D:\Games\Grand Theft Auto - Vice City Stories (USA).iso"
```

The script clones the upstream source to the ignored `upstream/gta-vcs-recomp` directory, applies the browser patches, runs the upstream native recompiler on the user's ISO, configures the Emscripten build, and writes the private `vcs.js` / `vcs.wasm` output to ignored `web/runtime/`.

Serve the `web` directory locally:

```powershell
python -m http.server 8000 --directory web
```

Open `http://localhost:8000`, select the same ISO, and launch when the runtime is detected. The local build script has not yet been tested end-to-end with a real user ISO; expect further fixes during bring-up.

The runtime output and generated code are ignored by Git and must remain private. GitHub Pages deploys the frontend shell only.

## Remaining work

- Verify browser event handling, keyboard/gamepad/touch input, audio, frame pacing, resizing and shutdown on desktop browsers.
- Fix any compile or link errors in the full `ps2EntryRunner` target when built with private generated code.
- Test the complete worker + OffscreenCanvas + WORKERFS + IDBFS boot path.
- Verify title screen, world rendering, cutscenes, sound, gameplay, missions and save/load in a real browser.
- Improve or replace the approximate dual-source blend fallback.

## Files

- `wasm-toolchain.cmake` — WebGL2, pthread, Asyncify, WorkerFS/IDBFS and OffscreenCanvas link configuration.
- `apply_browser_platform.py` — applies the browser-specific changes to a clean upstream checkout.
- `convert_spirv_to_glsl_es.py` — converts upstream HLSL to GLSL ES 3.00 headers.
- `upstream/rhi_webgl.cpp` — WebGL 2 RHI implementation copied into upstream during patch application.
- `build_browser.py` — local private runtime build script.
- `web/runtime-loader.js` and `web/runtime-worker.js` — browser runtime worker and storage bootstrap.
