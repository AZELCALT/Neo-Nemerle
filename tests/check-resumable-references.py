#!/usr/bin/env python3
"""Resumable ref/out calls preserve storage identity and ordinary escape rules."""
import argparse
import pathlib
import shutil
import subprocess
import tempfile
from types import SimpleNamespace

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--toolchain', type=pathlib.Path, required=True)
p.add_argument('--case', action='append', default=[])
p.add_argument('--source-option', action='append', default=[])
p.add_argument('--mode', action='append', choices=('source', 'script'))
a = p.parse_args()
tc = a.toolchain.resolve()
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-resumable-references-'))
print('Resumable reference artifacts:', work, flush=True)
shutil.copy2(tc / 'Nemerle.dll', work / 'Nemerle.dll')
shutil.copy2(tc / 'ncc.runtimeconfig.json', work / 'program.runtimeconfig.json')
op = 'effect Ask {def ask():int;}'
adjust = 'public static Adjust(value:ref int):int {def amount=perform Ask.ask();value=value+amount;value}'
cases = [
    ('shared-cell', op + adjust + 'Run():int {mutable value=40;'
     'def result=handle {Adjust(ref value)} with {Ask.ask(resume)=>resume(2)};result+value}'
     'System.Console.WriteLine(Run());', '84', None),
    ('out', op + 'Set(value:out int):void {value=perform Ask.ask();}'
     'Run():int {mutable value:int;handle {Set(out value)} with {Ask.ask(resume)=>resume(42)};value}'
     'System.Console.WriteLine(Run());', '42', None),
    ('aliased-parameters', op + 'Set(first:ref int,second:ref int):void {'
     'first=perform Ask.ask();second=first+1;}'
     'Run():int {mutable value=0;handle {Set(ref value,ref value)} with {Ask.ask(resume)=>resume(42)};value}'
     'System.Console.WriteLine(Run());', '43', None),
    ('native-ref-out', op + 'Set(value:ref int):void {_=perform Ask.ask();'
     '_=System.Int32.TryParse("42",out value);}'
     'Run():int {mutable value=0;handle {Set(ref value)} with {Ask.ask(resume)=>resume(1)};value}'
     'System.Console.WriteLine(Run());', '42', None),
    ('generic', op + 'Set[T](value:ref T,next:T):void {_=perform Ask.ask();value=next;}'
     'Run():int {mutable value=0;handle {Set(ref value,42)} with {Ask.ask(resume)=>resume(1)};value}'
     'System.Console.WriteLine(Run());', '42', None),
    ('array-selected-once', op + adjust + 'Run():int {mutable values=array[40];mutable calls=0;'
     'def Index():int {calls++;0} '
     '_=handle {Adjust(ref values[Index()])} with {Ask.ask(resume)=>resume(2)};values[0]+calls}'
     'System.Console.WriteLine(Run());', '43', None),
    ('struct-field', op + adjust + 'struct State {public mutable Value:int;}'
     'Run():int {mutable state=State();state.Value=40;'
     '_=handle {Adjust(ref state.Value)} with {Ask.ask(resume)=>resume(2)};state.Value}'
     'System.Console.WriteLine(Run());', '42', None),
    ('local-function', op + 'Run():int {' + adjust.replace('public static Adjust', 'def Adjust', 1) + 'mutable value=40;'
     '_=handle {Adjust(ref value)} with {Ask.ask(resume)=>resume(2)};value}'
     'System.Console.WriteLine(Run());', '42', None),
    ('saved-multishot', op + adjust + 'Run():void {mutable value=40;mutable saved:int->int=n=>n;'
     '_=handle {Adjust(ref value)} with {Ask.ask(resume)=>{saved=resume;0}};'
     'System.Console.WriteLine(saved(2));System.Console.WriteLine(saved(3));System.Console.WriteLine(value);}Run();',
     '42\n45\n45', None),
    ('raw-ref-capture-rejected', op + adjust +
     'Run(value:ref int):void {_=handle {Adjust(ref value)} with {Ask.ask(resume)=>resume(2)};}',
     None, 'cannot store ref/out parameters in closures'),
    ('class-field', op + adjust + 'sealed class Box {public mutable Value:int=40;}'
     'Run():int {mutable box=Box();_=handle {Adjust(ref box.Value)} with {Ask.ask(resume)=>resume(2)};box.Value}'
     'System.Console.WriteLine(Run());', '42', None),
    ('static-field', op + adjust + 'class State {public static mutable Value:int=40;}'
     '_=handle {Adjust(ref State.Value)} with {Ask.ask(resume)=>resume(2)};System.Console.WriteLine(State.Value);', '42', None),
    ('nested-struct-location', op + adjust + 'struct Inner {public mutable Value:int;} '
     'struct Outer {public mutable Item:Inner;} Run():int {mutable state=Outer();state.Item.Value=40;'
     '_=handle {Adjust(ref state.Item.Value)} with {Ask.ask(resume)=>resume(2)};state.Item.Value}'
     'System.Console.WriteLine(Run());', '42', None),
    ('struct-parameter-write', op + 'struct State {public mutable Value:int;}'
     'Set(value:ref State):void {_=perform Ask.ask();value.Value=42;}'
     'Run():int {mutable state=State();handle {Set(ref state)} with {Ask.ask(resume)=>resume(0)};state.Value}'
     'System.Console.WriteLine(Run());', '42', None),
    ('forwarded-reference', op + adjust + 'Forward(value:ref int):int {Adjust(ref value)}'
     'Run():int {mutable value=40;_=handle {Forward(ref value)} with {Ask.ask(resume)=>resume(2)};value}'
     'System.Console.WriteLine(Run());', '42', None),
    ('reference-value-rebind', op + 'Set(value:ref string):void {_=perform Ask.ask();value="new";}'
     'Run():string {mutable value="old";handle {Set(ref value)} with {Ask.ask(resume)=>resume(0)};value}'
     'System.Console.WriteLine(Run());', 'new', None),
    ('boolean-array', op + 'Set(value:ref bool):void {_=perform Ask.ask();value=true;}'
     'Run():bool {mutable values=array[false];handle {Set(ref values[0])} with {Ask.ask(resume)=>resume(0)};values[0]}'
     'System.Console.WriteLine(Run());', 'True', None),
    ('reference-array', op + 'Set(value:ref string):void {_=perform Ask.ask();value="new";}'
     'Run():string {mutable values=array["old"];handle {Set(ref values[0])} with {Ask.ask(resume)=>resume(0)};values[0]}'
     'System.Console.WriteLine(Run());', 'new', None),
    ('array-owner-retained', op + adjust + 'Run():int {mutable values=array[40];mutable original=values;'
     '_=handle {Adjust(ref values[0])} with {Ask.ask(resume)=>{values=array[1];resume(2)}};original[0]+values[0]}'
     'System.Console.WriteLine(Run());', '43', None),
    ('abort-keeps-prefix-write', op + 'Set(value:ref int):void {value=41;_=perform Ask.ask();value=42;}'
     'Run():int {mutable value=40;handle {Set(ref value)} with {Ask.ask(resume)=>{_=resume;();}};value}'
     'System.Console.WriteLine(Run());', '41', None),
    ('exception-keeps-write', op + 'Set(value:ref int):void {_=perform Ask.ask();value=42;throw System.InvalidOperationException();}'
     'Run():int {mutable value=40;try {handle {Set(ref value)} with {Ask.ask(resume)=>resume(0)}}'
     'catch {| _ is System.InvalidOperationException => ();}value}System.Console.WriteLine(Run());', '42', None),
    ('native-two-aliases', op + 'Native(first:ref int,second:ref int):void {first=41;second=first+1;}'
     'Set(value:ref int):void {_=perform Ask.ask();Native(ref value,ref value);}'
     'Run():int {mutable value=0;handle {Set(ref value)} with {Ask.ask(resume)=>resume(0)};value}'
     'System.Console.WriteLine(Run());', '42', None),
    ('shared-policy-rejected', op + adjust + 'rule Owner {owned;}rule Reader {shared;}'
     'Run():void {let value[Owner]:int=40;let view[Reader]:int=value;'
     '_=handle {Adjust(ref view)} with {Ask.ask(resume)=>resume(2)};}Run();', None, 'read-only'),
    ('immutable-policy-rejected', op + adjust + 'rule Frozen {immutable;}'
     'Run():void {let value[Frozen]:int=40;_=handle {Adjust(ref value)} with {Ask.ask(resume)=>resume(2)};}Run();',
     None, 'read-only'),
    ('raw-out-capture-rejected', op + 'Set(value:out int):void {value=perform Ask.ask();}'
     'Run(value:out int):void {handle {Set(out value)} with {Ask.ask(resume)=>resume(42)};}',
     None, 'cannot store ref/out parameters in closures'),
    ('virtual-dispatch', op + 'class Base {public virtual Add(value:ref int):int {value=perform Ask.ask();value}}'
     'class Derived:Base {public override Add(value:ref int):int {value+=2;value}}'
     'Run():int {mutable target:Base=Derived();mutable value=40;'
     '_=handle {target.Add(ref value)} with {Ask.ask(resume)=>resume(0)};value}'
     'System.Console.WriteLine(Run());', '42', None),
    ('interface-dispatch', op + r'interface Update {Apply(value:ref int):int \ effect{Ask + State};}'
     'class Impl:Update {public Apply(value:ref int):int {value=perform Ask.ask();value}}'
     'Run():int {mutable target:Update=Impl();mutable value=0;'
     '_=handle {target.Apply(ref value)} with {Ask.ask(resume)=>resume(42)};value}'
     'System.Console.WriteLine(Run());', '42', None),
]
cases.extend([
    ('private-field', op + adjust + 'sealed class Box {private mutable Value:int=40;'
     'public Run():int {_=handle {Adjust(ref Value)} with {Ask.ask(resume)=>resume(2)};Value}}'
     'System.Console.WriteLine(Box().Run());', '42', None),
    ('volatile-field', op + adjust + 'sealed class Box {public volatile mutable Value:int=40;}'
     'Run():int {mutable box=Box();_=handle {Adjust(ref box.Value)} with {Ask.ask(resume)=>resume(2)};box.Value}'
     'System.Console.WriteLine(Run());', '42', None),
    ('multidimensional-array', op + adjust + 'Run():int {mutable values:array[2,int]=array(1,1);values[0,0]=40;'
     '_=handle {Adjust(ref values[0,0])} with {Ask.ask(resume)=>resume(2)};values[0,0]}'
     'System.Console.WriteLine(Run());', '42', None),
    ('property-address-rejected', op + adjust + 'sealed class Box {private mutable data:int=40;'
     'public Value:int {get {data} set {data=value;}}}'
     'Run():void {mutable box=Box();_=handle {Adjust(ref box.Value)} with {Ask.ask(resume)=>resume(2)};}Run();',
     None, ('writable location', 'read-only')),
    ('span-native-control',
     'Change(value:ref System.Span[int]):void {value[0]=42;}'
     'Run():int {mutable value=System.Span.[int](array[0]);Change(ref value);value[0]}'
     'System.Console.WriteLine(Run());', '42', None),
    ('span-resumption-rejected', op +
     'Change(value:ref System.Span[int]):void {_=perform Ask.ask();value[0]=42;}'
     'Run():int {mutable value=System.Span.[int](array[0]);'
     'handle {Change(ref value)} with {Ask.ask(resume)=>resume(0)};value[0]}'
     'System.Console.WriteLine(Run());', None,
     ('byref-like', 'stack-only', 'cannot be used as a type argument', 'cannot capture')),
    ('struct-this-native-control',
     'public static Change(value:ref int):void {value=42;}'
     'struct State {public mutable Value:int;public Set():void {Change(ref this.Value);}}'
     'Run():int {mutable state=State();state.Set();state.Value}System.Console.WriteLine(Run());', '42', None),
    ('struct-this-escape-rejected', op + adjust +
     'struct State {public mutable Value:int;public Set():void {'
     '_=handle {Adjust(ref this.Value)} with {Ask.ask(resume)=>resume(2)};}}'
     'Run():int {mutable state=State();state.Set();state.Value}System.Console.WriteLine(Run());',
     None, 'struct this'),
])
selection = ('class Count {public static mutable Requests:int=0;}'
             'Set(value:ref int,amount:int):void {value=amount+perform Ask.ask();}')
