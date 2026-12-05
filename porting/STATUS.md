# Porting status

## What works in this repository

- [x] Static PWA frontend deployed through GitHub Pages.
- [x] Local ISO 9660 inspection for a user-selected file.
- [x] Checks the PS2 SYSTEM.CNF boot executable and supported USA v1.00 ELF SHA-1.
- [x] Emscripten / WebGL 2 toolchain baseline added under `porting/emscripten/`.
- [x] Upstream platform, RHI, renderer, and generated-code build boundaries inspected.
- [x] Initial Emscripten SDL3 platform adaptation applied and `vcs_platform` library compiled successfully in CI.

## What does not work yet

- [ ] The gothamor/gta-vcs-recomp runtime does not compile to a playable WebAssembly build here.
- [ ] No VCS game code is executed by this site.
- [ ] Browser platform work is partial: SDL3 window/context adaptation compiles, but browser frame scheduling, input, audio, and lifecycle are not yet verified.
- [ ] No WebGL 2 RHI exists yet. The non-dual-source shader conversion path is being validated, with the ESSL 3.10 texture-gather operation lowered to four texel fetches for WebGL 2.
- [ ] Browser ISO streaming and persistent save integration are not implemented.
- [ ] GTA VCS compatibility has not been verified in the external TabStationToo emulator.

## Upstream constraints

The upstream root CMake project enables the host platform, RHI, and renderer only when generated game code exists. The platform is SDL3 + Dear ImGui. The RHI has D3D11, Vulkan, Metal, and Null backends; none is a browser graphics backend. The shader pipeline emits DXBC, SPIR-V, and MSL, not GLSL ES.

The native build expects generated C++ from the player's own supported game executable. Generated game code and copyrighted game data are not included here.

## Browser hosting constraints

- The runtime needs pthreads. The PWA service worker adds COOP/COEP headers to navigations so GitHub Pages can use cross-origin isolation; this still needs browser verification.
- WebGL 2 is the initial browser graphics target; a real RHI backend must be implemented, not just toggled in CMake.
- Large disc images must be streamed or stored with quota-aware browser APIs.
- iOS Safari has tighter memory and backgrounding constraints; mobile support comes after desktop browser boot and rendering are stable.

See [the Emscripten port notes](emscripten/README.md) for the concrete source-level work remaining.
