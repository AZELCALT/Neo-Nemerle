#!/usr/bin/env python3
"""Compile and execute generated-language runtime contracts with a chosen toolchain."""
import argparse
import pathlib
import shutil
import subprocess
import tempfile

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--toolchain', type=pathlib.Path, required=True)
p.add_argument('--compile-timeout', type=int, default=300,
               help='seconds per source or packaged runtime compilation (default: 300)')
a = p.parse_args()
if a.compile_timeout <= 0:
    p.error('--compile-timeout must be positive')
tc = a.toolchain.resolve()
repo = pathlib.Path(__file__).resolve().parents[1]
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-language-runtime-'))
print('Runtime artifacts:', work, flush=True)
shutil.copy2(tc / 'Nemerle.dll', work / 'Nemerle.dll')
for fixture, runtime in [('generic_access_registry', 'generic_access_runtime'),
                         ('effect_runtime_checks', 'effect_runtime'),
                         ('ownership_transfer_checks', 'ownership_runtime'),
                         ('synchronization_runtime_checks', 'synchronization_runtime')]:
    output = work / (fixture + '.dll')
    command = ['dotnet', str(tc / 'ncc.exe'), str(repo / 'tests' / (fixture + '.n')),
               str(repo / 'lib/Nemerle' / (runtime + '.n')), '-source-root:' + str(repo),
               '-main:tests.' + fixture, '-out:' + str(output), '-launcher-',
               '-target-references:' + str(tc / 'references'), '-no-color']
    result = subprocess.run(command, capture_output=True, text=True, timeout=a.compile_timeout)
    assert result.returncode == 0, result.stdout + result.stderr
    shutil.copy2(tc / 'ncc.runtimeconfig.json', output.with_suffix('.runtimeconfig.json'))
    result = subprocess.run(['dotnet', str(output)], capture_output=True, text=True, timeout=30)
    assert result.returncode == 0 and 'checks passed' in result.stdout, result.stdout + result.stderr
    print('PASS:', fixture, flush=True)
    # Also exercise the actual packaged runtime, not only a recompilation of its
    # support source under the fixture's source root.
    packaged = work / (fixture + '.n')
    packaged.write_text((repo / 'tests' / (fixture + '.n')).read_text().replace('using lib.Nemerle.', 'using Nemerle.'))
    result = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(packaged), '-main:' + fixture,
                             '-out:' + str(output), '-launcher-',
                             '-target-references:' + str(tc / 'references'), '-no-color'],
                            capture_output=True, text=True, timeout=a.compile_timeout)
    assert result.returncode == 0, result.stdout + result.stderr
    result = subprocess.run(['dotnet', str(output)], capture_output=True, text=True, timeout=30)
    assert result.returncode == 0 and 'checks passed' in result.stdout, result.stdout + result.stderr
    print('PASS:', fixture, 'packaged runtime', flush=True)
