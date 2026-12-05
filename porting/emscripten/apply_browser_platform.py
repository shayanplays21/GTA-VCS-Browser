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
#endif
#if defined(PS2X_PGO_GEN)'''
if persist_patch not in main_text:
    if persist_anchor not in main_text:
        raise SystemExit("upstream main patch failed: cannot find runtime.run persistence insertion point")
    main_text = main_text.replace(persist_anchor, persist_patch, 1)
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
            $<$<CONFIG:Release>:-O2 -DNDEBUG -msimd128 -ffp-contract=off -fno-math-errno -fno-strict-aliasing -fno-stack-protector>
        )
        return()
    endif()'''
)
release_text = release_text.replace(
    'PS2X_CPU=${PS2X_CPU}: AVX2, AVX, SSE4 or ARM64',
    'PS2X_CPU=${PS2X_CPU}: AVX2, AVX, SSE4, WASM or ARM64'
)
if release_text == release_path.read_text(encoding="utf-8"):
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
    target_link_libraries(vcs_rhi PRIVATE SDL3::SDL3-static)
endif()

if(VCS_RHI_D3D11)''')
cmake.write_text(cm, encoding="utf-8")

path.write_text(text, encoding="utf-8")
print("Applied Emscripten SDL3 platform guards.")
