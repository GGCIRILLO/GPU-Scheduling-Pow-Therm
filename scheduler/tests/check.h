// check.h - Tiny test harness (no external dependency). Each TEST registers itself;
// main() in test_main.cpp runs all of them and returns non-zero on failure.
#pragma once

#include <cmath>
#include <cstdio>
#include <functional>
#include <sstream>
#include <string>
#include <vector>

namespace check {
struct Case {
    const char* name;
    std::function<void()> fn;
};
inline std::vector<Case>& registry() {
    static std::vector<Case> r;
    return r;
}
struct Registrar {
    Registrar(const char* n, std::function<void()> f) { registry().push_back({n, std::move(f)}); }
};
struct Failure {
    std::string msg;
};
template <typename T>
std::string to_str(const T& v) {
    std::ostringstream s;
    s << v;
    return s.str();
}
inline std::string to_str(const std::vector<int>& v) {
    std::ostringstream s;
    s << "[";
    for (size_t i = 0; i < v.size(); ++i) s << (i ? "," : "") << v[i];
    return s.str() + "]";
}
}  // namespace check

#define TEST(name)                                              \
    static void name();                                         \
    static check::Registrar name##_reg(#name, name);            \
    static void name()

#define CHECK(cond)                                                                                     \
    do {                                                                                                \
        if (!(cond)) throw check::Failure{std::string(__FILE__) + ":" + std::to_string(__LINE__) + ": CHECK(" #cond ")"}; \
    } while (0)

#define CHECK_EQ(a, b)                                                                                     \
    do {                                                                                                   \
        const auto _a = (a);                                                                               \
        const auto _b = (b);                                                                               \
        if (!(_a == _b))                                                                                   \
            throw check::Failure{std::string(__FILE__) + ":" + std::to_string(__LINE__) + ": " #a " == " #b \
                                 " (" + check::to_str(_a) + " vs " + check::to_str(_b) + ")"};             \
    } while (0)

#define CHECK_NEAR(a, b, tol)                                                                              \
    do {                                                                                                   \
        const double _a = (a), _b = (b);                                                                   \
        if (std::fabs(_a - _b) > (tol))                                                                    \
            throw check::Failure{std::string(__FILE__) + ":" + std::to_string(__LINE__) + ": " #a " ~= " #b \
                                 " (" + check::to_str(_a) + " vs " + check::to_str(_b) + ")"};             \
    } while (0)
