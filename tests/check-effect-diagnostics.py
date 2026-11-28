#!/usr/bin/env python3
"""Late effect-lowering errors must fail source and script compilation."""
import argparse
import pathlib
import subprocess
import tempfile

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--toolchain', type=pathlib.Path, required=True)
args = parser.parse_args()
tc = args.toolchain.resolve()
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-effect-diagnostics-'))
print('Effect diagnostic artifacts:', work, flush=True)
text = ('using Nemerle.Imperative;effect Ask {def ask():int;}'
        'Run():int {def Read(value:ref int):int {value+perform Ask.ask()}'
        'mutable value=40;handle {Read(ref value)}'
        'with {Ask.ask(resume)=>resume(2)}}System.Console.WriteLine(Run());\n')
source = work / 'main.n'
source.write_text(text)
for label, flags in [('default', []), ('serial', ['-parallel-'])]:
    result = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(source),
                             '-out:' + str(work / (label + '.dll')), '-launcher-',
                             '-target-references:' + str(tc / 'references'), '-no-color', *flags],
                            capture_output=True, text=True, timeout=180)
    diagnostic = result.stdout + result.stderr
    (work / (label + '.log')).write_text(diagnostic)
    assert 'internal compiler error' not in diagnostic.lower(), diagnostic
    assert 'ref/out storage lease' in diagnostic, diagnostic
    assert result.returncode != 0, ('late effect error returned success', label, diagnostic)
    print('PASS: late ref/out diagnostic fails', label, 'compilation', flush=True)

script = work / 'main.ns'
script.write_text(text)
result = subprocess.run(['dotnet', str(tc / 'nscript.exe'), 'run', str(script), '--no-cache'],
                        capture_output=True, text=True, timeout=180)
diagnostic = result.stdout + result.stderr
assert 'internal compiler error' not in diagnostic.lower(), diagnostic
assert result.returncode != 0 and 'ref/out storage lease' in diagnostic, diagnostic
print('PASS: script rejects late effect errors before executing the artifact', flush=True)
