#!/usr/bin/env python3
"""Closed data masks stay native across constructors and CLR ref/out wrappers."""
import argparse
import pathlib
import shutil
import subprocess
import tempfile

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--toolchain', type=pathlib.Path, required=True)
parser.add_argument('--case', action='append', default=[])
args = parser.parse_args()
tc = args.toolchain.resolve()
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-native-effect-boundaries-'))
print('Native effect boundary artifacts:', work, flush=True)
operation = 'effect Ask {def ask():int;}'
answer = r'Answer():int \ effect{} {handle {perform Ask.ask()} with {Ask.ask(resume)=>resume(42)}}'
cases = [
    ('native-ref-and-constructor', operation + 'class Answers {public static ' + answer + '}' +
     'class Box {public Value:int;public this() {Value=Answers.Answer();}}'
     'Set(value:ref int):void {value=Answers.Answer();}'
     'System.Console.WriteLine(Box().Value);mutable value=0;Set(ref value);'
     'System.Console.WriteLine(value);', '42\n42', None),
    ('native-out', operation + answer +
     'Set(value:out int):void {value=Answer();}'
     'mutable value:int;Set(out value);System.Console.WriteLine(value);', '42', None),
    ('native-ref-aliases', operation + answer +
     'Set(first:ref int,second:ref int):void {first=Answer();second=first+1;}'
     'mutable value=0;Set(ref value,ref value);System.Console.WriteLine(value);', '43', None),
    ('native-ref-named-mask', operation + 'effect Silent {}' +
     r'Answer():int \ effect{Silent} {handle {perform Ask.ask()} with {Ask.ask(resume)=>resume(42)}}' +
     'Set(value:ref int):void {value=Answer();}'
     'mutable value=0;Set(ref value);System.Console.WriteLine(value);', '42', None),
    ('native-ref-generic-mask', operation +
     r'Answer[T](value:T):T \ effect{} {handle {_=perform Ask.ask();value} with {Ask.ask(resume)=>resume(0)}}' +
     'Set(value:ref int):void {value=Answer(42);}'
     'mutable value=0;Set(ref value);System.Console.WriteLine(value);', '42', None),
    ('native-ref-open-generic-mask', operation +
     r'Answer[T](value:T):T \ effect{} {handle {_=perform Ask.ask();value} with {Ask.ask(resume)=>resume(0)}}' +
     'Set[T](value:ref T,next:T):void {value=Answer(next);}'
     'mutable value=0;Set(ref value,42);System.Console.WriteLine(value);', '42', None),
    ('native-ref-generic-callable-value', operation +
     r'Answer[T](value:T):T \ effect{} {handle {_=perform Ask.ask();value} with {Ask.ask(resume)=>resume(0)}}' +
     'Set[T](value:ref T,next:T):void {value=Answer(next);}'
     'Run():int {mutable next:void->int=()=>perform Ask.ask();'
     'Set(ref next,()=>perform Ask.ask()+1);'
     'handle {next()} with {Ask.ask(resume)=>resume(41)}}'
     'System.Console.WriteLine(Run());', '42', None),
    ('native-ref-native-effects', operation +
     r'Answer():int \ effect{IO} {System.Console.WriteLine(41);handle {perform Ask.ask()} with {Ask.ask(resume)=>resume(42)}}' +
     'Set(value:ref int):void {value=Answer();}'
     'mutable value=0;Set(ref value);System.Console.WriteLine(value);', '41\n42', None),
    ('closed-forwarder', operation + answer +
     r'Forward():int \ effect{} {Answer()}' +
     'Set(value:ref int):void {value=Forward();}'
     'mutable value=0;Set(ref value);System.Console.WriteLine(value);', '42', None),
    ('callable-factory-keeps-transport', operation +
     r'Make():void->int \ effect{} {()=>perform Ask.ask()}' +
     'Run():int {mutable next:void->int=Make();handle {next()} with {Ask.ask(resume)=>resume(42)}}'
     'System.Console.WriteLine(Run());', '42', None),
    ('resumable-ref-forwarder', operation +
     r'Read():int \ effect{Ask} {perform Ask.ask()}' +
     'Set(value:ref int):void {value=Read();}'
     'Run():int {mutable value=0;handle {Set(ref value)} with {Ask.ask(resume)=>resume(42)};value}'
     'System.Console.WriteLine(Run());', '42', None),
    ('resumable-ref-callback', operation +
     'Call(next:void->int):int {next()}'
     'Set(value:ref int,next:void->int):void {value=Call(next);}'
     'Run():int {mutable value=0;handle {Set(ref value,()=>perform Ask.ask())}'
     'with {Ask.ask(resume)=>resume(42)};value}System.Console.WriteLine(Run());', '42', None),
    ('invalid-mask-rejected', operation +
     r'Answer():int \ effect{} {System.Console.WriteLine(0);handle {perform Ask.ask()} with {Ask.ask(resume)=>resume(42)}}' +
     'Set(value:ref int):void {value=Answer();}', None, 'does not match inferred'),
    ('native-span-control',
     'Change(value:ref System.Span[int]):void {value[0]=42;}'
     'Run():int {mutable value=System.Span.[int](array[0]);Change(ref value);value[0]}'
     'System.Console.WriteLine(Run());', '42', None),
    ('resumable-span-rejected', operation +
     'Change(value:ref System.Span[int]):void {_=perform Ask.ask();value[0]=42;}',
     None, 'stack-only (byref-like) parameter cannot cross a resumable effect boundary'),
    ('resumable-span-value-rejected', operation +
     'Change(value:System.Span[int]):void {_=perform Ask.ask();value[0]=42;}',
     None, 'stack-only (byref-like) parameter cannot cross a resumable effect boundary'),
]
unknown = set(args.case) - ({row[0] for row in cases} | {'dll-native-masks'})
if unknown:
    parser.error('unknown cases: ' + ', '.join(sorted(unknown)))

