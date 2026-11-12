cmake_minimum_required(VERSION 3.20)
project(gpu_scheduling_pow_therm LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_EXPORT_COMPILE_COMMANDS ON)

# Configure CUDA architecture (configurable CMake variable per AGENTS.md)
set(CMAKE_CUDA_ARCHITECTURES "native" CACHE STRING "Target CUDA architecture (e.g. 70, 75, 80, 86, 89, 90, or native)")
option(ENABLE_CUDA "Enable CUDA engine build" ON)

include(CheckLanguage)
check_language(CUDA)

if(ENABLE_CUDA AND CMAKE_CUDA_COMPILER)
    enable_language(CUDA)
    set(CMAKE_CUDA_STANDARD 17)
    set(CMAKE_CUDA_STANDARD_REQUIRED ON)
    message(STATUS "CUDA compiler found: ${CMAKE_CUDA_COMPILER}")
    message(STATUS "Configured CMAKE_CUDA_ARCHITECTURES: ${CMAKE_CUDA_ARCHITECTURES}")
else()
    message(WARNING "CUDA compiler not found or ENABLE_CUDA=OFF. CUDA targets will not be built.")
endif()

# Common include directories
include_directories(
    ${CMAKE_CURRENT_SOURCE_DIR}/engine/include
    ${CMAKE_CURRENT_SOURCE_DIR}/scheduler/include
)

# Compiler warnings (host C++ only: nvcc does not accept these flags directly)
if(MSVC)
    add_compile_options($<$<COMPILE_LANGUAGE:CXX>:/W4>)
else()
    add_compile_options($<$<COMPILE_LANGUAGE:CXX>:-Wall> $<$<COMPILE_LANGUAGE:CXX>:-Wextra> $<$<COMPILE_LANGUAGE:CXX>:-Wpedantic>)
endif()

enable_testing()

add_subdirectory(engine)
# add_subdirectory(scheduler)  # added in M4
