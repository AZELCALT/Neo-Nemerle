#!/usr/bin/env python3
"""Exercise effect inference on a large generated higher-order method."""
import argparse
import pathlib
import shutil
import subprocess
import tempfile
import time

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--toolchain', type=pathlib.Path, required=True)
p.add_argument('--calls', type=int, default=2000)
a = p.parse_args()
tc = a.toolchain.resolve()
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-effect-scaling-'))
print('Effect scaling artifacts:', work, flush=True)
source = work / 'main.n'
source.write_text('Many(f:int->void):int {\n' + 'f(0);\n' * a.calls +
                  '42\n}\nAnswer():int \\ effect{} { Many(_=>()) }\nSystem.Console.WriteLine(Answer());\n')
started = time.monotonic()
compiled = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(source), '-out:' + str(work / 'checks.dll'),
                           '-launcher-', '-target-references:' + str(tc / 'references'), '-no-color'],
                          capture_output=True, text=True, timeout=180)
elapsed = time.monotonic() - started
assert compiled.returncode == 0, compiled.stdout + compiled.stderr
shutil.copy2(tc / 'Nemerle.dll', work / 'Nemerle.dll')
shutil.copy2(tc / 'ncc.runtimeconfig.json', work / 'checks.runtimeconfig.json')
run = subprocess.run(['dotnet', str(work / 'checks.dll')], capture_output=True, text=True, timeout=30)
assert run.returncode == 0 and run.stdout.strip() == '42', run.stdout + run.stderr
print(f'PASS: {a.calls} callback calls inferred and executed; compilation {elapsed:.2f}s', flush=True)
