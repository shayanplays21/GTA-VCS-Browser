# Initial Emscripten toolchain for the GTA VCS recompilation.
# Configure with emcmake cmake -S <upstream> -B <build> -DCMAKE_TOOLCHAIN_FILE=<this file>
# This deliberately starts single-threaded: GitHub Pages cannot set COOP/COEP response headers.
set(CMAKE_SYSTEM_NAME Emscripten)
set(EMSCRIPTEN TRUE)
set(CMAKE_EXECUTABLE_SUFFIX ".html")

# The first browser renderer target is intended to be WebGL 2. Do not enable Vulkan,
# D3D11, Metal, pthreads, or SharedArrayBuffer in this browser configuration.
set(CMAKE_C_FLAGS_INIT "-fexceptions")
set(CMAKE_CXX_FLAGS_INIT "-fexceptions")

set(_vcs_web_link_flags
    "-sALLOW_MEMORY_GROWTH=1"
    "-sMAXIMUM_MEMORY=4GB"
    "-sSTACK_SIZE=8MB"
    "-sFULL_ES3=1"
    "-sMIN_WEBGL_VERSION=2"
    "-sMAX_WEBGL_VERSION=2"
    "-sEXPORTED_RUNTIME_METHODS=ccall,cwrap"
    "-sNO_EXIT_RUNTIME=1"
)
string(JOIN " " _vcs_web_link_flags_string ${_vcs_web_link_flags})
set(CMAKE_EXE_LINKER_FLAGS_INIT "${_vcs_web_link_flags_string}")
set(CMAKE_SHARED_LINKER_FLAGS_INIT "${_vcs_web_link_flags_string}")
