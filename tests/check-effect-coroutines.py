#!/usr/bin/env python3
"""Handlers around coroutine suspension: values, multishot and cleanup."""
import argparse
import json
import pathlib
import shutil
import subprocess
import tempfile

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--toolchain', type=pathlib.Path, required=True)
p.add_argument('--case', action='append', default=[])
p.add_argument('--mode', action='append', choices=('source', 'script'))
p.add_argument('--source-option', action='append', default=[])
a = p.parse_args()
tc = a.toolchain.resolve()
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-effect-coroutines-'))
print('Effect coroutine artifacts:', work, flush=True)
shutil.copy2(tc / 'Nemerle.dll', work / 'Nemerle.dll')
shutil.copy2(tc / 'ncc.runtimeconfig.json', work / 'program.runtimeconfig.json')
op = 'effect Ask {def ask():int;}'
start = 'async Run():System.Threading.Tasks.Task[int] {'
finish = '}System.Console.WriteLine(Run().GetAwaiter().GetResult());'
cases = [
    ('await-before-request', op + start +
     'handle {await System.Threading.Tasks.Task.Yield();perform Ask.ask()}'
     'with {Ask.ask(resume)=>resume(42)}' + finish, '42'),
    ('await-after-request', op + start +
     'handle {def value=perform Ask.ask();await System.Threading.Tasks.Task.Yield();value+1}'
     'with {Ask.ask(resume)=>resume(41)}' + finish, '42'),
    ('requests-around-await', op + start +
     'handle {def first=perform Ask.ask();await System.Threading.Tasks.Task.Yield();first+perform Ask.ask()}'
     'with {Ask.ask(resume)=>resume(21)}' + finish, '42'),
    ('multishot-after-await', op + start +
     'handle {await System.Threading.Tasks.Task.Yield();perform Ask.ask()+1}'
     'with {Ask.ask(resume)=>resume(1)+resume(2)}' + finish, '5'),
    ('multishot-before-await', op + start +
     'handle {def value=perform Ask.ask();await System.Threading.Tasks.Task.Yield();value+1}'
     'with {Ask.ask(resume)=>resume(1)+resume(2)}' + finish, '5'),
    ('await-finally', op + 'class Count {public static mutable Value:int=0;}' + start +
     'handle {try {await System.Threading.Tasks.Task.Yield();perform Ask.ask()}'
     'finally {Count.Value++;}} with {Ask.ask(resume)=>resume(42)}' + finish +
     'System.Console.WriteLine(Count.Value);', '42\n1'),
    ('yield-before-request', op + 'Values():System.Collections.Generic.IEnumerable[int] {'
     '_=handle {yield 1;perform Ask.ask()} with {Ask.ask(resume)=>resume(42)};yield 43;}'
     'foreach(value in Values()) System.Console.WriteLine(value);', '1\n43'),
    ('yield-after-request', op + 'Values():System.Collections.Generic.IEnumerable[int] {'
     '_=handle {def value=perform Ask.ask();yield value;value} with {Ask.ask(resume)=>resume(42)};yield 43;}'
     'foreach(value in Values()) System.Console.WriteLine(value);', '42\n43'),
    ('completed-await', op + start +
     'handle {def value=perform Ask.ask();value+await System.Threading.Tasks.Task.FromResult(1)}'
     'with {Ask.ask(resume)=>resume(41)}' + finish, '42'),
    ('await-error-finally', op + 'class Count {public static mutable Value:int=0;}'
     'class ExpectedFailure : System.Exception {}' + start +
     'try {handle {try {def value=perform Ask.ask();'
     'await System.Threading.Tasks.Task.FromException.[int](ExpectedFailure());value}'
     'finally {Count.Value++;}} with {Ask.ask(resume)=>resume(0)}}'
     'catch {| _ is ExpectedFailure => 42}' + finish +
     'System.Console.WriteLine(Count.Value);', '42\n1'),
    ('iterator-dispose', op + 'class Count {public static mutable Value:int=0;}'
     'Values():System.Collections.Generic.IEnumerable[int] {'
     '_=handle {try {yield 1;perform Ask.ask()} finally {Count.Value++;}}'
     'with {Ask.ask(resume)=>resume(42)};}'
     'def iterator=Values().GetEnumerator();_=iterator.MoveNext();'
     'System.Console.WriteLine(iterator.Current);System.Console.WriteLine(Count.Value);'
     'iterator.Dispose();System.Console.WriteLine(Count.Value);', '1\n0\n1'),
    ('async-stream', op +
     'async Values():System.Collections.Generic.IAsyncEnumerable[int] {'
     '_=handle {await System.Threading.Tasks.Task.Yield();def value=perform Ask.ask();'
     'yield value;await System.Threading.Tasks.Task.Yield();value}'
     'with {Ask.ask(resume)=>resume(42)};yield 43;}'
     'async Run():System.Threading.Tasks.Task {'
     'await foreach(value in Values()) System.Console.WriteLine(value);}'
     'Run().GetAwaiter().GetResult();', '42\n43'),
    ('async-stream-dispose', op + 'class Count {public static mutable Value:int=0;}'
     'async Values():System.Collections.Generic.IAsyncEnumerable[int] {'
     '_=handle {try {yield perform Ask.ask();await System.Threading.Tasks.Task.Yield();42}'
     'finally {Count.Value++;}} with {Ask.ask(resume)=>resume(42)};yield 43;}'
     'async Run():System.Threading.Tasks.Task {'
     'def iterator=Values().GetAsyncEnumerator();_=await iterator.MoveNextAsync();'
     'System.Console.WriteLine(iterator.Current);System.Console.WriteLine(Count.Value);'
     'await iterator.DisposeAsync();System.Console.WriteLine(Count.Value);}'
     'Run().GetAwaiter().GetResult();', '42\n0\n1'),
]
unknown = set(a.case) - {row[0] for row in cases}
if unknown:
    p.error('unknown cases: ' + ', '.join(sorted(unknown)))
results = []
for name, text, expected in cases:
    if a.case and name not in a.case:
        continue
    for mode in (a.mode or ('source', 'script')):
        source = work / ('main.n' if mode == 'source' else 'main.ns')
        source.write_text(text + '\n')
        command = (['dotnet', str(tc / 'ncc.exe'), str(source), '-out:' + str(work / 'program.dll'),
                    '-launcher-', '-target-references:' + str(tc / 'references'), '-no-color', *a.source_option]
                   if mode == 'source' else ['dotnet', str(tc / 'nscript.exe'), 'run', str(source), '--no-cache'])
        valid = False
        try:
            built = subprocess.run(command, capture_output=True, text=True, timeout=180)
            diagnostic = built.stdout + built.stderr
            ran = (subprocess.run(['dotnet', str(work / 'program.dll')], capture_output=True, text=True, timeout=30)
                   if mode == 'source' and built.returncode == 0 else built)
            valid = built.returncode == 0 and ran.returncode == 0 and ran.stdout.strip() == expected
            diagnostic += '\nExecution:\n' + ran.stdout + ran.stderr
        except subprocess.TimeoutExpired as error:
            diagnostic = 'Validation deadline exceeded: ' + str(error)
        (work / (name + '-' + mode + '.log')).write_text(diagnostic)
        results.append(dict(case=name, mode=mode, passed=valid, expected=expected))
        (work / 'results.json').write_text(json.dumps(results, indent=2) + '\n')
        print(('PASS:' if valid else 'FAIL:'), name, mode, flush=True)
        if not valid:
            print(diagnostic[:1800], flush=True)
raise SystemExit(any(not row['passed'] for row in results))
