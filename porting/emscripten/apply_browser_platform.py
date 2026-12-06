#!/usr/bin/env python3
"""Apply the small SDL3 host changes needed before compiling the browser platform target.

This edits only the checked-out upstream source tree in CI; it never changes the upstream
repository or vendors game code into this project. The operation is idempotent.
"""
from pathlib import Path

root = Path(__file__).resolve().parents[2] / "upstream" / "gta-vcs-recomp"
path = root / "src/platform/platform_sdl3.cpp"
text = path.read_text(encoding="utf-8")

def replace_once(old: str, new: str, label: str) -> None:
    global text
    if new in text:
        return
    if old not in text:
        raise SystemExit(f"upstream platform patch failed: cannot find {label}")
    text = text.replace(old, new, 1)

replace_once(
    '#include <SDL3/SDL_vulkan.h>',
    '#if !defined(__EMSCRIPTEN__)\n#include <SDL3/SDL_vulkan.h>\n#endif',
    "Vulkan include",
)
replace_once(
    '''        if (!g_window || g_hiddenWindow)
            return;
        // the fullscreen mode stays NULL: borderless at the desktop's resolution (SDL3's default)''',
    '''        if (!g_window || g_hiddenWindow)
            return;
#if defined(__EMSCRIPTEN__)
        // Fullscreen is controlled by the browser's user-activation policy and is exposed by the web shell.
        return;
#else
        // the fullscreen mode stays NULL: borderless at the desktop's resolution (SDL3's default)''',
    "fullscreen browser guard",
)
replace_once(
    '''        std::fprintf(stderr, "[platform] %s\\n", on ? "full screen" : "windowed");
    }

    bool fullscreen()''',
    '''        std::fprintf(stderr, "[platform] %s\\n", on ? "full screen" : "windowed");
#endif
    }

    bool fullscreen()''',
    "fullscreen guard end",
)
replace_once(
    '''        // created hidden, placed, then shown: no flash at the default place
        SDL_WindowFlags flags = SDL_WINDOW_RESIZABLE | SDL_WINDOW_HIDDEN | (desc.vulkan ? SDL_WINDOW_VULKAN : 0);''',
    '''        // created hidden, placed, then shown: no flash at the default place
#if defined(__EMSCRIPTEN__)
        // SDL3 maps this to a WebGL2 canvas. The browser owns window placement and fullscreen.
        SDL_GL_SetAttribute(SDL_GL_CONTEXT_MAJOR_VERSION, 3);
        SDL_GL_SetAttribute(SDL_GL_CONTEXT_MINOR_VERSION, 0);
        SDL_GL_SetAttribute(SDL_GL_CONTEXT_PROFILE_MASK, SDL_GL_CONTEXT_PROFILE_ES);
        SDL_GL_SetAttribute(SDL_GL_DOUBLEBUFFER, 1);
        SDL_WindowFlags flags = SDL_WINDOW_OPENGL | SDL_WINDOW_RESIZABLE | SDL_WINDOW_HIDDEN;
#else
        SDL_WindowFlags flags = SDL_WINDOW_RESIZABLE | SDL_WINDOW_HIDDEN | (desc.vulkan ? SDL_WINDOW_VULKAN : 0);
#endif''',
    "browser window flags",
)
replace_once(
    '''    void *nativeWindow()
    {
        if (!g_window)
            return nullptr;
#if defined(_WIN32)
        return SDL_GetPointerProperty(SDL_GetWindowProperties(g_window), SDL_PROP_WINDOW_WIN32_HWND_POINTER, nullptr);
#else
        return nullptr;
#endif
    }''',
    '''    void *nativeWindow()
    {
        if (!g_window)
            return nullptr;
#if defined(__EMSCRIPTEN__)
        return g_window;
#elif defined(_WIN32)
        return SDL_GetPointerProperty(SDL_GetWindowProperties(g_window), SDL_PROP_WINDOW_WIN32_HWND_POINTER, nullptr);
#else
        return nullptr;
#endif
    }''',
    "browser native window handle",
)
replace_once(
    '''    const char *const *vulkanInstanceExtensions(uint32_t *count)
    {
        Uint32 n = 0;''',
    '''    const char *const *vulkanInstanceExtensions(uint32_t *count)
    {
#if defined(__EMSCRIPTEN__)
        if (count) *count = 0;
        return nullptr;
#else
        unsigned n = 0;''',
    "Vulkan extension browser guard",
)
replace_once(
    '''        return names;
    }

    bool vulkanCreateSurface(void *instance, uint64_t *surface)
    {
        VkSurfaceKHR made{};''',
    '''        return names;
#endif
    }

    bool vulkanCreateSurface(void *instance, uint64_t *surface)
    {
#if defined(__EMSCRIPTEN__)
        (void)instance;
        if (surface) *surface = 0;
        return false;
#else
        VkSurfaceKHR made{};''',
    "Vulkan surface browser guard",
)
import re
text, surface_guard_count = re.subn(
    r'(\*surface = reinterpret_cast<uint64_t>\(made\);\s*return true;)\s*\}',
    r'\1\n#endif\n    }',
    text,
    count=1,
)
if surface_guard_count == 0 and "#endif\n    }\n\n    namespace" not in text:
    raise SystemExit("upstream platform patch failed: cannot close Vulkan surface browser guard")


