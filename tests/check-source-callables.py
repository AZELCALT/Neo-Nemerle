#!/usr/bin/env python3
"""Execute function values and escaping resumptions through source handlers."""
import argparse
import pathlib
import shutil
import subprocess
import tempfile

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--toolchain', required=True, type=pathlib.Path)
p.add_argument('--case', action='append', default=[])
a = p.parse_args()
tc = a.toolchain.resolve()
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-source-callables-'))
print('Source callable artifacts:', work, flush=True)
shutil.copy2(tc / 'Nemerle.dll', work / 'Nemerle.dll')
shutil.copy2(tc / 'ncc.runtimeconfig.json', work / 'program.runtimeconfig.json')
cases = [
    ('native-out-in-handler',
     'effect Ask {def ask():int;} Run():int {mutable value=0;'
     'handle {if(System.Int32.TryParse("40",out value)) value+perform Ask.ask() else 0}'
     'with {Ask.ask(resume)=>resume(2)}}System.Console.WriteLine(Run());', '42'),
    ('native-ref-after-resumption',
     'effect Ask {def ask():int;} Set(value:ref int,next:int):void {value=next;}'
     'Run():int {mutable value=0;handle {def next=perform Ask.ask();'
     'Set(ref value,next);value} with {Ask.ask(resume)=>resume(42)}}'
     'System.Console.WriteLine(Run());', '42'),
    ('native-ref-before-resumable-argument',
     'effect Ask {def ask():int;} Set(value:ref int,next:int):void {value=next;}'
     'Run():int {mutable value=0;handle {Set(ref value,perform Ask.ask());value}'
     'with {Ask.ask(resume)=>resume(42)}}System.Console.WriteLine(Run());', '42'),
    ('native-ref-selected-array-slot',
     'effect Ask {def ask():int;} Set(value:ref int,next:int):void {value=next;}'
     'Run():int {mutable values=array[0,0];mutable index=0;'
     'def Next():int {def saved=index;index++;saved}'
     'handle {Set(ref values[Next()],perform Ask.ask());values[0]+index}'
     'with {Ask.ask(resume)=>resume(41)}}System.Console.WriteLine(Run());', '42'),
    ('native-ref-array-bounds-before-effect',
     'effect Ask {def ask():int;} Set(value:ref int,next:int):void {value=next;}'
     'Run():void {mutable values=array[0];mutable requests=0;'
     'try {_=handle {Set(ref values[2],perform Ask.ask());0}'
     'with {Ask.ask(resume)=>{requests++;resume(42)}};}'
     'catch {| _ is System.IndexOutOfRangeException => ();}'
     'System.Console.WriteLine(requests);}Run();', '0'),
    ('native-ref-field-null-before-effect',
     'effect Ask {def ask():int;}class Box {public mutable Value:int;}'
     'Set(value:ref int,next:int):void {value=next;}'
     'Run():void {mutable box:Box=null;mutable requests=0;'
     'try {_=handle {Set(ref box.Value,perform Ask.ask());0}'
     'with {Ask.ask(resume)=>{requests++;resume(42)}};}'
     'catch {| _ is System.NullReferenceException => ();}'
     'System.Console.WriteLine(requests);}Run();', '0'),
    ('pure-lambda-in-handler-method',
     'effect Ask {def ask():int;} Run():void {'
     'mutable next:int->int=value=>value+1;'
     'def value=handle {perform Ask.ask()} with {Ask.ask(resume)=>resume(41)};'
     'System.Console.WriteLine(next(value));}Run();', '42'),
    ('pure-lambda-captures-lowered-local',
     'effect Ask {def ask():int;} Run():void {def offset=2;'
     'mutable next:int->int=value=>value+offset;'
     'def value=handle {perform Ask.ask()} with {Ask.ask(resume)=>resume(40)};'
     'System.Console.WriteLine(next(value));}Run();', '42'),
    ('native-recursion-in-handler-method',
     'effect Ask {def ask():int;} Run():int {'
     'def Loop(n:int,total:int):int {if(n==0) total else Loop(n-1,total+1)}'
     'def value=handle {perform Ask.ask()} with {Ask.ask(resume)=>resume(40)};'
     'Loop(value,2)}System.Console.WriteLine(Run());', '42'),
    ('escaped-resumption-multishot',
     'effect Ask {def ask():int;} Run():void {'
     'mutable saved:int->int=value=>value;'
     '_=handle {perform Ask.ask()+1} with {Ask.ask(resume)=>{saved=resume;0;}};'
     'System.Console.WriteLine(saved(41));System.Console.WriteLine(saved(42));}Run();', '42\n43'),
    ('escaped-resumption-caller-handler',
     'effect Ask {def ask():int;}effect Other {def read():int;}'
     'Run():int {mutable saved:int->int=value=>value;'
     '_=handle {perform Ask.ask()+perform Other.read()}'
     'with {Ask.ask(resume)=>{saved=resume;0;}};saved(40)}'
     'System.Console.WriteLine(handle {Run()} with {Other.read(resume)=>resume(2)});', '42'),
    ('escaped-resumption-through-helper',
     'effect Ask {def ask():int;}effect Other {def read():int;}'
     'Apply(fn:int->int,value:int):int {fn(value)}'
     'Run():int {mutable saved:int->int=value=>value;'
     '_=handle {perform Ask.ask()+perform Other.read()}'
     'with {Ask.ask(resume)=>{saved=resume;0;}};Apply(saved,40)}'
     'System.Console.WriteLine(handle {Run()} with {Other.read(resume)=>resume(2)});', '42'),
    ('effectful-lambda-value',
     'effect Ask {def ask():int;} Run():int {'
     'mutable next:int->int=value=>value+perform Ask.ask();'
     'handle {next(40)} with {Ask.ask(resume)=>resume(2)}}'
     'System.Console.WriteLine(Run());', '42'),
    ('module-callable-field',
     'effect Ask {def ask():int;}'
     'mutable next:int->int=value=>value+perform Ask.ask();'
     'System.Console.WriteLine(handle {next(40)} with {Ask.ask(resume)=>resume(2)});', '42'),
    ('callable-field-evaluation-order',
     'effect Ask {def ask():int;}'
     'mutable next:int->int=value=>value+perform Ask.ask();'
     'Change():int {next=value=>value+1000;40}'
     'System.Console.WriteLine(handle {next(Change())} with {Ask.ask(resume)=>resume(2)});', '42'),
    ('effectful-lambda-two-arguments',
     'effect Ask {def ask():int;} Run():int {'
     'mutable next:(int*int)->int=(left,right)=>left+right+perform Ask.ask();'
     'handle {next(20,20)} with {Ask.ask(resume)=>resume(2)}}'
     'System.Console.WriteLine(Run());', '42'),
    ('effectful-lambda-no-arguments',
     'effect Ask {def ask():int;} Run():int {'
     'mutable next:void->int=()=>perform Ask.ask();'
     'handle {next()} with {Ask.ask(resume)=>resume(42)}}'
     'System.Console.WriteLine(Run());', '42'),
    ('effectful-lambda-void-result',
     'effect Ask {def ask():int;} Run():void {'
     'mutable next:int->void=value=>System.Console.WriteLine(value+perform Ask.ask());'
     'handle {next(40)} with {Ask.ask(resume)=>resume(2)}}Run();', '42'),
    ('returned-effectful-lambda',
     'effect Ask {def ask():int;}'
     'Make(baseValue:int):int->int {value=>baseValue+value+perform Ask.ask()}'
     'Run():int {mutable next:int->int=Make(20);'
     'handle {next(20)} with {Ask.ask(resume)=>resume(2)}}'
     'System.Console.WriteLine(Run());', '42'),
    ('instance-effect-method',
     'effect Ask {def ask():int;}'
     'class Reader {offset:int;public this(value:int) {offset=value;}'
     'public Read():int {offset+perform Ask.ask()}}'
     'Run():int {mutable reader:Reader=Reader(40);'
     'handle {reader.Read()} with {Ask.ask(resume)=>resume(2)}}'
     'System.Console.WriteLine(Run());', '42'),
    ('returned-instance-closures',
     'effect Ask {def ask():int;}'
     'class Counter {offset:int;public this(value:int) {offset=value;}'
     'public Make():int->int {value=>offset+value+perform Ask.ask()}}'
     'Run():int {mutable first:int->int=Counter(10).Make();'
     'mutable second:int->int=Counter(30).Make();'
     'handle {first(1)+second(1)} with {Ask.ask(resume)=>resume(0)}}'
     'System.Console.WriteLine(Run());', '42'),
    ('generic-returned-effectful-lambda',
     'effect Ask {def ask():int;}'
     'Make[T](value:T):int->T {_=>{_=perform Ask.ask();value}}'
     'Run():string {mutable next:int->string=Make("answer");'
     'handle {next(0)} with {Ask.ask(resume)=>resume(2)}}'
     'System.Console.WriteLine(Run());', 'answer'),
]
unknown = set(a.case) - ({name for name, _, _ in cases} | {'dll-callables'})
if unknown:
    p.error('unknown cases: ' + ', '.join(sorted(unknown)))
