#!/usr/bin/env python3
"""Exercise compiler-generated snapshot/access helpers inside source handlers."""
import argparse
import pathlib
import shutil
import subprocess
import tempfile

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--toolchain', type=pathlib.Path, required=True)
args = parser.parse_args()
tc = args.toolchain.resolve()
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-facilities-composition-'))
print('Facility composition artifacts:', work, flush=True)
shutil.copy2(tc / 'Nemerle.dll', work / 'Nemerle.dll')
shutil.copy2(tc / 'ncc.runtimeconfig.json', work / 'program.runtimeconfig.json')
snapshot = ('effect Ask {def ask():int;} class Data {public mutable Value:int=41;} '
            'Answer():int {def value=Data();def image=copy value;'
            'handle {perform Ask.ask()+image.Value} with {Ask.ask(resume)=>')
cases = [
    ('async-local-handler',
     'effect Ask {def ask():int;}'
     'async Run():System.Threading.Tasks.Task[int] {'
     'await System.Threading.Tasks.Task.Yield();'
     'handle {perform Ask.ask()+1} with {Ask.ask(resume)=>resume(41)}}'
     'System.Console.WriteLine(Run().GetAwaiter().GetResult());', '42'),
    ('iterator-local-handler',
     'effect Ask {def ask():int;}'
     'Values():System.Collections.Generic.IEnumerable[int] {'
     'yield (handle {perform Ask.ask()} with {Ask.ask(resume)=>resume(42)});yield 43;}'
     'foreach(value in Values()) System.Console.WriteLine(value);', '42\n43'),
    ('async-closed-handler',
     'effect Ask {def ask():int;}'
     'Answer():int {handle {perform Ask.ask()} with {Ask.ask(resume)=>resume(42)}}'
     'async Run():System.Threading.Tasks.Task[int] {'
     'await System.Threading.Tasks.Task.Yield();Answer()}'
     'System.Console.WriteLine(Run().GetAwaiter().GetResult());', '42'),
    ('iterator-closed-handler',
     'effect Ask {def ask():int;}'
     'Answer():int {handle {perform Ask.ask()} with {Ask.ask(resume)=>resume(42)}}'
     'Values():System.Collections.Generic.IEnumerable[int] {yield Answer();yield Answer()+1;}'
     'foreach(value in Values()) System.Console.WriteLine(value);', '42\n43'),
    ('snapshot-handler', snapshot + 'resume(1)}} System.Console.WriteLine(Answer());', '42'),
    ('snapshot-multishot', snapshot + 'resume(0)+resume(1)}} System.Console.WriteLine(Answer());', '83'),
    ('higher-kind-handler',
     'using System.Collections.Generic;effect Ask {def ask():int;}'
     'pseudo F,T;First(values:F[T]):T {values[0]} '
     'Answer():int {def values=List.[int]();values.Add(41);'
     'handle {perform Ask.ask()+First(values)} with {Ask.ask(resume)=>resume(1)}} '
     'System.Console.WriteLine(Answer());', '42'),
]
for name, text, expected in cases:
    source = work / 'main.n'
    source.write_text(text + '\n')
    built = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(source),
                            '-out:' + str(work / 'program.dll'), '-launcher-',
                            '-target-references:' + str(tc / 'references'), '-no-color'],
                           capture_output=True, text=True, timeout=120)
    assert built.returncode == 0, (name, built.stdout, built.stderr)
    ran = subprocess.run(['dotnet', str(work / 'program.dll')], capture_output=True, text=True, timeout=30)
    assert ran.returncode == 0 and ran.stdout.strip() == expected, (name, ran.stdout, ran.stderr)
    print('PASS:', name, 'as source', flush=True)
    if (tc / 'nscript.exe').exists():
        script = work / 'check.ns'
        script.write_text(text + '\n')
        ran = subprocess.run(['dotnet', str(tc / 'nscript.exe'), '--cache-dir', str(work / 'cache'),
                              'run', str(script)], capture_output=True, text=True, timeout=120)
        assert ran.returncode == 0 and ran.stdout.strip() == expected, (name, 'script', ran.stdout, ran.stderr)
        print('PASS:', name, 'as script', flush=True)