for name, setup, exception in [
    ('null-before-later-effect', 'mutable values:array[int]=null;', 'NullReferenceException'),
    ('bounds-before-later-effect', 'mutable values:array[int]=array[];', 'IndexOutOfRangeException'),
]:
    cases.append((name, op + selection + 'Run():int {' + setup +
        'try {handle {Set(ref values[0],perform Ask.ask())}'
        'with {Ask.ask(resume)=>{Count.Requests++;resume(0)}}}'
        'catch {| _ is System.' + exception + ' => ();}Count.Requests}'
        'System.Console.WriteLine(Run());', '0', None))
cases.append(('covariance-before-later-effect', op + 'class Count {public static mutable Requests:int=0;}'
    'Set(value:ref object,amount:int):void {_=perform Ask.ask();value=amount;}'
    'Run():int {def strings:array[string]=array["old"];'
    'mutable values:array[object]=(strings : object) :> array[object];'
    'try {handle {Set(ref values[0],perform Ask.ask())}'
    'with {Ask.ask(resume)=>{Count.Requests++;resume(0)}}}'
    'catch {| _ is System.ArrayTypeMismatchException => ();}Count.Requests}'
    'System.Console.WriteLine(Run());', '0', None))
cases.append(('type-initializer-before-later-effect', op + selection +
    'class Broken {public static mutable Value:int;static this() {throw System.InvalidOperationException();}}'
    'Run():int {try {handle {Set(ref Broken.Value,perform Ask.ask())}'
    'with {Ask.ask(resume)=>{Count.Requests++;resume(0)}}}'
    'catch {| _ is System.TypeInitializationException => ();}Count.Requests}'
    'System.Console.WriteLine(Run());', '0', None))