for name, text, expected in cases:
    if a.case and name not in a.case:
        continue
    source = work / 'main.n'
    source.write_text('using Nemerle.Imperative;' + text + '\n')
    built = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(source),
                            '-out:' + str(work / 'program.dll'), '-launcher-',
                            '-target-references:' + str(tc / 'references'), '-no-color'],
                           capture_output=True, text=True, timeout=120)
    diagnostic = built.stdout + built.stderr
    assert 'internal compiler error' not in diagnostic.lower(), (name, diagnostic)
    assert built.returncode == 0, (name, diagnostic)
    ran = subprocess.run(['dotnet', str(work / 'program.dll')], capture_output=True, text=True, timeout=30)
    assert ran.returncode == 0 and ran.stdout.strip() == expected, (name, ran.stdout, ran.stderr)
    print('PASS:', name, 'as source', flush=True)
    script = work / 'main.ns'
    script.write_text(source.read_text())
    ran = subprocess.run(['dotnet', str(tc / 'nscript.exe'), 'run', str(script), '--no-cache'],
                         capture_output=True, text=True, timeout=120)
    assert 'internal compiler error' not in (ran.stdout + ran.stderr).lower(), (name, ran.stdout, ran.stderr)
    assert ran.returncode == 0 and ran.stdout.strip() == expected, (name, ran.stdout, ran.stderr)
    print('PASS:', name, 'as script', flush=True)