replace_once(
    '        SDL_Window *g_window = nullptr;',
    '        SDL_Window *g_window = nullptr;\n#if defined(__EMSCRIPTEN__)\n        SDL_GLContext g_glContext = nullptr;\n#endif',
    "WebGL2 context state",
)
replace_once(
    '''        g_hiddenWindow = desc.hidden;''',
    '''#if defined(__EMSCRIPTEN__)
        g_glContext = SDL_GL_CreateContext(g_window);
        if (!g_glContext || !SDL_GL_MakeCurrent(g_window, g_glContext))
        {
            std::fprintf(stderr, "[platform] WebGL2 context creation failed: %s\\n", SDL_GetError());
            if (g_glContext) SDL_GL_DestroyContext(g_glContext);
            g_glContext = nullptr;
            SDL_DestroyWindow(g_window);
            g_window = nullptr;
            return false;
        }
#endif
        g_hiddenWindow = desc.hidden;''',
    "WebGL2 context creation",
)
replace_once(
    '''        if (g_window)
            SDL_DestroyWindow(g_window);''',
    '''#if defined(__EMSCRIPTEN__)
        if (g_glContext)
            SDL_GL_DestroyContext(g_glContext);
        g_glContext = nullptr;
#endif
        if (g_window)
            SDL_DestroyWindow(g_window);''',
    "WebGL2 context shutdown",
)


# The native launcher persists saves by writing ordinary files. In the browser those files
# live on IDBFS, so flush them before the native launcher exits.
main_path = root / "src/main.cpp"
main_text = main_path.read_text(encoding="utf-8")
main_include = '''#if defined(__EMSCRIPTEN__)
#include <emscripten.h>
#endif

'''
if main_include not in main_text:
    include_anchor = '#include "imgui.h"\n'
    if include_anchor not in main_text:
        raise SystemExit("upstream main patch failed: cannot find include insertion point")
    main_text = main_text.replace(include_anchor, include_anchor + "\n" + main_include, 1)
persist_anchor = '''        runtime.run();
#if defined(PS2X_PGO_GEN)'''
persist_patch = '''        runtime.run();
#if defined(__EMSCRIPTEN__)
        // IDBFS is asynchronous; Asyncify yields this worker until the save data is durable.
        volatile int persistState = 0;
        EM_ASM({
            const statePtr = $0;
            FS.syncfs(false, error => {
                HEAP32[statePtr >> 2] = error ? -1 : 1;
            });
        }, &persistState);
        while (persistState == 0)
            emscripten_sleep(10);
        if (persistState < 0)
            std::fprintf(stderr, "[browser] failed to persist save data to IndexedDB\\\\n");
        EM_ASM({ postMessage({ type: "runtime-exited" }); });
#endif
#if defined(PS2X_PGO_GEN)'''
legacy_persist_patch = persist_patch.replace('''        EM_ASM({ postMessage({ type: "runtime-exited" }); });
''', "")
if 'EM_ASM({ postMessage({ type: "runtime-exited" }); });' not in main_text:
    if legacy_persist_patch in main_text:
        main_text = main_text.replace(legacy_persist_patch, persist_patch, 1)
    elif persist_anchor in main_text:
        main_text = main_text.replace(persist_anchor, persist_patch, 1)
    else:
        raise SystemExit("upstream main patch failed: cannot install IDBFS exit notification")
