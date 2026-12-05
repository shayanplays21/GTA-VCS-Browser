#!/usr/bin/env python3
"""Compile the upstream HLSL into GLSL ES 3.00 for the browser renderer.

WebGL 2 exposes GLSL ES 3.00, not ES 3.10. The GS fast path uses HLSL
Texture2D.Gather (ES 3.10), so the browser variant replaces that gather with the
same four integer texel loads already used by the reference path. Dual-source
blending variants are skipped until the WebGL renderer has a correct fallback.
"""
from pathlib import Path
import argparse
import re
import shutil
import struct
import subprocess
import sys
import tempfile

def parse_manifest(path):
    target_env = "vulkan1.3"
    shaders = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        parts = line.split()
        if parts[0] == "target-env":
            target_env = parts[1]
            continue
        if len(parts) >= 5:
            shaders.append((parts[0], parts[1], parts[2], parts[3], parts[4], parts[5:]))
    return target_env, shaders

def browser_hlsl(source: Path, destination: Path):
    text = source.read_text(encoding="utf-8")
    replacement = """float4 sampleGather(float2 uv)
{
    const float2 p = uv - 0.5;
    const int2 i = int2(floor(p));
    const float2 f = p - float2(i);
    // WebGL 2 / ESSL 3.00 has no core textureGather. Preserve the exact GS
    // texel selection and wrapping using four integer texel fetches.
    const float4 c00 = fetchTexel(i), c10 = fetchTexel(i + int2(1, 0));
    const float4 c01 = fetchTexel(i + int2(0, 1)), c11 = fetchTexel(i + int2(1, 1));
    return lerp(lerp(c00, c10, f.x), lerp(c01, c11, f.x), f.y);
}"""
    pattern = r"float4 sampleGather\(float2 uv\)\s*\{.*?\n\}"
    text, count = re.subn(pattern, replacement, text, count=1, flags=re.S)
    if count != 1 or "GatherRed" in text or "GatherGreen" in text:
        raise SystemExit("could not create the WebGL-compatible GS gather shader variant")
    destination.write_text(text, encoding="utf-8")

def lower_demote_to_discard(words, hlsl_spirv):
    """Map Vulkan's HLSL-discard demote to OpKill, removing the remainder of that basic block."""
    rebuilt = list(words[:5])
    changed = 0
    skip_block_tail = False
    for position, opcode, count in hlsl_spirv.instructions(words):
        if skip_block_tail:
            if opcode == 248:  # OpLabel: the next basic block starts here
                skip_block_tail = False
                rebuilt.extend(words[position:position + count])
            elif opcode == 56:  # OpFunctionEnd
                skip_block_tail = False
                rebuilt.extend(words[position:position + count])
            continue
        if opcode == 5380:  # OpDemoteToHelperInvocationEXT is not a block terminator
            rebuilt.append((1 << 16) | 252)  # OpKill is a terminator
            skip_block_tail = True
            changed += 1
        elif opcode == 10 and hlsl_spirv.literal_string(words, position + 1, position + count) == "SPV_EXT_demote_to_helper_invocation":
            continue  # OpExtension
        elif opcode == 17 and count == 2 and words[position + 1] == 5379:
            continue  # OpCapability DemoteToHelperInvocation
        else:
            rebuilt.extend(words[position:position + count])
    return rebuilt, changed

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--upstream", type=Path, required=True)
    ap.add_argument("--spirv-cross", default="spirv-cross")
    ap.add_argument("--glslang", default="glslangValidator")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    upstream = args.upstream.resolve()
    manifest = upstream / "src/render/shaders/shaders.txt"
    target_env, shaders = parse_manifest(manifest)
    if not shaders:
        raise SystemExit("no shader entries found in upstream manifest")
    glslang = shutil.which(args.glslang)
    spirv_cross = shutil.which(args.spirv_cross)
    if not glslang or not spirv_cross:
        raise SystemExit("glslangValidator and spirv-cross must be installed")
    sys.path.insert(0, str(upstream / "tools"))
    import hlsl_spirv

    args.out.mkdir(parents=True, exist_ok=True)
    converted = 0
    skipped_dual = 0
    with tempfile.TemporaryDirectory(prefix="vcs-webgl-shaders-") as temp_name:
        temp = Path(temp_name)
        for file, entry, profile, name, header, defines in shaders:
            if "DUAL_SOURCE=1" in defines:
                skipped_dual += 1
                continue
            source = upstream / "src/render/shaders" / file
            if file == "gs_draw.hlsl":
                source = temp / "gs_draw_webgl.hlsl"
                browser_hlsl(upstream / "src/render/shaders" / file, source)
            stage = "vert" if profile.startswith("vs") else "frag"
            words = hlsl_spirv.compile_spirv(glslang, stage, entry, defines, str(source), target_env, str(temp))
            words, demote_count = lower_demote_to_discard(words, hlsl_spirv)
            spv_path = temp / (Path(header).stem + ".spv")
            spv_path.write_bytes(struct.pack("<%dI" % len(words), *words))
            output = args.out / (Path(header).stem + ".glsl")
            result = subprocess.run(
                [spirv_cross, str(spv_path), "--es", "--version", "300", "--output", str(output)],
                text=True, capture_output=True
            )
            if result.returncode:
                raise SystemExit(
                    f"SPIRV-Cross failed for {header}:\n{result.stdout}{result.stderr}"
                )
            glsl = output.read_text(encoding="utf-8")
            if not glsl.lstrip().startswith("#version 300 es"):
                raise SystemExit(f"{output.name} is not GLSL ES 3.00")
            if "layout(binding" in glsl:
                raise SystemExit(f"{output.name} retained Vulkan descriptor bindings")

            # C++ header consumed by the WebGL RHI; keep the source NUL-terminated.
            header_path = args.out / header
            payload = glsl.encode("utf-8") + b"\\0"
            lines = ["#pragma once", f"static const char {name}_webgl[] ="]
            for offset in range(0, len(payload), 16):
                chunk = payload[offset:offset + 16]
                lines.append('    "' + "".join(f"\\\\x{byte:02x}" for byte in chunk) + '"')
            lines[-1] += ";"
            header_path.write_text("\\n".join(lines) + "\\n", encoding="utf-8")
            converted += 1

    print(f"Compiled and converted {converted} non-dual-source shaders to GLSL ES 3.00.")
    print(f"Skipped {skipped_dual} dual-source shaders; those require a WebGL blending fallback.")
    print("Output:", args.out)

if __name__ == "__main__":
    main()
