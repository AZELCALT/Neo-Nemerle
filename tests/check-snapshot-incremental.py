#!/usr/bin/env python3
"""Retain derived snapshot companions when an unchanged library is rebuilt."""
import argparse
import pathlib
import shutil
import subprocess
import tempfile
import os

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--toolchain', required=True, type=pathlib.Path)
args = parser.parse_args()
tc = args.toolchain.resolve()
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-snapshot-incremental-'))
print('Incremental snapshot artifacts:', work, flush=True)
shutil.copy2(tc / 'Nemerle.dll', work / 'Nemerle.dll')
shutil.copy2(tc / 'ncc.runtimeconfig.json', work / 'program.runtimeconfig.json')
models = work / 'models.n'
factory = work / 'factory.n'
models.write_text('public class Parent {public mutable Value:int=42;}\n'
                  'public class Child:Parent {public mutable Other:int=43;}\n')
factory.write_text('using models;public class Snapshots {'
                   'public static Capture(value:Parent):object {copy value : object}}\n')
library = work / 'views.dll'
common = ['-launcher-', '-target-references:' + str(tc / 'references'), '-no-color']
command = ['dotnet', str(tc / 'ncc.exe'), str(models), str(factory),
           '-target:library', '-out:' + str(library), '-incremental:' + str(work / 'state'), *common]
environment = dict(os.environ, NEMERLE_INCREMENTAL_DEBUG='1')
for iteration in range(2):
    built = subprocess.run(command, capture_output=True, text=True, env=environment, timeout=120)
    diagnostic = built.stdout + built.stderr
    (work / ('build-' + str(iteration + 1) + '.log')).write_text(diagnostic)
    assert built.returncode == 0, diagnostic
    print('PASS: incremental snapshot library build', iteration + 1, flush=True)

# Companions must exist in the rebuilt DLL; resolving the original files again
# must not repair an incomplete library during this consumer compilation.
models.rename(work / 'models.source')
factory.rename(work / 'factory.source')
consumer = work / 'main.n'
consumer.write_text('using models;using factory;'
                    'def image=Snapshots.Capture(Child());'
                    'System.Console.WriteLine(image.GetType().GetField("Other")?.GetValue(image));\n')
built = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(consumer), '-r:' + str(library),
                        '-out:' + str(work / 'program.dll'), *common],
                       capture_output=True, text=True, timeout=120)
assert built.returncode == 0, built.stdout + built.stderr
ran = subprocess.run(['dotnet', str(work / 'program.dll')], capture_output=True, text=True, timeout=30)
assert ran.returncode == 0 and ran.stdout.strip() == '43', ran.stdout + ran.stderr
print('PASS: rebuilt DLL retains unseeded derived snapshot with producer sources removed', flush=True)

# The consumer contains no copy expression. The base library's capture method
# must still be able to snapshot safe source subtypes defined by its caller.
consumer.write_text('using models;using factory;'
                    'class LocalChild:Parent {public mutable Local:int=44;}'
                    'def image=Snapshots.Capture(LocalChild());'
                    'System.Console.WriteLine(image.GetType().GetField("Local")?.GetValue(image));\n')
built = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(consumer), '-r:' + str(library),
                        '-out:' + str(work / 'program.dll'), *common],
                       capture_output=True, text=True, timeout=120)
assert built.returncode == 0, built.stdout + built.stderr
ran = subprocess.run(['dotnet', str(work / 'program.dll')], capture_output=True, text=True, timeout=30)
assert ran.returncode == 0 and ran.stdout.strip() == '44', ran.stdout + ran.stderr
print('PASS: imported capture discovers a local derived snapshot without a local copy demand', flush=True)
