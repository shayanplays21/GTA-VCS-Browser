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
    r'(\\*surface = reinterpret_cast<uint64_t>\\(made\\);\\s*return true;)\\s*\\}',
    r'\\1\\n#endif\\n    }',
    text,
    count=1,
)
if surface_guard_count == 0 and "#endif\\n    }\\n\\n    namespace" not in text:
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

path.write_text(text, encoding="utf-8")
print("Applied Emscripten SDL3 platform guards.")
