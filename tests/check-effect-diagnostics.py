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
text = ('effect Ask {def ask():int;}\n'
        'class Box {public this() {_=perform Ask.ask();}}\n'
        'System.Console.WriteLine(42);\n')
expected = 'this resumable signature needs an effect-aware construction or ref/out boundary'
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
    assert expected in diagnostic, diagnostic
    assert result.returncode != 0, ('late effect error returned success', label, diagnostic)
    print('PASS: late constructor diagnostic fails', label, 'compilation', flush=True)

script = work / 'main.ns'
script.write_text(text)
result = subprocess.run(['dotnet', str(tc / 'nscript.exe'), 'run', str(script), '--no-cache'],
                        capture_output=True, text=True, timeout=180)
diagnostic = result.stdout + result.stderr
assert 'internal compiler error' not in diagnostic.lower(), diagnostic
assert result.returncode != 0 and expected in diagnostic, diagnostic
assert not result.stdout.strip(), ('script executed despite the late diagnostic', result.stdout)
print('PASS: script rejects late effect errors before executing the artifact', flush=True)