unknown = set(a.case) - ({row[0] for row in cases} | {'dll'})
if unknown:
    p.error('unknown cases: ' + ', '.join(sorted(unknown)))
failures = []
modes = a.mode or ('source', 'script')

def run(command, **kwargs):
    try:
        return subprocess.run(command, **kwargs)
    except subprocess.TimeoutExpired as error:
        def text(value):
            return value.decode(errors='replace') if isinstance(value, bytes) else value or ''
        return SimpleNamespace(returncode=124, stdout=text(error.stdout),
                               stderr=text(error.stderr) + '\nProcess exceeded its validation deadline.\n')

for name, text, expected, error in cases:
    if a.case and name not in a.case:
        continue
    for mode in modes:
        source = work / ('main.n' if mode == 'source' else 'main.ns')
        source.write_text(text + '\n')
        command = (['dotnet', str(tc / 'ncc.exe'), str(source), '-out:' + str(work / 'program.dll'),
                    '-launcher-', '-target-references:' + str(tc / 'references'), '-no-color', *a.source_option]
                   if mode == 'source' else ['dotnet', str(tc / 'nscript.exe'), 'run', str(source), '--no-cache'])
        built = run(command, capture_output=True, text=True, timeout=180)
        diagnostics = built.stdout + built.stderr
        (work / (name + '-' + mode + '.log')).write_text(diagnostics)
        expected_error = any(part in diagnostics for part in error) if isinstance(error, tuple) else error and error in diagnostics
        valid = built.returncode != 0 and expected_error if error else built.returncode == 0
        if valid and not error:
            ran = (run(['dotnet', str(work / 'program.dll')], capture_output=True, text=True, timeout=30)
                   if mode == 'source' else built)
            valid = ran.returncode == 0 and ran.stdout.strip() == expected
            diagnostics = ran.stdout + ran.stderr
        if 'internal compiler error' in diagnostics.lower():
            valid = False
        print(('PASS:' if valid else 'FAIL:'), name, mode, flush=True)
        if not valid:
            failures.append((name, mode))
            print(diagnostics[-4000:], flush=True)