main_path.write_text(main_text, encoding="utf-8")


# The upstream release-mode helper assumes an x86 or ARM desktop CPU. WebAssembly
# uses its SIMD128 vector target for the PS2's SSE-compatible intrinsics instead.
release_path = root / "third_party/PS2Recomp/ps2xRuntime/cmake/ReleaseMode.cmake"
release_text = release_path.read_text(encoding="utf-8")
release_text = release_text.replace(
    '''elseif(PS2X_CPU STREQUAL "ARM64")
    # [gta-recomp] macOS on Apple Silicon''',
    '''elseif(PS2X_CPU STREQUAL "WASM")
    set(_ps2x_arch_msvc "")
    set(_ps2x_arch_clang "-msimd128")
elseif(PS2X_CPU STREQUAL "ARM64")
    # [gta-recomp] macOS on Apple Silicon'''
)
release_text = release_text.replace(
    '''function(EnableFastReleaseMode TargetName)
    message("> Enabling optimization for: ${TargetName}")''',
    '''function(EnableFastReleaseMode TargetName)
    message("> Enabling optimization for: ${TargetName}")
    if(EMSCRIPTEN)
        target_compile_options(${TargetName} PRIVATE
            $<$<CONFIG:Release>:-O2 -DNDEBUG -msimd128 -D__SSE__ -D__SSE2__ -D__SSE3__ -D__SSSE3__ -D__SSE4_1__ -ffp-contract=off -fno-math-errno -fno-strict-aliasing -fno-stack-protector>
        )
        return()
    endif()'''
)
release_text = release_text.replace(
    'PS2X_CPU=${PS2X_CPU}: AVX2, AVX, SSE4 or ARM64',
    'PS2X_CPU=${PS2X_CPU}: AVX2, AVX, SSE4, WASM or ARM64'
)
if 'elseif(PS2X_CPU STREQUAL "WASM")' not in release_text or 'if(EMSCRIPTEN)' not in release_text:
    raise SystemExit("upstream release-mode patch failed: no Emscripten CPU branch was inserted")
release_path.write_text(release_text, encoding="utf-8")


# Install the WebGL2 RHI source and wire it into the upstream backend registry.
webgl_source = Path(__file__).resolve().parent / "upstream" / "rhi_webgl.cpp"
webgl_target = root / "src/rhi/webgl/rhi_webgl.cpp"
webgl_target.parent.mkdir(parents=True, exist_ok=True)
webgl_target.write_text(webgl_source.read_text(encoding="utf-8"), encoding="utf-8")

rhi_header = root / "src/rhi/rhi.h"
rhi_h = rhi_header.read_text(encoding="utf-8")
rhi_h = rhi_h.replace('''        Metal, // macOS (after Null: the values are kept in vcs.ini)
    };''',
'''        Metal, // macOS (after Null: the values are kept in vcs.ini)
        WebGL, // browser WebGL 2
    };''')
rhi_h = rhi_h.replace('''    std::unique_ptr<Device> createMetalDevice(const DeviceDesc &desc, std::string &error);''',
'''    std::unique_ptr<Device> createMetalDevice(const DeviceDesc &desc, std::string &error);
    std::unique_ptr<Device> createWebGLDevice(const DeviceDesc &desc, std::string &error);''')
rhi_header.write_text(rhi_h, encoding="utf-8")

rhi_cpp = root / "src/rhi/rhi.cpp"
rhi_text = rhi_cpp.read_text(encoding="utf-8")
rhi_text = rhi_text.replace('''        case Backend::Metal: return "Metal";''','''        case Backend::Metal: return "Metal";
        case Backend::WebGL: return "WebGL 2";''')
rhi_text = rhi_text.replace('''        else if (std::strcmp(lower, "metal") == 0)
            out = Backend::Metal;''','''        else if (std::strcmp(lower, "metal") == 0)
            out = Backend::Metal;
        else if (std::strcmp(lower, "webgl") == 0)
            out = Backend::WebGL;''')
