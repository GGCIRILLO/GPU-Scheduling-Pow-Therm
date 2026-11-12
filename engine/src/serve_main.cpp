// serve_main.cpp - Multi-request run under a scheduling policy (M3, T3.4/T3.5).
//
//   serve --model W.bin --workload W.csv --policy fifo|rr|cfs|eevdf
//         [--backend cpu|cuda] [--device 0] [--max-concurrent 8] [--max-ctx N]
//         [--prefill-chunk 64] [--decode-tokens 1] [--eos -1]
//         [--rr-quantum 16] [--cfs-min-granularity 4] [--cfs-sched-latency 32]
//         [--eevdf-slice 16] [--eevdf-run-to-parity 1]
//         [--out-dir results/raw] [--run-id NAME]
//
// Workload CSV (written by the workload generator / tests), header required:
//   id,arrival_s,max_new_tokens,weight,slice,prompt_ids
//   0,0.0,64,1.0,0,1 9038 2501 263 931        <- prompt_ids space separated
// Outputs (never overwritten; the run fails if a file exists):
//   <out-dir>/<run-id>_requests.csv   per-request metrics + output ids  (T3.5)
//   <out-dir>/<run-id>_steps.csv      one row per executed step
//   <out-dir>/<run-id>_decisions.csv  one row per scheduling decision   (T4.7)
// Each file starts with '#' comment lines holding the run configuration.
// A JSON summary is printed on stdout.
#include <cstdio>
#include <fstream>
#include <iostream>
#include <sstream>

#include "backend.h"
#include "cli.h"
#include "dispatcher.h"
#include "executor.h"
#include "model.h"

using namespace engine;

static std::vector<InferenceRequest> load_workload(const std::string& path, int eos) {
    std::ifstream f(path);
    if (!f) throw std::runtime_error("cannot open workload " + path);
    std::string line;
    std::vector<InferenceRequest> reqs;
    bool header = false;
    int lineno = 0;
    while (std::getline(f, line)) {
        ++lineno;
        if (!line.empty() && line.back() == '\r') line.pop_back();
        if (line.empty() || line[0] == '#') continue;
        if (!header) {
            if (line != "id,arrival_s,max_new_tokens,weight,slice,prompt_ids")
                throw std::runtime_error("workload: bad header, expected id,arrival_s,max_new_tokens,weight,slice,prompt_ids");
            header = true;
            continue;
        }
        std::vector<std::string> col;
        std::stringstream ss(line);
        for (std::string c; std::getline(ss, c, ',');) col.push_back(c);
        if (col.size() != 6) throw std::runtime_error("workload line " + std::to_string(lineno) + ": expected 6 columns");
        InferenceRequest r;
        r.id = std::stoi(col[0]);
        r.arrival_time = std::stod(col[1]);
        r.max_new_tokens = std::stoi(col[2]);
        r.weight = std::stod(col[3]);
        r.slice = std::stod(col[4]);
        r.eos = eos;
        std::stringstream ids(col[5]);
        for (int v; ids >> v;) r.prompt.push_back(v);
        reqs.push_back(std::move(r));
    }
    if (reqs.empty()) throw std::runtime_error("workload " + path + " has no requests");
    return reqs;
}

static std::ofstream open_new(const std::string& path) {
    if (std::ifstream(path).good()) throw std::runtime_error("refusing to overwrite existing file " + path);
    std::ofstream f(path);
    if (!f) throw std::runtime_error("cannot create " + path);
    return f;
}

int main(int argc, char** argv) {
    try {
        Args a(argc, argv);
        const HostWeights hw = load_weights(a.required("model"));
        const int eos = (int)a.integer("eos", -1);
        auto reqs = load_workload(a.required("workload"), eos);
        for (const auto& r : reqs)
            for (int t : r.prompt)
                if (t < 0 || t >= hw.cfg.vocab_size)
                    throw std::runtime_error("request " + std::to_string(r.id) + ": token id out of vocabulary");

        const std::string policy_name = a.required("policy");
        sched::PolicyConfig pc;
        pc.rr_quantum = a.real("rr-quantum", pc.rr_quantum);
        pc.cfs_min_granularity = a.real("cfs-min-granularity", pc.cfs_min_granularity);
        pc.cfs_sched_latency = a.real("cfs-sched-latency", pc.cfs_sched_latency);
        pc.eevdf_default_slice = a.real("eevdf-slice", pc.eevdf_default_slice);
        pc.eevdf_run_to_parity = a.integer("eevdf-run-to-parity", pc.eevdf_run_to_parity ? 1 : 0) != 0;
        auto policy = sched::make_policy(policy_name, pc);

        const int max_conc = (int)a.integer("max-concurrent", 8);
        const int max_ctx = (int)a.integer("max-ctx", hw.cfg.max_seq_len);
        const int chunk = (int)a.integer("prefill-chunk", 64);
        const int dec = (int)a.integer("decode-tokens", 1);
        const std::string out_dir = a.str("out-dir", "results/raw");
        const std::string run_id = a.str("run-id", "run_" + policy_name);

        auto be = make_backend(a.str("backend", "cpu"), (int)a.integer("device", 0));
        Model model(*be, hw, chunk);
        KvCachePool pool(*be, hw.cfg, max_conc, max_ctx);
        StepExecutor exec(model, pool, chunk, dec);

        std::ostringstream meta;
        meta << "# run_id=" << run_id << "\n# policy=" << policy_name << "\n# backend=" << be->name()
             << "\n# model=" << a.required("model") << "\n# workload=" << a.required("workload")
             << "\n# max_concurrent=" << max_conc << "\n# max_ctx=" << max_ctx << "\n# prefill_chunk=" << chunk
             << "\n# decode_tokens=" << dec << "\n# eos=" << eos << "\n# rr_quantum=" << pc.rr_quantum
             << "\n# cfs_min_granularity=" << pc.cfs_min_granularity << "\n# cfs_sched_latency=" << pc.cfs_sched_latency
             << "\n# eevdf_slice=" << pc.eevdf_default_slice << "\n# eevdf_run_to_parity=" << pc.eevdf_run_to_parity
             << "\n# time_unit=seconds since run start (steady_clock)\n";

        const std::string base = out_dir + "/" + run_id;
        auto f_req = open_new(base + "_requests.csv");
        auto f_steps = open_new(base + "_steps.csv");
        auto f_dec = open_new(base + "_decisions.csv");
        f_dec << meta.str();
        sched::DecisionLog log(f_dec);

        Dispatcher disp(exec, pool, *policy, &log);
        const RunSummary sum = disp.run(reqs);

        f_req << meta.str();
        write_requests_csv(f_req, reqs);
        f_steps << meta.str();
        write_steps_csv(f_steps, disp.steps());
        std::cout << summary_json(sum) << std::endl;
        return 0;
    } catch (const std::exception& e) {
        std::fprintf(stderr, "serve: error: %s\n", e.what());
        return 1;
    }
}
