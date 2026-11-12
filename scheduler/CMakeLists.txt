# Scheduler (M4): pure C++17, no CUDA. Policies + decision log + simulator + tests.
add_library(scheduler STATIC src/factory.cpp src/fifo.cpp src/rr.cpp src/cfs.cpp src/eevdf.cpp)
target_include_directories(scheduler PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/include)

add_executable(test_policies tests/test_main.cpp tests/test_common.cpp tests/test_fifo.cpp tests/test_rr.cpp tests/test_cfs.cpp tests/test_eevdf.cpp)
target_link_libraries(test_policies PRIVATE scheduler)
add_test(NAME scheduler_policies COMMAND test_policies)