rhi_text = rhi_text.replace('''#if defined(VCS_HAVE_METAL)
        case Backend::Metal: return true;
#endif
        case Backend::Null''','''#if defined(VCS_HAVE_METAL)
        case Backend::Metal: return true;
#endif
#if defined(VCS_HAVE_WEBGL)
        case Backend::WebGL: return true;
#endif
        case Backend::Null''')
rhi_text = rhi_text.replace('''    Backend defaultBackend()
    {
#if defined(VCS_HAVE_D3D11)''','''    Backend defaultBackend()
    {
#if defined(VCS_HAVE_WEBGL)
        return Backend::WebGL;
#elif defined(VCS_HAVE_D3D11)''')
rhi_text = rhi_text.replace('''#if defined(VCS_HAVE_METAL)
        case Backend::Metal: return createMetalDevice(desc, error);
#endif
        case Backend::Null''','''#if defined(VCS_HAVE_METAL)
        case Backend::Metal: return createMetalDevice(desc, error);
#endif
#if defined(VCS_HAVE_WEBGL)
        case Backend::WebGL: return createWebGLDevice(desc, error);
#endif
        case Backend::Null''')
rhi_cpp.write_text(rhi_text, encoding="utf-8")

cmake = root / "src/rhi/CMakeLists.txt"
cm = cmake.read_text(encoding="utf-8")
cm = cm.replace('''if(WIN32 OR APPLE)  # macOS draws with Metal (rhi/metal, docs/MACOS.md)''',
'''if(EMSCRIPTEN)
    set(_vcs_vulkan_default OFF)
elseif(WIN32 OR APPLE)  # macOS draws with Metal (rhi/metal, docs/MACOS.md)''')
cm = cm.replace('''set(VCS_RHI_METAL ${APPLE} CACHE INTERNAL "")''',
'''set(VCS_RHI_METAL ${APPLE} CACHE INTERNAL "")
set(VCS_RHI_WEBGL ${EMSCRIPTEN} CACHE INTERNAL "")''')
cm = cm.replace('''target_link_libraries(vcs_rhi PUBLIC imgui)

if(VCS_RHI_D3D11)''',
'''target_link_libraries(vcs_rhi PUBLIC imgui)

if(VCS_RHI_WEBGL)
    target_sources(vcs_rhi PRIVATE webgl/rhi_webgl.cpp "${VCS_IMGUI_BACKENDS_DIR}/imgui_impl_opengl3.cpp")
    target_compile_definitions(vcs_rhi PUBLIC VCS_HAVE_WEBGL=1)
    target_include_directories(vcs_rhi PRIVATE "${VCS_IMGUI_BACKENDS_DIR}")
    target_link_libraries(vcs_rhi PRIVATE SDL3::SDL3-static)
endif()

if(VCS_RHI_D3D11)''')
cmake.write_text(cm, encoding="utf-8")


webgl_shader_tool = Path(__file__).resolve().parent / "convert_spirv_to_glsl_es.py"
webgl_shader_target = root / "tools/webgl_shaders.py"
webgl_shader_target.write_text(webgl_shader_tool.read_text(encoding="utf-8"), encoding="utf-8")

