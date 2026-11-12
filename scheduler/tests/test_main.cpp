#include <cstdio>

#include "check.h"

int main() {
    int failed = 0;
    for (const auto& c : check::registry()) {
        try {
            c.fn();
            std::printf("[ OK ] %s\n", c.name);
        } catch (const check::Failure& f) {
            std::printf("[FAIL] %s\n       %s\n", c.name, f.msg.c_str());
            ++failed;
        } catch (const std::exception& e) {
            std::printf("[FAIL] %s\n       exception: %s\n", c.name, e.what());
            ++failed;
        }
    }
    std::printf("%zu tests, %d failed\n", check::registry().size(), failed);
    return failed ? 1 : 0;
}