def compile_source(source, output, *extra):
    return subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(source), '-out:' + str(output),
                           '-launcher-', '-source-root:' + str(source.parent),
                           '-target-references:' + str(tc / 'references'), '-no-color', *extra],
                          capture_output=True, text=True, timeout=180)

for name, text, expected, error in cases:
    if args.case and name not in args.case:
        continue
    folder = work / name
    folder.mkdir()
    source = folder / 'main.n'
    source.write_text('using Nemerle.Imperative;' + text + '\n')
    built = compile_source(source, folder / 'program.dll')
    diagnostic = built.stdout + built.stderr
    assert 'internal compiler error' not in diagnostic.lower(), (name, diagnostic)
    if error:
        assert built.returncode != 0 and error in diagnostic, (name, diagnostic)
    else:
        assert built.returncode == 0, (name, diagnostic)
        shutil.copy2(tc / 'Nemerle.dll', folder / 'Nemerle.dll')
        shutil.copy2(tc / 'ncc.runtimeconfig.json', folder / 'program.runtimeconfig.json')
        ran = subprocess.run(['dotnet', str(folder / 'program.dll')], capture_output=True, text=True, timeout=30)
        assert ran.returncode == 0 and ran.stdout.strip() == expected, (name, ran.stdout, ran.stderr)
    print('PASS:', name, 'as source', flush=True)
    script = folder / 'main.ns'
    script.write_text(source.read_text())
    ran = subprocess.run(['dotnet', str(tc / 'nscript.exe'), 'run', str(script), '--no-cache'],
                         capture_output=True, text=True, timeout=180)
    diagnostic = ran.stdout + ran.stderr
    assert 'internal compiler error' not in diagnostic.lower(), (name, diagnostic)
    if error:
        assert ran.returncode != 0 and error in diagnostic, (name, diagnostic)
    else:
        assert ran.returncode == 0 and ran.stdout.strip() == expected, (name, diagnostic)
    print('PASS:', name, 'as script', flush=True)

