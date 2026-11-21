#!/usr/bin/env python3
"""Check symbolic effect inclusion against independent exhaustive truth tables."""
import argparse
import pathlib
import shutil
import subprocess
import tempfile

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--toolchain', type=pathlib.Path, required=True)
a = p.parse_args()
tc = a.toolchain.resolve()
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-effect-formulas-'))
print('Effect formula artifacts:', work, flush=True)
for dependency in tc.glob('*.dll'):
    shutil.copy2(dependency, work / dependency.name)
shutil.copy2(tc / 'ncc.runtimeconfig.json', work / 'checks.runtimeconfig.json')
source = pathlib.Path(__file__).with_name('effect_formula_checks.n')
compiled = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(source),
                           '-r:' + str(tc / 'Nemerle.Compiler.dll'),
                           '-target-references:' + str(tc / 'references'),
                           '-out:' + str(work / 'checks.dll'), '-launcher-', '-no-color'],
                          capture_output=True, text=True, timeout=120)
assert compiled.returncode == 0, compiled.stdout + compiled.stderr
run = subprocess.run(['dotnet', str(work / 'checks.dll')], capture_output=True, text=True, timeout=60)
assert run.returncode == 0 and run.stdout.strip() == 'effect formulas ok', run.stdout + run.stderr
print('PASS: effect set identities, hierarchy masks, exclusion, open universe, and symbolic inclusion', flush=True)
