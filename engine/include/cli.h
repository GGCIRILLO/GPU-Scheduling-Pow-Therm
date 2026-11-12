// cli.h - Minimal "--key value" argument parser shared by the engine executables.
#pragma once

#include <map>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

namespace engine {

class Args {
public:
    Args(int argc, char** argv) {
        for (int i = 1; i < argc; ++i) {
            std::string k = argv[i];
            if (k.rfind("--", 0) != 0) throw std::runtime_error("unexpected argument: " + k);
            k = k.substr(2);
            if (i + 1 < argc && std::string(argv[i + 1]).rfind("--", 0) != 0)
                kv_[k] = argv[++i];
            else
                kv_[k] = "1";  // boolean flag
        }
    }
    bool has(const std::string& k) const { return kv_.count(k) > 0; }
    std::string str(const std::string& k, const std::string& def = "") const {
        auto it = kv_.find(k);
        return it == kv_.end() ? def : it->second;
    }
    std::string required(const std::string& k) const {
        if (!has(k)) throw std::runtime_error("missing required argument --" + k);
        return kv_.at(k);
    }
    long long integer(const std::string& k, long long def) const { return has(k) ? std::stoll(kv_.at(k)) : def; }
    double real(const std::string& k, double def) const { return has(k) ? std::stod(kv_.at(k)) : def; }

private:
    std::map<std::string, std::string> kv_;
};

inline std::vector<std::string> split(const std::string& s, char sep) {
    std::vector<std::string> out;
    std::stringstream ss(s);
    std::string item;
    while (std::getline(ss, item, sep))
        if (!item.empty()) out.push_back(item);
    return out;
}

}  // namespace engine
