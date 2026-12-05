# GTA VCS Recomp — Browser Port

A browser port effort for the actual [gothamor/gta-vcs-recomp](https://github.com/gothamor/gta-vcs-recomp) native static recompilation. The intended runtime is the recompilation's generated C++ game code compiled to WebAssembly—not PCSX2, Play!, or another emulator.

## Current state

**Not yet verified playable.** CI now compiles the Emscripten SDL3 platform, the WebGL 2 RHI and ImGui OpenGL backend, the upstream renderer with generated GLSL ES 3.00 shader headers, and the upstream PS2 runtime core with WebAssembly SIMD128. A worker-based lazy ISO loader and IndexedDB save path are also in the source.

The actual game launcher still needs to be built with the user's private generated game code, then boot-tested in a real browser. The local build script below has not yet been end-to-end tested against a user's ISO.

## Build your private browser runtime (Windows)

Requirements:
- Windows 10/11 with Visual Studio C++ tools and **C++ Clang tools for Windows**.
- Python 3 and Git.
- Emscripten SDK installed and activated in the terminal (\`EMSDK\` must be set). The upstream toolchain prepares its CMake and Ninja dependencies.

From the repository root, in an Emscripten-enabled terminal:

\`\`\`powershell
python porting/emscripten/build_browser.py "D:\\Games\\Grand Theft Auto - Vice City Stories (USA).iso"
\`\`\`

The script clones the upstream recompilation into \`upstream/gta-vcs-recomp\`, generates C++ from the supported game executable, configures the WebAssembly/WebGL 2 build, and writes the private runtime to \`web/runtime/\`.

Then serve the \`web\` folder locally:

\`\`\`powershell
python -m http.server 8000 --directory web
\`\`\`

Open [http://localhost:8000](http://localhost:8000), select the same ISO, and use the launch control once the runtime build is present. The service worker establishes the cross-origin isolation needed for pthreads.

## Private game files

The ISO, extracted ELF, generated C++, and \`web/runtime/\` WebAssembly output are not included in this repository. The upstream project expects users to generate game code from their own supported executable. These files are ignored by Git and must not be committed or published. GitHub Pages deploys the PWA shell only; the private game runtime must remain on a host you control.

See [porting/emscripten/README.md](porting/emscripten/README.md) for the architecture and [porting/STATUS.md](porting/STATUS.md) for the remaining bring-up work.

## Repository layout

- \`web/\` — GitHub Pages PWA shell and browser worker loader.
- \`porting/emscripten/\` — Emscripten toolchain, upstream patcher, shader converter, and local build script.
- \`.github/workflows/browser-platform-smoke.yml\` — compiles the browser platform, WebGL RHI, renderer, and PS2 runtime core.
- \`.github/workflows/pages.yml\` — deploys the frontend shell.

## Legal

Independent community project; not affiliated with Rockstar Games, Take-Two Interactive, or Sony.