if not a.case or 'dll-callables' in a.case:
    library = work / 'callables.n'
    library.write_text('public effect Ask {def ask():int;}'
                       'public Make[T](value:T):void->T \\ effect{} {()=>{_=perform Ask.ask();value}}'
                       'public Answer():int {mutable next:void->int=Make(42);'
                       'handle {next()} with {Ask.ask(resume)=>resume(0)}}\n')
    built = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(library), '-target:library',
                            '-out:' + str(work / 'callables.dll'), '-launcher-',
                            '-target-references:' + str(tc / 'references'), '-no-color'],
                           capture_output=True, text=True, timeout=120)
    assert built.returncode == 0, ('dll-callables', built.stdout, built.stderr)
    library.rename(work / 'callables.source')
    consumer = work / 'consumer.n'
    consumer.write_text('using callables;mutable next:void->int=Make(42);'
                        'System.Console.WriteLine(handle {next()} with {Ask.ask(resume)=>resume(0)});\n')
    built = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(consumer),
                            '-r:' + str(work / 'callables.dll'), '-out:' + str(work / 'program.dll'),
                            '-launcher-', '-target-references:' + str(tc / 'references'), '-no-color'],
                           capture_output=True, text=True, timeout=120)
    assert built.returncode == 0, ('dll-callables', built.stdout, built.stderr)
    ran = subprocess.run(['dotnet', str(work / 'program.dll')], capture_output=True, text=True, timeout=30)
    assert ran.returncode == 0 and ran.stdout.strip() == '42', ('dll-callables', ran.stdout, ran.stderr)
    print('PASS: generic callable through DLL with producer source removed', flush=True)
    consumer.with_suffix('.ns').write_text('[assembly: DependsOn("callables.dll")]\n' + consumer.read_text())
    ran = subprocess.run(['dotnet', str(tc / 'nscript.exe'), 'run', str(consumer.with_suffix('.ns')), '--no-cache'],
                         capture_output=True, text=True, timeout=120)
    assert ran.returncode == 0 and ran.stdout.strip() == '42', ('dll-callables script', ran.stdout, ran.stderr)
    print('PASS: generic callable through DLL in script', flush=True)
    version, sdk_root = subprocess.check_output(['dotnet', '--list-sdks'], text=True).splitlines()[-1].split(' ', 1)
    csc = pathlib.Path(sdk_root.strip('[]')) / version / 'Roslyn/bincore/csc.dll'
    caller = work / 'Caller.cs'
    caller.write_text('class Caller {static void Main() {System.Console.WriteLine(callables.Answer());}}\n')
    command = ['dotnet', str(csc), '-nologo', '-target:exe', '-out:' + str(work / 'Caller.dll'),
               *['-r:' + str(path) for path in sorted((tc / 'references').glob('*.dll'))],
               '-r:' + str(tc / 'Nemerle.dll'), '-r:' + str(work / 'callables.dll'), str(caller)]
    built = subprocess.run(command, capture_output=True, text=True, timeout=120)
    assert built.returncode == 0, ('callable C# mask', built.stdout, built.stderr)
    shutil.copy2(tc / 'ncc.runtimeconfig.json', work / 'Caller.runtimeconfig.json')
    ran = subprocess.run(['dotnet', str(work / 'Caller.dll')], capture_output=True, text=True, timeout=30)
    assert ran.returncode == 0 and ran.stdout.strip() == '42', ('callable C# mask', ran.stdout, ran.stderr)
    print('PASS: C# invokes closed handler wrapper over generic callable', flush=True)
    caller.write_text('class Caller {static void Main() {var fn=callables.Make<int>(42);}}\n')
    built = subprocess.run(command, capture_output=True, text=True, timeout=120)
    assert built.returncode != 0 and 'NemerleEffects' in built.stdout + built.stderr, (
        'unmasked callable C# boundary', built.stdout, built.stderr)
    print('PASS: effectful callable export requires a C# library mask', flush=True)
