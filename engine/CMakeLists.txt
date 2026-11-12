# Engine targets. Skipped gracefully when no CUDA compiler is available (e.g. Mac).
if(NOT ENABLE_CUDA OR NOT CMAKE_CUDA_COMPILER)
    message(STATUS "engine: CUDA unavailable, skipping CUDA targets")
    return()
endif()

# T0.2 smoke test: build with -DCMAKE_CUDA_ARCHITECTURES=<sm without 'sm_'>, e.g. 86
add_executable(vector_add src/vector_add_main.cu)
set_target_properties(vector_add PROPERTIES CUDA_ARCHITECTURES "${CMAKE_CUDA_ARCHITECTURES}")