if not a.case or 'dll' in a.case:
    library = work / 'producer.n'
    library.write_text('public ' + op + adjust +
        'public NativeAnswer():int {mutable value=40;handle {Adjust(ref value)} with {Ask.ask(resume)=>resume(2)}}\n')
    dll = work / 'producer.dll'
    built = run(['dotnet', str(tc / 'ncc.exe'), str(library), '-target:library',
        '-out:' + str(dll), '-target-references:' + str(tc / 'references'), '-no-color'],
        capture_output=True, text=True, timeout=180)
    if built.returncode:
        failures.append(('dll', 'producer'))
        print('FAIL: DLL producer\n' + built.stdout + built.stderr, flush=True)
    else:
        library.rename(work / 'producer.source')
        text = ('using producer;Run():int {mutable value=40;'
                '_=handle {Adjust(ref value)} with {Ask.ask(resume)=>resume(2)};value}'
                'System.Console.WriteLine(Run());')
        for mode in modes:
            source = work / ('main.n' if mode == 'source' else 'main.ns')
            source.write_text((text if mode == 'source' else '[assembly: DependsOn("producer.dll")]\n' + text) + '\n')
            command = (['dotnet', str(tc / 'ncc.exe'), str(source), '-out:' + str(work / 'program.dll'),
                        '-launcher-', '-target-references:' + str(tc / 'references'), '-r:' + str(dll), '-no-color']
                       if mode == 'source' else ['dotnet', str(tc / 'nscript.exe'), 'run', str(source), '--no-cache'])
            built = run(command, capture_output=True, text=True, timeout=180)
            ran = (run(['dotnet', str(work / 'program.dll')], capture_output=True, text=True, timeout=30)
                   if mode == 'source' and built.returncode == 0 else built)
            valid = built.returncode == 0 and ran.returncode == 0 and ran.stdout.strip() == '42'
            print(('PASS:' if valid else 'FAIL:'), 'source-removed DLL', mode, flush=True)
            if not valid:
                failures.append(('dll', mode))
                print((built.stdout + built.stderr + ran.stdout + ran.stderr)[-4000:], flush=True)
        sdk = subprocess.check_output(['dotnet', '--list-sdks'], text=True).splitlines()[-1]
        version, directory = sdk.split(' ', 1)
        csc = pathlib.Path(directory.strip('[]')) / version / 'Roslyn/bincore/csc.dll'
        caller = work / 'Caller.cs'
        output = work / 'Caller.dll'
        command = ['dotnet', str(csc), '-nologo', '-nostdlib+', '-target:exe', '-out:' + str(output),
                   *['-r:' + str(path) for path in (tc / 'references').glob('*.dll')],
                   '-r:' + str(tc / 'Nemerle.dll'), '-r:' + str(dll), str(caller)]
        caller.write_text('class Caller {static void Main() {System.Console.WriteLine(producer.NativeAnswer());}}')
        built = run(command, capture_output=True, text=True, timeout=180)
        shutil.copy2(tc / 'ncc.runtimeconfig.json', output.with_suffix('.runtimeconfig.json'))
        ran = run(['dotnet', str(output)], capture_output=True, text=True, timeout=30) if built.returncode == 0 else built
        valid = built.returncode == 0 and ran.returncode == 0 and ran.stdout.strip() == '42'
        print(('PASS:' if valid else 'FAIL:'), 'C# closed reference mask', flush=True)
        if not valid:
            failures.append(('dll', 'C# mask'))
            print(built.stdout + built.stderr + ran.stdout + ran.stderr, flush=True)
        caller.write_text('class Caller {static void Main() {int value=40;producer.Adjust(ref value);}}')
        built = run(command, capture_output=True, text=True, timeout=180)
        valid = built.returncode != 0 and 'NemerleEffects' in built.stdout + built.stderr
        print(('PASS:' if valid else 'FAIL:'), 'C# rejects unresolved reference effects', flush=True)
        if not valid:
            failures.append(('dll', 'C# unmasked'))
            print(built.stdout + built.stderr, flush=True)
raise SystemExit(bool(failures))
