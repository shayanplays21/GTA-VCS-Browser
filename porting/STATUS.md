# Porting status

## What works in this repository

- [x] Static PWA frontend deployed through GitHub Pages.
- [x] Local ISO 9660 inspection for a user-selected file.
- [x] Checks the PS2 SYSTEM.CNF boot executable and supported USA v1.00 ELF SHA-1.
- [x] Provides a link to TabStationToo as a separate experimental browser PS2 emulator.

## What does not work yet

- [ ] The gothamor/gta-vcs-recomp runtime does not compile to WebAssembly here.
- [ ] No VCS game code is executed by this site.
- [ ] No browser graphics, sound, game input, or save integration exists for the native recompilation.
- [ ] GTA VCS compatibility has not been verified in the external TabStationToo emulator.

## Upstream constraints

The upstream repository is a native C++ recompilation, not a browser emulator. Its current host platform uses SDL3 and Dear ImGui, and its rendering backends are native D3D11, Vulkan, and Metal. A browser build needs a new platform layer and browser graphics backend, plus shader pipeline and audio/input/storage adaptations.

The native build also expects generated C++ from the player's own supported game executable; generated game code and copyrighted game data are not included here.

## Browser hosting risks

- Emscripten pthreads require cross-origin isolation headers. GitHub Pages cannot configure arbitrary response headers, so a threaded browser build may need a different host or a compatible service-worker strategy.
- Large disc images must be streamed or stored with quota-aware browser APIs; copying a multi-gigabyte ISO into JavaScript memory is unsafe.
- iOS Safari has tighter memory and backgrounding constraints. The external TabStationToo project currently documents desktop browsers and says phones are not supported.

## External test route

[TabStationToo](https://tabstationtoo.github.io/TabStationToo/) is a separate PCSX2-to-WebAssembly project. It requires a user-provided PS2 BIOS and disc image. It documents several tested games, but does not list GTA Vice City Stories among its tested titles. Treat VCS support as unverified.