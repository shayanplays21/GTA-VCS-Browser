# Wrapper around Emscripten's official CMake toolchain plus project-specific browser flags.
# Configure with cmake -S <upstream> -B <build> -DCMAKE_TOOLCHAIN_FILE=<this file>.
if(NOT DEFINED ENV{EMSDK})
    message(FATAL_ERROR "Activate emsdk first (source emsdk_env.sh / emsdk_env.bat); EMSDK is not set.")
endif()
set(_vcs_emscripten_toolchain "$ENV{EMSDK}/upstream/emscripten/cmake/Modules/Platform/Emscripten.cmake")
if(NOT EXISTS "${_vcs_emscripten_toolchain}")
    message(FATAL_ERROR "Could not find Emscripten's official toolchain at ${_vcs_emscripten_toolchain}")
endif()
include("${_vcs_emscripten_toolchain}")

# The first browser renderer target is intended to be WebGL 2. Do not enable Vulkan,
# D3D11, or Metal in this browser configuration. Pthreads are enabled below and require
# the PWA service worker's COOP/COEP navigation headers.
set(CMAKE_C_FLAGS_INIT "-fexceptions -pthread")
set(CMAKE_CXX_FLAGS_INIT "-fexceptions -pthread")

set(_vcs_web_link_flags
    "-sALLOW_MEMORY_GROWTH=1"
    "-sMAXIMUM_MEMORY=4GB"
    "-sSTACK_SIZE=8MB"
    "-sFULL_ES3=1"
    "-sMIN_WEBGL_VERSION=2"
    "-sMAX_WEBGL_VERSION=2"
    "-sEXPORTED_RUNTIME_METHODS=ccall,cwrap"
    "-sNO_EXIT_RUNTIME=1"
    "-pthread"
    "-sPTHREAD_POOL_SIZE=4"
    "-sPTHREAD_POOL_SIZE_STRICT=0"
    "-sASYNCIFY=1"
    "-sFORCE_FILESYSTEM=1"
    "-sOFFSCREENCANVAS_SUPPORT=1"
    "-lworkerfs.js"
    "-lidbfs.js"
)
string(JOIN " " _vcs_web_link_flags_string ${_vcs_web_link_flags})
set(CMAKE_EXE_LINKER_FLAGS_INIT "${_vcs_web_link_flags_string}")
set(CMAKE_SHARED_LINKER_FLAGS_INIT "${_vcs_web_link_flags_string}")
