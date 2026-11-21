#!/usr/bin/env python3
"""Logical references share storage, flow facts, capture, and ownership identity."""
import argparse
import pathlib
import shutil
import subprocess
import tempfile

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--toolchain', type=pathlib.Path, required=True)
p.add_argument('--case', action='append', default=[])
a = p.parse_args()
tc = a.toolchain.resolve()
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-cell-references-'))
print('Cell reference artifacts:', work, flush=True)
shutil.copy2(tc / 'Nemerle.dll', work / 'Nemerle.dll')
shutil.copy2(tc / 'ncc.runtimeconfig.json', work / 'program.runtimeconfig.json')
cases = [
    ('scalar', 'mutable value:int=41; def view=ref value; value=42; System.Console.WriteLine(view); view=43; System.Console.WriteLine(value);', '42\n43', None),
    ('typed-scalar', 'mutable value:int=41; def view:int=ref value; value=42; System.Console.WriteLine(view); view=43; System.Console.WriteLine(value);', '42\n43', None),
    ('typed-mutable-alias', 'mutable value:int=41; mutable view:int=ref value; view=42; System.Console.WriteLine(value);', '42', None),
    ('typed-inferred-cell', 'mutable value=41; def view:int=ref value; view=42; System.Console.WriteLine(value);', '42', None),
    ('typed-uninitialized', 'mutable value; def view:int=ref value; view=42; System.Console.WriteLine(value);', '42', None),
    ('typed-uninitialized-read', 'mutable value; def view:int=ref value; System.Console.WriteLine(view);', None, 'NotYet'),
    ('typed-generic', 'def Read[T](value:T):T {mutable cell:T=value; def view:T=ref cell; view} System.Console.WriteLine(Read(42));', '42', None),
    ('typed-chain', 'mutable value:int=41; def first:int=ref value; def second:int=ref first; second=42; System.Console.WriteLine(value);', '42', None),
    ('typed-closure', 'mutable value:int=41; def view:int=ref value; def read():int {view} value=42; System.Console.WriteLine(read());', '42', None),
    ('typed-array', 'mutable value:array[int]=array[41]; def view:array[int]=ref value; value=array[42]; System.Console.WriteLine(view[0]);', '42', None),
    ('typed-span', 'def data=array[41]; mutable value:System.Span[int]=System.Span.[int](data); def view:System.Span[int]=ref value; view[0]=42; System.Console.WriteLine(data[0]);', '42', None),
    ('typed-immutable-write', 'def value:int=41; def view:int=ref value; view=42;', None, 'read-only'),
    ('typed-widening', 'mutable value:string="text"; def view:object=ref value;', None, 'exactly match its source cell type'),
    ('typed-narrowing', 'mutable value:object="text"; def view:string=ref value;', None, 'exactly match its source cell type'),
    ('typed-changing-cell', 'mutable value=41; def view:int=ref value; value="text"; System.Console.WriteLine(value);', None, 'stable cell type'),
    ('typed-changing-closure', 'mutable value=41; def read():int {def view:int=ref value; view} value="text"; System.Console.WriteLine(read());', None, 'stable cell type'),
    ('typed-owned-move', 'decl value[Owner]:array[int]=array[42]; def view:array[int]=ref value; decl moved[Owner]:array[int]=value; System.Console.WriteLine(view[0]);', None, 'moved'),
    ('typed-shared-write', 'decl value[Owner]:array[int]=array[42]; {decl loan[Reader]:array[int]=value; def view:array[int]=ref loan; view[0]=43;}', None, 'shared'),
    ('flow-types', 'mutable value=41; def view=ref value; value="abcd"; System.Console.WriteLine(view.Length); view=42; System.Console.WriteLine(value+0);', '4\n42', None),
    ('chain', 'mutable value=41; def first=ref value; def second=ref first; second=42; System.Console.WriteLine(first); System.Console.WriteLine(value);', '42\n42', None),
    ('closure', 'mutable value:int=41; def view=ref value; def read():int {view} value=42; System.Console.WriteLine(read());', '42', None),
    ('deferred-closure', 'mutable value:int=41; def view=ref value; def read=fun():int {view}; value=42; System.Console.WriteLine(read());', '42', None),
    ('scope', 'mutable value=41; {def view=ref value; view=42;} System.Console.WriteLine(value);', '42', None),
    ('uninitialized', 'mutable value; def view=ref value; view=42; System.Console.WriteLine(value);', '42', None),
    ('uninitialized-read', 'mutable value; def view=ref value; System.Console.WriteLine(view);', None, 'NotYet'),
    ('array', 'mutable value=array[41]; def view=ref value; value=array[42]; System.Console.WriteLine(view[0]); view[0]=43; System.Console.WriteLine(value[0]);', '42\n43', None),
    ('immutable', 'def value=41; def view=ref value; view=42;', None, 'read-only'),
    ('owned-move', 'decl value[Owner]:array[int]=array[42]; def view=ref value; decl moved[Owner]:array[int]=value; System.Console.WriteLine(view[0]);', None, 'moved'),
    ('shared-write', 'decl value[Owner]:array[int]=array[42]; {decl loan[Reader]:array[int]=value; def view=ref loan; view[0]=43;}', None, 'shared'),
    ('owned-cell', 'decl value[Owner]:array[int]=array[41]; def view=ref value; view=array[42]; System.Console.WriteLine(value[0]);', '42', None),
    ('borrow-source-cell', 'decl value[Owner]:array[int]=array[42]; def view=ref value; {decl loan[Reader]:array[int]=view; System.Console.WriteLine(loan[0]);}', '42', None),
    ('not-a-cell', 'def view=ref array[42];', None, 'local cell'),
    ('managed-ref-parameter', 'def Read(value:ref int):int {def view=ref value; view} mutable value:int=42; System.Console.WriteLine(Read(ref value));', '42', None),
    ('managed-ref-write', 'def Change(value:ref int):void {def view:int=ref value;view++;} mutable value:int=41;Change(ref value);System.Console.WriteLine(value);', '42', None),
    ('managed-ref-generic', 'def Change[T](value:ref T,replacement:T):void {def view:T=ref value;view=replacement;} mutable value:string="old";Change(ref value,"new");System.Console.WriteLine(value);', 'new', None),
    ('managed-ref-forward', 'def Increment(value:ref int):void {value++;}def Change(value:ref int):void {def view=ref value;def next=ref view;Increment(ref next);} mutable value:int=41;Change(ref value);System.Console.WriteLine(value);', '42', None),
    ('managed-out-write', 'def Change(value:out int):void {def view=ref value;view=42;} mutable value:int;Change(out value);System.Console.WriteLine(value);', '42', None),
    ('managed-ref-closure', 'def Read(value:ref int):void->int {def view=ref value;fun():int {view}} mutable value:int=42;_=Read(ref value);', None, 'cannot store ref/out parameters in closures'),
    ('managed-out-closure', 'def Change(value:out int):void->void {def view=ref value;fun():void {view=42;}} mutable value:int;_=Change(out value);', None, 'cannot store ref/out parameters in closures'),
    ('owned-closure-escape', 'decl value[Owner]:array[int]=array[42]; def view=ref value; def reader=fun():int {view[0]}; System.Console.WriteLine(reader());', None, 'capture'),
    ('cleanup-once', 'decl value[Owner]:System.IDisposable=Resource(); def view=ref value; view=Resource();', '2', None),
    ('normal-ref-call', 'def Increment(value:ref int):void {value++;} mutable value:int=41; def view=ref value; Increment(ref view); System.Console.WriteLine(value);', '42', None),
]
for name, body, expected, diagnostic in cases:
    if a.case and name not in a.case:
        continue
    source = ('using Nemerle.Imperative; rule Owner {owned;} rule Reader {shared;}\n'
              'class Resource:System.IDisposable {public static mutable Count:int=0; public Dispose():void {Count++;}}\n'
              'Run():void {' + body + '} Run();' + (' System.Console.WriteLine(Resource.Count);' if name=='cleanup-once' else '') + '\n')
    path = work / 'main.n'
    path.write_text(source)
    compiled = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(path),
                               '-out:' + str(work / 'program.dll'), '-launcher-',
                               '-target-references:' + str(tc / 'references'), '-no-color'],
                              capture_output=True, text=True, timeout=120)
    output = compiled.stdout + compiled.stderr
    if diagnostic:
        assert compiled.returncode != 0 and diagnostic in output, (name, output)
    else:
        assert compiled.returncode == 0, (name, output)
        run = subprocess.run(['dotnet', str(work / 'program.dll')], capture_output=True, text=True, timeout=30)
        assert run.returncode == 0 and run.stdout.strip() == expected, (name, run.stdout, run.stderr)
    print('PASS:', name, flush=True)
    script = work / 'check.ns'
    script.write_text(source)
    run = subprocess.run(['dotnet', str(tc / 'nscript.exe'), '--cache-dir', str(work / 'cache'), 'run', str(script)],
                         capture_output=True, text=True, timeout=120)
    output = run.stdout + run.stderr
    if diagnostic:
        assert run.returncode != 0 and diagnostic in output, (name, 'script', output)
    else:
        assert run.returncode == 0 and run.stdout.strip() == expected, (name, 'script', output)
    print('PASS:', name, 'as script', flush=True)

