# Porting status

This document tracks the native-to-browser engineering work. It is deliberately explicit about what is and is not implemented.

## Verified upstream constraints

- Upstream is a native C++ recompilation, not a browser emulator.
- The launcher expects a local filesystem path to a compatible user-provided game image.
- The current platform layer uses SDL3 and Dear ImGui.
- Existing renderer backends are native (D3D11, Vulkan, and Metal); browser support needs a new backend or a compatible translation path.
- The renderer's shader pipeline currently emits native-target shader formats. Browser shader compilation and resource management need separate treatment.

## Browser port work

- [ ] Audit upstream build options and isolate game-core sources from native host code.
- [ ] Add an Emscripten toolchain configuration and a minimal WASM smoke target.
- [ ] Port platform services: window/surface lifecycle, input, timing, filesystem, audio, and threading.
- [ ] Select and implement graphics path: WebGPU preferred; assess WebGL2 feasibility against renderer requirements.
- [ ] Adapt shader compilation and runtime shader loading for browser APIs.
- [ ] Implement local game-image import and persistent browser storage without transmitting game data.
- [ ] Add browser save persistence and download/export.
- [ ] Add keyboard/gamepad mappings and responsive touch controls.
- [ ] Test desktop Chromium, Firefox/Safari where feasible, Android Chrome, and iOS Safari.

## Important compatibility risks

- WebGPU availability varies by browser/device; a WebGL2 fallback may be necessary but may not support every renderer feature.
- Emscripten pthreads require cross-origin isolation headers, which GitHub Pages cannot configure with arbitrary response headers. Avoid assuming shared-memory builds will work on GitHub Pages without a hosting workaround.
- Large game images need quota-aware storage and streaming; loading an entire image into JS memory is not a safe default on mobile.
- iOS Safari has tighter memory and backgrounding constraints than desktop browsers.

## Current implementation

Only the static PWA shell in `web/` exists. It does not parse the selected game image, load WASM, emulate hardware, or run the game.