gs_cpp = root / "src/render/gs_shaders.cpp"
gs_text = gs_cpp.read_text(encoding="utf-8")
if '#include "glsl-es/present_vs.h"' not in gs_text:
    include_block = '''#if defined(VCS_HAVE_WEBGL)
#include "glsl-es/gs_draw_vs.h"
#include "glsl-es/gs_world_vs.h"
#include "glsl-es/gs_lit_vs.h"
#include "glsl-es/gs_draw_ps0.h"
#include "glsl-es/gs_draw_ps1.h"
#include "glsl-es/gs_draw_ps2.h"
#include "glsl-es/gs_draw_ps3.h"
#include "glsl-es/gs_draw_ps4.h"
#include "glsl-es/gs_draw_ps5.h"
#include "glsl-es/gs_draw_ps6.h"
#include "glsl-es/gs_quad_vs.h"
#include "glsl-es/gs_blit_ps.h"
#include "glsl-es/gs_fill_color_ps.h"
#include "glsl-es/gs_fill_depth_ps.h"
#include "glsl-es/present_vs.h"
#include "glsl-es/present_ps.h"
#include "glsl-es/ui_vs.h"
#include "glsl-es/ui_ps.h"
#include "glsl-es/gs_draw_ps0_noz.h"
#include "glsl-es/gs_draw_ps1_noz.h"
#include "glsl-es/gs_draw_ps2_noz.h"
#include "glsl-es/gs_draw_ps3_noz.h"
#include "glsl-es/gs_draw_ps4_noz.h"
#include "glsl-es/gs_draw_ps5_noz.h"
#include "glsl-es/gs_draw_ps6_noz.h"
#endif

'''
    gs_text = gs_text.replace('#include "render/gs_shaders.h"\n', '#include "render/gs_shaders.h"\n\n' + include_block, 1)

webgl_table = '''#if defined(VCS_HAVE_WEBGL)
        static const GsShaders webgl{
            {kGsDrawVS_webgl, sizeof(kGsDrawVS_webgl) - 1},
            {kGsWorldVS_webgl, sizeof(kGsWorldVS_webgl) - 1},
            {kGsLitVS_webgl, sizeof(kGsLitVS_webgl) - 1},
            {
                {{kGsDrawPS0_webgl, sizeof(kGsDrawPS0_webgl) - 1}, {kGsDrawPS0_webgl, sizeof(kGsDrawPS0_webgl) - 1}},
                {{kGsDrawPS1_webgl, sizeof(kGsDrawPS1_webgl) - 1}, {kGsDrawPS1_webgl, sizeof(kGsDrawPS1_webgl) - 1}},
                {{kGsDrawPS2_webgl, sizeof(kGsDrawPS2_webgl) - 1}, {kGsDrawPS2_webgl, sizeof(kGsDrawPS2_webgl) - 1}},
                {{kGsDrawPS3_webgl, sizeof(kGsDrawPS3_webgl) - 1}, {kGsDrawPS3_webgl, sizeof(kGsDrawPS3_webgl) - 1}},
                {{kGsDrawPS4_webgl, sizeof(kGsDrawPS4_webgl) - 1}, {kGsDrawPS4_webgl, sizeof(kGsDrawPS4_webgl) - 1}},
                {{kGsDrawPS5_webgl, sizeof(kGsDrawPS5_webgl) - 1}, {kGsDrawPS5_webgl, sizeof(kGsDrawPS5_webgl) - 1}},
                {{kGsDrawPS6_webgl, sizeof(kGsDrawPS6_webgl) - 1}, {kGsDrawPS6_webgl, sizeof(kGsDrawPS6_webgl) - 1}},
            },
            {kGsQuadVS_webgl, sizeof(kGsQuadVS_webgl) - 1},
            {kGsBlitPS_webgl, sizeof(kGsBlitPS_webgl) - 1},
            {kGsFillColorPS_webgl, sizeof(kGsFillColorPS_webgl) - 1},
            {kGsFillDepthPS_webgl, sizeof(kGsFillDepthPS_webgl) - 1},
            {kPresentVS_webgl, sizeof(kPresentVS_webgl) - 1},
            {kPresentPS_webgl, sizeof(kPresentPS_webgl) - 1},
            {kUiVS_webgl, sizeof(kUiVS_webgl) - 1},
            {kUiPS_webgl, sizeof(kUiPS_webgl) - 1},
            {
                {{kGsDrawPS0NoZ_webgl, sizeof(kGsDrawPS0NoZ_webgl) - 1}, {kGsDrawPS0NoZ_webgl, sizeof(kGsDrawPS0NoZ_webgl) - 1}},
                {{kGsDrawPS1NoZ_webgl, sizeof(kGsDrawPS1NoZ_webgl) - 1}, {kGsDrawPS1NoZ_webgl, sizeof(kGsDrawPS1NoZ_webgl) - 1}},
                {{kGsDrawPS2NoZ_webgl, sizeof(kGsDrawPS2NoZ_webgl) - 1}, {kGsDrawPS2NoZ_webgl, sizeof(kGsDrawPS2NoZ_webgl) - 1}},
                {{kGsDrawPS3NoZ_webgl, sizeof(kGsDrawPS3NoZ_webgl) - 1}, {kGsDrawPS3NoZ_webgl, sizeof(kGsDrawPS3NoZ_webgl) - 1}},
                {{kGsDrawPS4NoZ_webgl, sizeof(kGsDrawPS4NoZ_webgl) - 1}, {kGsDrawPS4NoZ_webgl, sizeof(kGsDrawPS4NoZ_webgl) - 1}},
                {{kGsDrawPS5NoZ_webgl, sizeof(kGsDrawPS5NoZ_webgl) - 1}, {kGsDrawPS5NoZ_webgl, sizeof(kGsDrawPS5NoZ_webgl) - 1}},
                {{kGsDrawPS6NoZ_webgl, sizeof(kGsDrawPS6NoZ_webgl) - 1}, {kGsDrawPS6NoZ_webgl, sizeof(kGsDrawPS6NoZ_webgl) - 1}},
            },
        };
        if (backend == rhi::Backend::WebGL)
            return webgl;
#endif
'''
if 'if (backend == rhi::Backend::WebGL)' not in gs_text:
    gs_text = gs_text.replace('''        (void)backend;
        static const GsShaders none{};''', webgl_table + '''        (void)backend;
        static const GsShaders none{};''', 1)
