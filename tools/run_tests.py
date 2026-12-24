#!/usr/bin/env python3
"""Builds tests/dsp_test.cpp with the SDK's zig (native) and runs its groups side by side. Exit code 1 if any fails.
    python tools/run_tests.py [group ...]      -v prints every line, not only failures
"""
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
SDK = os.path.abspath(os.environ.get("MPC_SDK") or os.path.join(PROJ, "..", ".."))
GROUPS = ["ceiling", "cell", "meter", "bent", "robust", "programs"]


def compiler():
    for py in (os.path.join(SDK, ".sdk-tools", "zigenv", "Scripts", "python.exe"),
               os.path.join(SDK, ".sdk-tools", "zigenv", "bin", "python")):
        if os.path.isfile(py):
            return [py, "-m", "ziglang", "c++"]
    sys.exit("No zig in %s/.sdk-tools: run `python tools/build.py examples/SimpleSynth` in the SDK once to install it." % SDK)


def main():
    verbose = "-v" in sys.argv
    groups = [a for a in sys.argv[1:] if a in GROUPS] or GROUPS
    os.makedirs(os.path.join(PROJ, "build"), exist_ok=True)
    exe = os.path.join(PROJ, "build", "dsp_test" + (".exe" if os.name == "nt" else ""))
    subprocess.check_call(compiler() + ["-std=c++17", "-O2", "-Wall", "-Wextra", "-Wshadow", "-Werror", "-I" + os.path.join(PROJ, "src"),
                                        "-I" + os.path.join(SDK, "framework"), os.path.join(PROJ, "tests", "dsp_test.cpp"), "-o", exe])
    with ThreadPoolExecutor(min(4, len(groups))) as pool:
        runs = list(pool.map(lambda g: subprocess.run([exe, g], capture_output=True, text=True), groups))
    for r in runs:
        for line in r.stdout.splitlines():
            if verbose or not line.startswith("ok"):
                print(line)
    sys.exit(1 if any(r.returncode for r in runs) else 0)


if __name__ == "__main__":
    main()
