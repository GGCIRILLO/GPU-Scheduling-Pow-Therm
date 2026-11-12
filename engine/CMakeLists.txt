# Engine build (M2).
#   engine_core : C++ only (weight loader, forward pass, CPU reference backend).
#                 Always built, so the CPU path is testable on machines without CUDA.
#   engine_cuda : CUDA kernels + CudaBackend (only when a CUDA compiler is found).
#   llm         : greedy generation CLI;  llm_ops: single-operator runner for tests.

find_package(OpenMP)

add_library(engine_core STATIC src/model.cpp src/cpu_backend.cpp)
target_include_directories(engine_core PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/include)
if(OpenMP_CXX_FOUND)
    target_link_libraries(engine_core PUBLIC OpenMP::OpenMP_CXX)
else()
    target_compile_options(engine_core PRIVATE $<$<COMPILE_LANGUAGE:CXX>:-Wno-unknown-pragmas>)
endif()

set(ENGINE_HAS_CUDA OFF)
if(ENABLE_CUDA AND CMAKE_CUDA_COMPILER)
    set(ENGINE_HAS_CUDA ON)
    find_package(CUDAToolkit REQUIRED)
    add_library(engine_cuda STATIC
        src/cuda_backend.cu
        kernels/embedding.cu kernels/rmsnorm.cu kernels/matmul.cu kernels/matvec.cu
        kernels/rope.cu kernels/attention.cu kernels/elementwise.cu)
    target_include_directories(engine_cuda PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/include
                                                  ${CMAKE_CURRENT_SOURCE_DIR}/kernels)
    target_compile_definitions(engine_cuda PUBLIC ENGINE_WITH_CUDA)
    set_target_properties(engine_cuda PROPERTIES CUDA_ARCHITECTURES "${CMAKE_CUDA_ARCHITECTURES}")
    option(ENGINE_DEBUG_SYNC "Synchronise after every kernel launch (debugging)" OFF)
    if(ENGINE_DEBUG_SYNC)
        target_compile_definitions(engine_cuda PUBLIC ENGINE_DEBUG_SYNC)
    endif()
    target_link_libraries(engine_cuda PUBLIC CUDA::cudart)
    # engine_core's backend factory needs to see ENGINE_WITH_CUDA too.
    target_compile_definitions(engine_core PUBLIC ENGINE_WITH_CUDA)
    target_include_directories(engine_core PUBLIC ${CUDAToolkit_INCLUDE_DIRS})
    target_link_libraries(engine_core PUBLIC engine_cuda)

    # M0/M1 CUDA utilities
    add_executable(vector_add src/vector_add_main.cu)
    set_target_properties(vector_add PROPERTIES CUDA_ARCHITECTURES "${CMAKE_CUDA_ARCHITECTURES}")
    add_executable(stress_runner kernels/stress_runner.cu kernels/stress_compute.cu kernels/stress_memory.cu)
    set_target_properties(stress_runner PROPERTIES CUDA_ARCHITECTURES "${CMAKE_CUDA_ARCHITECTURES}")
else()
    message(STATUS "engine: CUDA unavailable, building CPU reference backend only")
endif()

add_executable(llm src/llm_main.cpp)
target_link_libraries(llm PRIVATE engine_core)
add_executable(llm_ops src/ops_main.cpp)
target_link_libraries(llm_ops PRIVATE engine_core)
