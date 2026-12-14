#!/usr/bin/env python3
# Benchmarks for Kyre, Python and Rust on the same four tasks.
#
#   python3 bench/run.py
#
# Each program times only its own work with its own clock and prints
# "<answer> <milliseconds>". This file runs every program three times, keeps
# the best time, and checks that all three languages give the same answer.
# Every number printed here comes from this script, not from a note.
import json
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
BIN = os.path.join(ROOT, "bench", "bin")
HOME = os.path.expanduser("~")
TASKS = ["loop", "fib", "sieve", "wordfreq"]
RUNS = 5


def sh(cmd, env=None, stdin_text=None):
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                          env=env, timeout=900, input=stdin_text)


def run_ms(cmd, env=None):
    """Run once. Return (answer, milliseconds the program reported)."""
    res = sh(cmd, env, stdin_text="1000000\n")
    if res.returncode != 0:
        print("FAILED: %s\n%s\n%s" % (" ".join(cmd), res.stdout, res.stderr))
        sys.exit(1)
    parts = res.stdout.split()
    if len(parts) != 2:
        print("FAILED: %s printed %r" % (" ".join(cmd), res.stdout))
        sys.exit(1)
    return parts[0], float(parts[1])


def build_ms(cmd, env=None):
    import time
    t0 = time.perf_counter()
    res = sh(cmd, env)
    t1 = time.perf_counter()
    if res.returncode != 0:
        print("FAILED: %s\n%s\n%s" % (" ".join(cmd), res.stdout, res.stderr))
        sys.exit(1)
    return (t1 - t0) * 1000.0


def size(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as fh:
        txt = fh.read()
    return len(txt), txt.count("\n")


def main():
    os.makedirs(BIN, exist_ok=True)
    env = dict(os.environ)
    env["PATH"] = os.path.join(HOME, ".cargo", "bin") + ":" + env.get("PATH", "")
    rustc = shutil.which("rustc", path=env["PATH"])
    if not rustc:
        print("no rustc found; install Rust to compare against it")
        return 1

    # cold builds: drop the Kyre build cache first
    shutil.rmtree(os.path.join(HOME, ".cache", "kyre"), ignore_errors=True)

    results = []
    for task in TASKS:
        ksrc = os.path.join("bench", task + ".kyre")
        psrc = os.path.join("bench", task + ".py")
        rsrc = os.path.join("bench", task + ".rs")
        kbin = os.path.join(BIN, task + ".kyre.bin")
        rbin = os.path.join(BIN, task + ".rust.bin")

        kbuild = build_ms([os.path.join(ROOT, "kyre"), "build", ksrc, "-o", kbin], env)
        rbuild = build_ms([rustc, "-C", "opt-level=3", "-C", "target-cpu=native",
                           rsrc, "-o", rbin], env)

        k_ans, k_ms = run_ms([kbin], env)
        p_ans, p_ms = run_ms([sys.executable, psrc], env)
        r_ans, r_ms = run_ms([rbin], env)
        for _ in range(RUNS - 1):
            k_ms = min(k_ms, run_ms([kbin], env)[1])
            p_ms = min(p_ms, run_ms([sys.executable, psrc], env)[1])
            r_ms = min(r_ms, run_ms([rbin], env)[1])

        same = (k_ans == p_ans == r_ans)
        kc, kl = size(ksrc)
        pc, pl = size(psrc)
        rc, rl = size(rsrc)
        results.append(dict(task=task, same=same, answer=k_ans,
                            kyre_ms=round(k_ms, 3), py_ms=round(p_ms, 3), rust_ms=round(r_ms, 3),
                            kyre_build_ms=round(kbuild, 1), rust_build_ms=round(rbuild, 1),
                            kyre_chars=kc, kyre_lines=kl, py_chars=pc, py_lines=pl,
                            rust_chars=rc, rust_lines=rl))
        print("%-9s same answer: %-5s  kyre %9.3f ms   python %9.3f ms   rust %9.3f ms" %
              (task, same, k_ms, p_ms, r_ms))

    print()
    print("| task | Kyre ms | Python ms | Rust ms | Python / Kyre | Kyre / Rust |")
    print("|---|---|---|---|---|---|")
    for r in results:
        print("| %s | %.3f | %.3f | %.3f | %.1fx | %.2fx |" %
              (r["task"], r["kyre_ms"], r["py_ms"], r["rust_ms"],
               r["py_ms"] / r["kyre_ms"], r["kyre_ms"] / max(r["rust_ms"], 0.001)))
    print()
    print("| task | Kyre chars | Python chars | Kyre shorter by | Kyre lines | Python lines | Rust chars |")
    print("|---|---|---|---|---|---|---|")
    for r in results:
        print("| %s | %d | %d | %.1f%% | %d | %d | %d |" %
              (r["task"], r["kyre_chars"], r["py_chars"],
               100.0 * (r["py_chars"] - r["kyre_chars"]) / r["py_chars"],
               r["kyre_lines"], r["py_lines"], r["rust_chars"]))
    print()
    print("| build from cold (same program) | Kyre ms | Rust ms |")
    print("|---|---|---|")
    for r in results:
        print("| %s | %.1f | %.1f |" % (r["task"], r["kyre_build_ms"], r["rust_build_ms"]))

    tot_k = sum(r["kyre_chars"] for r in results)
    tot_p = sum(r["py_chars"] for r in results)
    print("\ntotal source: Kyre %d chars, Python %d chars, %.1f%% shorter" %
          (tot_k, tot_p, 100.0 * (tot_p - tot_k) / tot_p))

    with open(os.path.join(ROOT, "bench", "results.json"), "w") as fh:
        json.dump(results, fh, indent=2)
    print("written to bench/results.json")
    if not all(r["same"] for r in results):
        print("WARNING: answers differ between languages")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
