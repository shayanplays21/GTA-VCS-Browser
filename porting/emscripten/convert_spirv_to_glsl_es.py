#!/usr/bin/env python3
"""Convert the upstream committed Vulkan SPIR-V shaders to browser GLSL ES 3.00.

Dual-source blending variants are deliberately reported but not converted: WebGL 2 does
not guarantee EXT_blend_func_extended. The eventual WebGL RHI must use a capability-aware
fallback for those variants rather than silently emitting shaders browsers cannot link.
"""
from pathlib import Path
import argparse
import subprocess

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--upstream", type=Path, required=True)
    ap.add_argument("--spirv-cross", default="spirv-cross")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    source = args.upstream / "src/render/shaders/compiled/spirv"
    if not source.is_dir():
        raise SystemExit(f"missing upstream SPIR-V directory: {source}")
    shaders = sorted(source.glob("*.spv"))
    if not shaders:
        raise SystemExit("no committed SPIR-V shaders found")
    args.out.mkdir(parents=True, exist_ok=True)

    converted = 0
    skipped_dual = []
    for shader in shaders:
        if "_dual" in shader.stem:
            skipped_dual.append(shader.name)
            continue
        output = args.out / (shader.stem + ".glsl")
        command = [args.spirv_cross, str(shader), "--es", "--version", "300", "--output", str(output)]
        result = subprocess.run(command, text=True, capture_output=True)
        if result.returncode:
            raise SystemExit(
                f"SPIRV-Cross failed for {shader.name}:\n{result.stdout}{result.stderr}"
            )
        glsl = output.read_text(encoding="utf-8")
        if not glsl.lstrip().startswith("#version 300 es"):
            raise SystemExit(f"{output.name} is not GLSL ES 3.00")
        if "layout(binding" in glsl:
            raise SystemExit(f"{output.name} retained Vulkan descriptor bindings; browser binding remap is required")
        converted += 1

    print(f"Converted {converted}/{len(shaders)} shaders to GLSL ES 3.00.")
    print(f"Skipped {len(skipped_dual)} dual-source variants pending a WebGL blending fallback.")
    print("Output:", args.out)

if __name__ == "__main__":
    main()