if not args.case or 'dll-native-masks' in args.case:
    folder = work / 'dll'
    folder.mkdir()
    library_source = folder / 'native_masks.n'
    library_source.write_text('public effect Ask {def ask():int;}' +
                             'public ' + answer +
                             r'public AnswerGeneric[T](value:T):T \ effect{} {handle {_=perform Ask.ask();value} with {Ask.ask(resume)=>resume(0)}}' +
                             'public SetGeneric[T](value:ref T,next:T):void {value=AnswerGeneric(next);}'
                             'public Set(value:ref int):void {value=Answer();}'
                             'public Out(value:out int):void {value=Answer();}'
                             'public Aliased(first:ref int,second:ref int):void {first=Answer();second=first+1;}'
                             'public class Box {public Value:int;public this() {Value=Answer();}}' +
                             r'public Make():void->int \ effect{} {()=>perform Ask.ask()}' + '\n')
    library = folder / 'native_masks.dll'
    built = compile_source(library_source, library, '-target:library')
    assert built.returncode == 0, ('library', built.stdout, built.stderr)
    library_source.rename(folder / 'native_masks.source')
    consumer = folder / 'consumer.n'
    consumer.write_text('using native_masks;'
                        'Forward(value:ref int):void {value=Answer();}'
                        'ForwardGeneric[T](value:ref T,next:T):void {value=AnswerGeneric(next);}'
                        'mutable value=0;Forward(ref value);System.Console.WriteLine(value);'
                        'ForwardGeneric(ref value,43);System.Console.WriteLine(value);\n')
    built = compile_source(consumer, folder / 'program.dll', '-r:' + str(library))
    assert built.returncode == 0, ('DLL closed-mask forwarding', built.stdout, built.stderr)
    shutil.copy2(tc / 'Nemerle.dll', folder / 'Nemerle.dll')
    shutil.copy2(tc / 'ncc.runtimeconfig.json', folder / 'program.runtimeconfig.json')
    ran = subprocess.run(['dotnet', str(folder / 'program.dll')], capture_output=True, text=True, timeout=30)
    assert ran.returncode == 0 and ran.stdout.strip() == '42\n43', (ran.stdout, ran.stderr)
    print('PASS: closed mask forwarded through native ref signature with producer source removed', flush=True)
    script = consumer.with_suffix('.ns')
    script.write_text('[assembly: DependsOn("native_masks.dll")]\n' + consumer.read_text())
    ran = subprocess.run(['dotnet', str(tc / 'nscript.exe'), 'run', str(script), '--no-cache'],
                         capture_output=True, text=True, timeout=180)
    assert ran.returncode == 0 and ran.stdout.strip() == '42\n43', (ran.stdout, ran.stderr)
    print('PASS: DLL native ref wrapper as script', flush=True)
    version, sdk_root = subprocess.check_output(['dotnet', '--list-sdks'], text=True).splitlines()[-1].split(' ', 1)
    csc = pathlib.Path(sdk_root.strip('[]')) / version / 'Roslyn/bincore/csc.dll'
    caller = folder / 'Caller.cs'
    caller.write_text('class Caller {static void Main() {'
                      'int value=0;native_masks.Set(ref value);System.Console.WriteLine(value);'
                      'int output;native_masks.Out(out output);System.Console.WriteLine(output);'
                      'native_masks.Aliased(ref value,ref value);System.Console.WriteLine(value);'
                      'System.Console.WriteLine(new native_masks.Box().Value);'
                      'string text="before";native_masks.SetGeneric(ref text,"generic");System.Console.WriteLine(text);}}\n')
    command = ['dotnet', str(csc), '-nologo', '-target:exe', '-out:' + str(folder / 'Caller.dll'),
               *['-r:' + str(path) for path in sorted((tc / 'references').glob('*.dll'))],
               '-r:' + str(tc / 'Nemerle.dll'), '-r:' + str(library), str(caller)]
    built = subprocess.run(command, capture_output=True, text=True, timeout=120)
    assert built.returncode == 0, ('C# native mask ABI', built.stdout, built.stderr)
    shutil.copy2(tc / 'ncc.runtimeconfig.json', folder / 'Caller.runtimeconfig.json')
    ran = subprocess.run(['dotnet', str(folder / 'Caller.dll')], capture_output=True, text=True, timeout=30)
    assert ran.returncode == 0 and ran.stdout.strip() == '42\n42\n43\n42\ngeneric', (ran.stdout, ran.stderr)
    print('PASS: C# ref/out, aliased references and construction retain native CLR ABI', flush=True)
    caller.write_text('class Caller {static void Main() {var next=native_masks.Make();}}\n')
    built = subprocess.run(command, capture_output=True, text=True, timeout=120)
    assert built.returncode != 0 and 'NemerleEffects' in built.stdout + built.stderr, (built.stdout, built.stderr)
    print('PASS: a callable factory still requires an effect-aware caller or mask', flush=True)