gs_cpp.write_text(gs_text, encoding="utf-8")

render_cmake = root / "src/render/CMakeLists.txt"
render_text = render_cmake.read_text(encoding="utf-8")
render_insert = '''if(VCS_RHI_WEBGL)
    set(_vcs_webgl_shader_dir "${VCS_SHADER_OUT}/glsl-es")
    set(_vcs_webgl_shader_stamp "${_vcs_webgl_shader_dir}/webgl_shaders.stamp")
    add_custom_command(
        OUTPUT "${_vcs_webgl_shader_stamp}"
        COMMAND "${Python3_EXECUTABLE}" -I "${CMAKE_SOURCE_DIR}/tools/webgl_shaders.py"
                --upstream "${CMAKE_SOURCE_DIR}" --out "${_vcs_webgl_shader_dir}"
        COMMAND "${CMAKE_COMMAND}" -E touch "${_vcs_webgl_shader_stamp}"
        DEPENDS ${_vcs_hlsl} "${VCS_SHADER_DIR}/shaders.txt"
                "${CMAKE_SOURCE_DIR}/tools/webgl_shaders.py" "${CMAKE_SOURCE_DIR}/tools/hlsl_spirv.py"
        WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
        COMMENT "webgl GLSL ES shader conversion"
        VERBATIM)
    list(APPEND VCS_SHADER_HEADERS "${_vcs_webgl_shader_stamp}")
endif()

'''
if "webgl_shaders.stamp" not in render_text:
    render_text = render_text.replace('''add_library(vcs_render STATIC''', render_insert + '''add_library(vcs_render STATIC''', 1)
render_cmake.write_text(render_text, encoding="utf-8")


# The upstream host helper assumes x86 MXCSR or ARM64 FPCR. WebAssembly has no
# writable host rounding-control register, so use the C fenv interface as its fallback.
host_std = root / "third_party/PS2Recomp/ps2xRuntime/include/runtime/ps2_host_std.h"
host_text = host_std.read_text(encoding="utf-8")
host_text = host_text.replace(
    '''#elif !defined(__aarch64__) && !defined(_M_ARM64)
#error "ps2_host_std.h: x86-64 or arm64 only"''',
    '''#elif !defined(__aarch64__) && !defined(_M_ARM64) && !defined(__EMSCRIPTEN__)
#error "ps2_host_std.h: x86-64, arm64 or WebAssembly only"'''
)
host_text = host_text.replace(
    '''#else
    inline FpControl fpControl() noexcept
    {
        uint64_t v;''',
    '''#elif defined(__EMSCRIPTEN__)
    inline FpControl fpControl() noexcept { return static_cast<FpControl>(std::fegetround()); }
    inline void setFpControl(FpControl c) noexcept { std::fesetround(static_cast<int>(c)); }
    constexpr FpControl kFpRoundMask = 0xffffffffu;
    constexpr FpControl roundBits(int mode) noexcept { return static_cast<FpControl>(mode); }
    constexpr int roundMode(FpControl c) noexcept { return static_cast<int>(c); }
    inline void cpuRelax() noexcept { std::this_thread::yield(); }
#else
    inline FpControl fpControl() noexcept
    {
        uint64_t v;'''
)
if "__EMSCRIPTEN__" not in host_text:
    raise SystemExit("upstream host helper patch failed: WebAssembly fenv branch missing")
