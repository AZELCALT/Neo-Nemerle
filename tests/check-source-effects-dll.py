#!/usr/bin/env python3
"""Preserve resumable calls through a library with no handler/perform syntax of its own."""
import argparse
import pathlib
import shutil
import subprocess
import tempfile

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--toolchain', type=pathlib.Path, required=True)
args = parser.parse_args()
tc = args.toolchain.resolve()
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-source-effects-dll-'))
print('Source effect DLL artifacts:', work, flush=True)
shutil.copy2(tc / 'Nemerle.dll', work / 'Nemerle.dll')
shutil.copy2(tc / 'ncc.runtimeconfig.json', work / 'program.runtimeconfig.json')


def compile_source(name, text, references=(), library=False):
    source = work / (name + '.n')
    source.write_text(text + '\n')
    output = work / (name + '.dll')
    command = ['dotnet', str(tc / 'ncc.exe'), str(source), '-out:' + str(output), '-launcher-',
               '-target-references:' + str(tc / 'references'), '-no-color']
    command.extend('-r:' + str(reference) for reference in references)
    if library:
        command.append('-target:library')
    built = subprocess.run(command, capture_output=True, text=True, timeout=120)
    assert built.returncode == 0, (name, built.stdout, built.stderr)
    source.rename(work / (name + '.source'))
    return output


operations = compile_source('operations',
    'public effect Ask {def ask():int;}\n'
    'public Twice():int {perform Ask.ask()+perform Ask.ask()} ', library=True)
bridge = compile_source('bridge', 'using operations;public Bridge():int {Twice()}',
                        [operations], library=True)
program = compile_source('program',
    'using operations;using bridge;\n'
    'Answer():int \\ effect{} {handle {Bridge()} with {Ask.ask(resume)=>resume(21)}}\n'
    'System.Console.WriteLine(Answer());', [operations, bridge])
ran = subprocess.run(['dotnet', str(program)], capture_output=True, text=True, timeout=30)
assert ran.returncode == 0 and ran.stdout.strip() == '42', ran.stdout + ran.stderr
print('PASS: deep source handler through two separately compiled libraries with source removed', flush=True)

masked = compile_source('masked',
    'using operations;using bridge;'
    'public Answer():int \\ effect{} {handle {Bridge()} with {Ask.ask(resume)=>resume(21)}}',
    [operations, bridge], library=True)
sdk = subprocess.check_output(['dotnet', '--list-sdks'], text=True).splitlines()[-1]
version, sdk_root = sdk.split(' ', 1)
csc = pathlib.Path(sdk_root.strip('[]')) / version / 'Roslyn/bincore/csc.dll'
caller = work / 'Caller.cs'
common = ['dotnet', str(csc), '-nologo', '-target:exe', '-out:' + str(work / 'Caller.dll'),
          *['-r:' + str(path) for path in sorted((tc / 'references').glob('*.dll'))],
          '-r:' + str(tc / 'Nemerle.dll'), '-r:' + str(operations), '-r:' + str(bridge),
          '-r:' + str(masked), str(caller)]
caller.write_text('class Caller {static void Main() {System.Console.WriteLine(masked.Answer());}}\n')
built = subprocess.run(common, capture_output=True, text=True, timeout=120)
assert built.returncode == 0, built.stdout + built.stderr
shutil.copy2(tc / 'ncc.runtimeconfig.json', work / 'Caller.runtimeconfig.json')
ran = subprocess.run(['dotnet', str(work / 'Caller.dll')], capture_output=True, text=True, timeout=30)
assert ran.returncode == 0 and ran.stdout.strip() == '42', ran.stdout + ran.stderr
print('PASS: C# executes an ordinary handler mask with runtime-only deployment', flush=True)
caller.write_text('class Caller {static void Main() {System.Console.WriteLine(bridge.Bridge());}}\n')
built = subprocess.run(common, capture_output=True, text=True, timeout=120)
assert built.returncode != 0 and 'NemerleEffects' in built.stdout + built.stderr, built.stdout + built.stderr
print('PASS: direct effectful C# call requires an ordinary handler mask', flush=True)
