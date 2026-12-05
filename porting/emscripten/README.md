# Emscripten port work

This directory is the start of the **native recompilation** browser port. It is not a playable build yet.

## Build target and constraints

- Source of truth: [gothamor/gta-vcs-recomp](https://github.com/gothamor/gta-vcs-recomp).
- Browser compiler: Emscripten / Clang, C++20.
- First graphics target: WebGL 2. The existing D3D11, Vulkan and Metal backends cannot run in a browser.
- First threading target: single-threaded. GitHub Pages cannot set arbitrary COOP/COEP headers, so a pthread/SharedArrayBuffer build cannot be assumed to work there.
- Game data remains user-supplied. The upstream recompiler expects the user's own USA PS2 executable to generate the EE C++ and VU1 code. Never commit those generated files, an ISO, an ELF, BIOS files, or extracted assets.

## What the upstream source actually needs

The upstream root build adds `src/platform`, `src/rhi`, and `src/render` only when generated game code exists. The current platform implementation is SDL3 + Dear ImGui. The current RHI selects D3D11, Vulkan, Metal, or Null; there is no WebGL backend. The renderer's shader build currently emits DXBC, SPIR-V, or MSL, so WebGL needs a GLSL ES shader path as well.

A correct browser port therefore needs all of the following before it can boot the game:

1. Make the SDL3 platform implementation Emscripten-safe (browser event loop, keyboard/gamepad/touch input, WebAudio output, no desktop window-placement or Vulkan surface assumptions).
2. Implement a real WebGL 2 RHI for every operation in `src/rhi/rhi.h`: textures, buffers, samplers, pipelines, render passes, copies, readback, swap/present, and ImGui rendering.
3. Add HLSL-to-GLSL-ES shader translation and compile-time shader headers for every shader in `src/render/shaders/shaders.txt`.
4. Run the Emscripten module in a dedicated worker with an OffscreenCanvas. The selected File is transferred to that worker and mounted through WORKERFS (lazy reads, no full ISO copy); save data is mounted through IDBFS. Do not copy a multi-gigabyte ISO into a single JS buffer.
5. Replace desktop frame pacing and shutdown assumptions with Emscripten's main-loop model.
6. Build with a user-provided generated-code directory, then test boot, world rendering, movies, audio, input, missions, and save/load in a real browser.

## Toolchain

`wasm-toolchain.cmake` sets the initial single-threaded WebGL 2 compilation flags. It is intentionally not wired into the upstream runtime yet: doing so without the WebGL RHI and shader path would produce a non-rendering or non-linking executable, not a playable game.

## Current milestone

- [x] Emscripten CI installs the SDK, compiles a `preserve_none` PS2 guest-ABI probe, and configures the upstream project with the browser toolchain. This proves only that the compiler accepts the guest calling-convention attribute and that the no-generated-code CMake configuration succeeds; it does not compile the runtime.
- [x] Identify upstream host/RHI boundaries and native-only assumptions.
- [x] Compile the patched upstream SDL3 platform library to WebAssembly in CI (this is a host-library compile only, not a game/runtime build).
- [x] Add an Emscripten toolchain baseline (WebGL 2, growable memory, no pthreads).
- [x] Add the initial Emscripten SDL3 platform patch: WebGL2 window flags/context ownership, browser window handle, and Vulkan-only API guards. CI applies the patch to a clean upstream checkout and successfully compiles `vcs_platform` with Emscripten.
- [ ] Finish browser frame scheduling, browser input/audio behavior, and lifecycle handling.
- [x] Compile the non-dual-source upstream HLSL shader set to GLSL ES 3.00 in CI, including a WebGL-specific four-texel replacement for the GS `Texture2D.Gather` fast path (which requires ESSL 3.10).
- [ ] Add WebGL 2 RHI and complete dual-source blending fallback.
- [x] Add a worker-side runtime loader that mounts the selected ISO with WORKERFS and mounts save data with IDBFS; the upstream launcher patch flushes IDBFS before normal exit. This loader is prepared but not yet connected to a built game runtime.
- [ ] Build with privately generated VCS code and reach gameplay.