host_std.write_text(host_text, encoding="utf-8")

# Generated function declarations must win over the runtime's fallback header.
runner_cmake = root / "third_party/PS2Recomp/ps2xRuntime/CMakeLists.txt"
runner_text = runner_cmake.read_text(encoding="utf-8")
runner_old = 'target_include_directories(ps2EntryRunner PRIVATE "${PS2X_RUNNER_SOURCE_DIR}")'
runner_new = 'target_include_directories(ps2EntryRunner BEFORE PRIVATE "${PS2X_RUNNER_SOURCE_DIR}")'
if runner_new not in runner_text:
    if runner_old not in runner_text:
        raise SystemExit("upstream runner CMake patch failed: generated include directory not found")
    runner_text = runner_text.replace(runner_old, runner_new, 1)
runner_cmake.write_text(runner_text, encoding="utf-8")

# Keep the recomp's top-left texture convention when sampling WebGL render targets.
def patch_upstream_file(relative, old, new, label):
    target = root / relative
    source = target.read_text(encoding="utf-8")
    if new not in source:
        if old not in source:
            raise SystemExit(f"upstream {label} patch failed: source anchor not found")
        source = source.replace(old, new, 1)
        target.write_text(source, encoding="utf-8")

gs_draw = root / "src/render/shaders/gs_draw.hlsl"
gs_draw_text = gs_draw.read_text(encoding="utf-8")
gs_draw_old = '''    if (atstArefAfailRt.w == 1)
        at = int2((float2(t) + rtOrigin.xy + 0.5) * rtScale2());
    return tex.Load(int3(at, 0)) * 255.0;'''
gs_draw_new = '''    if (atstArefAfailRt.w == 1)
        at = int2((float2(t) + rtOrigin.xy + 0.5) * rtScale2());
    if (atstArefAfailRt.w != 0)
    {
        uint texWidth, texHeight;
        tex.GetDimensions(texWidth, texHeight);
        at.y = int(texHeight) - 1 - at.y;
    }
    return tex.Load(int3(at, 0)) * 255.0;'''
if gs_draw_new not in gs_draw_text:
    if gs_draw_old not in gs_draw_text:
        raise SystemExit("upstream GS shader patch failed: fetchTexel anchor not found")
    gs_draw_text = gs_draw_text.replace(gs_draw_old, gs_draw_new, 1)
gs_draw_old = '''    const int2 at = clamp(c, lo, max(lo, hi));
    return tex.Load(int3(at, 0)) * 255.0;'''
gs_draw_new = '''    int2 at = clamp(c, lo, max(lo, hi));
    uint texWidth, texHeight;
    tex.GetDimensions(texWidth, texHeight);
    at.y = int(texHeight) - 1 - at.y;
    return tex.Load(int3(at, 0)) * 255.0;'''
if gs_draw_new not in gs_draw_text:
    if gs_draw_old not in gs_draw_text:
        raise SystemExit("upstream GS shader patch failed: fetchRtFull anchor not found")
    gs_draw_text = gs_draw_text.replace(gs_draw_old, gs_draw_new, 1)
gs_draw_old = '''            sum += tex.Load(int3(x, y, 0)) * w;'''
gs_draw_new = '''            sum += tex.Load(int3(x, int(th) - 1 - y, 0)) * w;'''
if gs_draw_new not in gs_draw_text:
    if gs_draw_old not in gs_draw_text:
        raise SystemExit("upstream GS shader patch failed: filtered RT read anchor not found")
    gs_draw_text = gs_draw_text.replace(gs_draw_old, gs_draw_new, 1)
