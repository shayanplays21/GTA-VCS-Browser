#!/usr/bin/env python3
"""Build a private, locally hosted WebAssembly VCS runtime from the user's own USA PS2 ISO.

The generated game code and wasm output are intentionally ignored by Git. Do not publish them.
Run from any directory: python porting/emscripten/build_browser.py PATH_TO_VCS_ISO
"""
from pathlib import Path
import argparse
import os
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
UPSTREAM = ROOT / "upstream" / "gta-vcs-recomp"
EMSCRIPTEN_TOOLCHAIN = ROOT / "porting" / "emscripten" / "wasm-toolchain.cmake"
PATCH_SCRIPT = ROOT / "porting" / "emscripten" / "apply_browser_platform.py"
OUTPUT = ROOT / "web" / "runtime"
BUILD = UPSTREAM / "build" / "wasm-browser"

def run(command, *, cwd, env, label):
    print(f"\n=== {label} ===", flush=True)
    print(" ".join(str(part) for part in command), flush=True)
    subprocess.run([str(part) for part in command], cwd=str(cwd), env=env, check=True)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("iso", type=Path, help="your own GTA Vice City Stories USA v1.00 ISO")
    parser.add_argument("--skip-recompile", action="store_true",
                        help="reuse existing upstream/generated code instead of regenerating it")
    parser.add_argument("--verbose", action="store_true", help="show full native recompiler build output")
    args = parser.parse_args()

    iso = args.iso.expanduser().resolve()
    if not iso.is_file():
        parser.error(f"ISO file does not exist: {iso}")

    emsdk = os.environ.get("EMSDK")
    if not emsdk or not (Path(emsdk) / "upstream" / "emscripten").is_dir():
        parser.error("EMSDK is not set. Install and activate the Emscripten SDK, then run emsdk_env.bat first.")

    if not UPSTREAM.exists():
        UPSTREAM.parent.mkdir(parents=True, exist_ok=True)
        run(["git", "clone", "--depth", "1", "https://github.com/gothamor/gta-vcs-recomp.git", UPSTREAM],
            cwd=ROOT, env=os.environ.copy(), label="Clone upstream native recompilation source")
    if not (UPSTREAM / "tools" / "recompile.py").is_file():
        parser.error(f"Upstream checkout is incomplete: {UPSTREAM}")

    # Upstream's toolchain supplies the native compiler, CMake and Ninja used by its recompiler.
    sys.path.insert(0, str(UPSTREAM / "tools"))
    import toolchain as tc
    import recompile as vcs_recompile

    env = tc.build_env()
    # Keep the active Emscripten environment as well as the native Visual Studio toolchain.
    for key in ("EMSDK", "EMSDK_NODE", "EM_CONFIG", "JAVA_HOME"):
        if key in os.environ:
            env[key] = os.environ[key]
    env["PATH"] = env.get("PATH", "") + os.pathsep + os.environ.get("PATH", "")
    tools = tc.build_tools(env)
    if not tools.get("cmake") or not tools.get("ninja"):
        raise RuntimeError("Upstream CMake/Ninja tools could not be prepared.")

    run([sys.executable, PATCH_SCRIPT], cwd=ROOT, env=env, label="Apply browser platform, WebGL2 and worker filesystem patches")

    generated_ee = UPSTREAM / "generated" / "ee"
    generated_vu1 = UPSTREAM / "generated" / "vu1" / "vu1_compiled.cpp"
    if args.skip_recompile:
        if not (generated_ee / "register_functions.cpp").is_file() or not generated_vu1.is_file():
            parser.error("--skip-recompile was selected, but upstream/generated is incomplete.")
        print("\nReusing existing private generated game code.", flush=True)
    else:
        tc.fix_future_files()
        vcs_recompile.recompile(str(iso), env, verbose=args.verbose)

    OUTPUT.mkdir(parents=True, exist_ok=True)
    BUILD.mkdir(parents=True, exist_ok=True)
    cmake = tools["cmake"]
    ninja = tools["ninja"]
    configure = [
        cmake, "-S", UPSTREAM, "-B", BUILD, "-G", "Ninja",
        f"-DCMAKE_MAKE_PROGRAM={ninja}",
        f"-DCMAKE_TOOLCHAIN_FILE={EMSCRIPTEN_TOOLCHAIN}",
        f"-DVCS_GENERATED_DIR={generated_ee}",
        f"-DVCS_GAME_DIR={OUTPUT}",
        "-DVCS_BUILD_TOOLS=OFF",
        "-DVCS_BUILD_ANALYZER=OFF",
        "-DVCS_RHI_D3D11=OFF",
        "-DVCS_RHI_VULKAN=OFF",
        "-DVCS_RHI_METAL=OFF",
        "-DPS2X_BUILD_RECOMP=OFF",
        "-DPS2X_BUILD_ANALYZER=OFF",
        "-DPS2X_BUILD_TEST=OFF",
        "-DPS2X_BUILD_STUDIO=OFF",
        "-DPS2X_CPU=WASM",
        "-DPS2X_LTO=OFF",
        "-DCMAKE_BUILD_TYPE=Release",
    ]
    run(configure, cwd=UPSTREAM, env=env, label="Configure the Emscripten/WebGL2 game runtime")
    if not tc.cmake_build(env, "ps2EntryRunner", "build_browser_wasm.log", verbose=args.verbose, build_dir=str(BUILD)):
        raise RuntimeError("The WebAssembly game link failed. See upstream/build/build_browser_wasm.log.")

    js = OUTPUT / "vcs.js"
    wasm = OUTPUT / "vcs.wasm"
    if not js.is_file() or not wasm.is_file():
        raise RuntimeError(
            f"Build completed but expected outputs are missing: {js} and {wasm}. "
            "Inspect the CMake target output directory."
        )

    print("\nBUILD COMPLETE", flush=True)
    print(f"Runtime JS:   {js}", flush=True)
    print(f"Runtime WASM: {wasm}", flush=True)
    print("\nRun a local server from the web folder:", flush=True)
    print(f'  "{sys.executable}" -m http.server 8000 --directory "{ROOT / "web"}"', flush=True)
    print("Then open http://localhost:8000 and select the same ISO to launch it.", flush=True)
    print("Keep web/runtime/ and upstream/generated/ private; do not commit or publish them.", flush=True)

if __name__ == "__main__":
    main()
