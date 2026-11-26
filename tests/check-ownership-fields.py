#!/usr/bin/env python3
"""Validate policy declarations and field ownership across DLL/CLR boundaries."""
import argparse
import pathlib
import shutil
import subprocess
import tempfile

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--toolchain', type=pathlib.Path, required=True)
a = p.parse_args()
tc = a.toolchain.resolve()
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-ownership-fields-'))
print('Ownership field artifacts:', work, flush=True)
shutil.copy2(tc / 'Nemerle.dll', work / 'Nemerle.dll')
shutil.copy2(tc / 'ncc.runtimeconfig.json', work / 'program.runtimeconfig.json')
for name, text, error in [
    ('unused-invalid-policy', 'class NotPolicy {} class Box {public decl Item[NotPolicy]:int;}',
     'standalone ownership rule'),
    ('unused-mutable-immutable-field', 'rule Frozen {immutable;} class Box {public decl Item[Frozen]:array[int];}',
     'provably immutable storage'),
]:
    source = work / 'invalid.n'
    source.write_text(text + '\nSystem.Console.WriteLine(42);\n')
    built = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(source), '-out:' + str(work / 'invalid.dll'),
                            '-launcher-', '-target-references:' + str(tc / 'references'), '-no-color'],
                           capture_output=True, text=True, timeout=120)
    assert built.returncode != 0 and error in built.stdout + built.stderr, (name, built.stdout, built.stderr)
    print('PASS:', name, 'as source', flush=True)
    if (tc / 'nscript.exe').exists():
        script = work / 'invalid.ns'
        script.write_text(source.read_text())
        ran = subprocess.run(['dotnet', str(tc / 'nscript.exe'), '--cache-dir', str(work / 'cache'),
                              'run', str(script)], capture_output=True, text=True, timeout=120)
        assert ran.returncode != 0 and error in ran.stdout + ran.stderr, (name, ran.stdout, ran.stderr)
        print('PASS:', name, 'as script', flush=True)
common = ['-launcher-', '-target-references:' + str(tc / 'references'), '-no-color']


def compile_source(name, text, refs=(), library=False):
    source = work / (name + '.n')
    source.write_text(text + '\n')
    command = ['dotnet', str(tc / 'ncc.exe'), str(source),
               '-out:' + str(work / (name + '.dll')), *common]
    command.extend('-r:' + str(r) for r in refs)
    if library:
        command.append('-target:library')
    return subprocess.run(command, capture_output=True, text=True, timeout=120)


for name, source, message in [
    ('invalid-unused-policy', 'class NotPolicy {} public class Box {public decl Item[NotPolicy]:int;}',
     'standalone ownership rule'),
    ('immutable-mutable-storage', 'rule Frozen {immutable;} public class Box {public decl Item[Frozen]:array[int];}',
     'provably immutable storage'),
]:
    built = compile_source(name.replace('-', '_'), source, library=True)
    diagnostic = built.stdout + built.stderr
    assert built.returncode != 0 and message in diagnostic, (name, diagnostic)
    assert 'internal compiler error' not in diagnostic.lower(), (name, diagnostic)
    print('PASS:', name, flush=True)

built = compile_source('field_contracts',
    'public rule Owner {owned;} '
    'public class Resource:System.IDisposable {'
    'public static mutable Drops:int=0;public Value:int=42;public Dispose():void {Drops++;}} '
    'public class Box {public decl Item[Owner]:Resource=Resource();} '
    'public class Unused {public decl Item[Owner]:Resource;} '
    'public Mask():int {mutable answer=0;{decl box[Owner]:Box=Box();answer=box.Item.Value;} '
    'answer+Resource.Drops-1}', library=True)
assert built.returncode == 0, built.stdout + built.stderr
(work / 'field_contracts.n').rename(work / 'field_contracts.source')
library = work / 'field_contracts.dll'
consumer = ('using field_contracts;Run():void {decl box[Owner]:Box=Box();'
            'decl item[Owner]:Resource=box.Item;System.Console.WriteLine(item.Value);} '
            'Run();System.Console.WriteLine(Resource.Drops);')
built = compile_source('program', consumer, [library])
assert built.returncode == 0, built.stdout + built.stderr
ran = subprocess.run(['dotnet', str(work / 'program.dll')], capture_output=True, text=True, timeout=30)
assert ran.returncode == 0 and ran.stdout.strip() == '42\n1', ran.stdout + ran.stderr
print('PASS: owned field transfer and cleanup through a DLL with source removed', flush=True)

sdk = subprocess.check_output(['dotnet', '--list-sdks'], text=True).splitlines()[-1]
version, sdk_root = sdk.split(' ', 1)
csc = pathlib.Path(sdk_root.strip('[]')) / version / 'Roslyn/bincore/csc.dll'
caller = work / 'Caller.cs'
command = ['dotnet', str(csc), '-nologo', '-out:' + str(work / 'Caller.dll'),
           *['-r:' + str(path) for path in sorted((tc / 'references').glob('*.dll'))],
           '-r:' + str(tc / 'Nemerle.dll'), '-r:' + str(library), str(caller)]
caller.write_text('class Caller {static void Main() {System.Console.WriteLine(field_contracts.Mask());}}\n')
built = subprocess.run(command, capture_output=True, text=True, timeout=120)
assert built.returncode == 0, built.stdout + built.stderr
shutil.copy2(tc / 'ncc.runtimeconfig.json', work / 'Caller.runtimeconfig.json')
ran = subprocess.run(['dotnet', str(work / 'Caller.dll')], capture_output=True, text=True, timeout=30)
assert ran.returncode == 0 and ran.stdout.strip() == '42', ran.stdout + ran.stderr
print('PASS: C# uses an ordinary field-policy mask with runtime-only deployment', flush=True)
caller.write_text('class Caller {static void Main() {var value=new field_contracts.Unused();}}\n')
built = subprocess.run(command, capture_output=True, text=True, timeout=120)
assert built.returncode != 0 and 'NemerleOwnership' in built.stdout + built.stderr, built.stdout + built.stderr
print('PASS: unused policy-bearing type still requires an ownership-aware caller', flush=True)