gs_draw.write_text(gs_draw_text, encoding="utf-8")

patch_upstream_file(
    "src/render/shaders/gs_util.hlsl",
    '''    const float4 t = source.Sample(sourceSampler, i.uv);''',
    '''    float2 uv = i.uv;
    if (params.z > 0.5) uv.y = 1.0 - uv.y;
    const float4 t = source.Sample(sourceSampler, uv);''',
    "GS blit shader"
)
patch_upstream_file(
    "third_party/PS2Recomp/ps2xRuntime/src/lib/gs/gs_hw.cpp",
    '''            q.params[1] = opaque ? 1.0f : 0.0f;''',
    '''            q.params[1] = opaque ? 1.0f : 0.0f;
            q.params[2] = (src.desc().usage & rhi::UsageRenderTarget) != 0 ? 1.0f : 0.0f;''',
    "GS render-target orientation"
)




# Main-thread keyboard/touch events are forwarded into the worker's SDL input snapshot.
platform_path = root / "src/platform/platform_sdl3.cpp"
platform_text = platform_path.read_text(encoding="utf-8")
platform_text = platform_text.replace(
    '''#include <vector>

namespace platform''',
    '''#include <vector>
#if defined(__EMSCRIPTEN__)
#include <emscripten.h>
#endif

namespace platform'''
)
platform_text = platform_text.replace(
    '''        std::array<std::atomic<bool>, KEY_COUNT> g_keys{};
        std::array<bool, KEY_COUNT> g_keysPrev{};''',
    '''        std::array<std::atomic<bool>, KEY_COUNT> g_keys{};
#if defined(__EMSCRIPTEN__)
        std::array<std::atomic<bool>, KEY_COUNT> g_webKeys{};
#endif
        std::array<bool, KEY_COUNT> g_keysPrev{};'''
)
platform_text = platform_text.replace(
    '''        for (const ScanKey &k : scanKeys())
            if (k.scancode < count && state[k.scancode])
                now[k.key] = true;''',
    '''        for (const ScanKey &k : scanKeys())
            if (k.scancode < count && state[k.scancode])
                now[k.key] = true;
#if defined(__EMSCRIPTEN__)
        for (int k = 1; k < KEY_COUNT; ++k)
            if (g_webKeys[k].load(std::memory_order_relaxed))
                now[k] = true;
#endif'''
)
web_key_fn = '''
#if defined(__EMSCRIPTEN__)
// Called by the page/worker bridge for physical keyboard and virtual touch buttons.
extern "C" EMSCRIPTEN_KEEPALIVE void vcs_web_key(int key, int down)
{
    if (key > 0 && key < KEY_COUNT)
        g_webKeys[key].store(down != 0, std::memory_order_relaxed);
}

extern "C" EMSCRIPTEN_KEEPALIVE void vcs_web_quit()
{
    g_quit = true;
}
#endif

'''
if "EMSCRIPTEN_KEEPALIVE void vcs_web_key" not in platform_text:
    end = platform_text.rfind("}")
    if end < 0:
        raise SystemExit("upstream SDL platform patch failed: namespace closing brace not found")
    platform_text = platform_text[:end] + web_key_fn + platform_text[end:]
elif "EMSCRIPTEN_KEEPALIVE void vcs_web_quit" not in platform_text:
    quit_fn = '''
#if defined(__EMSCRIPTEN__)
extern "C" EMSCRIPTEN_KEEPALIVE void vcs_web_quit()
{
    g_quit = true;
}
#endif

'''
    end = platform_text.rfind("}")
    if end < 0:
        raise SystemExit("upstream SDL platform patch failed: namespace closing brace not found")
    platform_text = platform_text[:end] + quit_fn + platform_text[end:]
if "EMSCRIPTEN_KEEPALIVE void vcs_web_key" not in platform_text or "EMSCRIPTEN_KEEPALIVE void vcs_web_quit" not in platform_text or "g_webKeys" not in platform_text:
    raise SystemExit("upstream SDL platform patch failed: web input bridge was not inserted")
platform_path.write_text(platform_text, encoding="utf-8")

path.write_text(text, encoding="utf-8")
print("Applied Emscripten SDL3 platform guards.")