library = work / 'cell_lib.n'
library.write_text('public Make():void->int {mutable value:int=41; def view=ref value; '
                   'def read():int {view} value=42; read}\n'
                   'public Read():int {Make()()}\n')
compiled = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(library), '-target:library',
                           '-out:' + str(work / 'cell_lib.dll'),
                           '-target-references:' + str(tc / 'references'), '-no-color'],
                          capture_output=True, text=True, timeout=120)
assert compiled.returncode == 0, compiled.stdout + compiled.stderr
library.rename(work / 'cell_lib.source')
source = work / 'main.n'
source.write_text('using cell_lib; def read=Make(); System.Console.WriteLine(read());\n')
compiled = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(source), '-r:' + str(work / 'cell_lib.dll'),
                           '-out:' + str(work / 'program.dll'), '-launcher-',
                           '-target-references:' + str(tc / 'references'), '-no-color'],
                          capture_output=True, text=True, timeout=120)
assert compiled.returncode == 0, compiled.stdout + compiled.stderr
run = subprocess.run(['dotnet', str(work / 'program.dll')], capture_output=True, text=True, timeout=30)
assert run.returncode == 0 and run.stdout.strip() == '42', run.stdout + run.stderr
print('PASS: escaped closures retain the original cell across a DLL boundary', flush=True)
