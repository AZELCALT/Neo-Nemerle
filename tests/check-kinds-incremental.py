#!/usr/bin/env python3
"""Rebuild inferred constructor access requirements and consume only DLL metadata."""
import argparse
import os
import pathlib
import shutil
import subprocess
import tempfile

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--toolchain', type=pathlib.Path, required=True)
args = parser.parse_args()
tc = args.toolchain.resolve()
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-kinds-incremental-'))
print('Incremental kind artifacts:', work, flush=True)
shutil.copy2(tc / 'Nemerle.dll', work / 'Nemerle.dll')
shutil.copy2(tc / 'ncc.runtimeconfig.json', work / 'program.runtimeconfig.json')
scheme = work / 'scheme.n'
caller = work / 'caller.n'
library = work / 'access.dll'
common = ['-launcher-', '-target-references:' + str(tc / 'references'), '-no-color']
command = ['dotnet', str(tc / 'ncc.exe'), str(scheme), str(caller),
           '-target:library', '-out:' + str(library),
           '-incremental:' + str(work / 'state'), *common]
caller.write_text('using scheme;using System.Collections.Generic;'
                  'public Read():int {mutable values=List.[int]();'
                  'values.Add(42);values.Add(43);First(values)}\n')


def build(index, success=True):
    scheme.write_text('pseudo F,T;public First(values:F[T]):T {values[' + index + ']}\n')
    result = subprocess.run(command, cwd=work,
                            env=dict(os.environ, NEMERLE_INCREMENTAL_DEBUG='1'),
                            capture_output=True, text=True, timeout=180)
    diagnostic = result.stdout + result.stderr
    assert 'internal compiler error' not in diagnostic.lower(), diagnostic
    assert (result.returncode == 0) == success, diagnostic
    return diagnostic


def consume(expected):
    # No source repair: the consumer sees the constructor witness and generated
    # adapters only through the just-built assembly and its metadata.
    scheme.rename(work / 'scheme.source')
    caller.rename(work / 'caller.source')
    try:
        main = work / 'main.n'
        main.write_text('using caller;System.Console.WriteLine(Read());\n')
        result = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(main),
                                 '-r:' + str(library), '-out:' + str(work / 'program.dll'), *common],
                                capture_output=True, text=True, timeout=180)
        assert result.returncode == 0, result.stdout + result.stderr
        ran = subprocess.run(['dotnet', str(work / 'program.dll')],
                             capture_output=True, text=True, timeout=30)
        assert ran.returncode == 0 and ran.stdout.strip() == expected, ran.stdout + ran.stderr
    finally:
        (work / 'scheme.source').rename(scheme)
        (work / 'caller.source').rename(caller)


build('0')
consume('42')
build('0')
consume('42')
print('PASS: unchanged incremental build preserves constructor adapters in a DLL', flush=True)
build('1')
consume('43')
print('PASS: changed access body updates an unchanged caller and DLL-only execution', flush=True)
build('"key"', success=False)
print('PASS: changed access profile rejects the unchanged incompatible native constructor', flush=True)
build('0')
consume('42')
print('PASS: restoring a compatible profile rebuilds valid constructor access', flush=True)
