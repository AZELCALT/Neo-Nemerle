#!/usr/bin/env python3
"""Replay constructor proofs without retaining a stale proof after body changes."""
import argparse
import base64
import os
import pathlib
import re
import subprocess
import tempfile

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--toolchain', required=True, type=pathlib.Path)
p.add_argument('--field-initializer', action='store_true')
a = p.parse_args()
tc = a.toolchain.resolve()
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-freshness-incremental-'))
print('Freshness incremental artifacts:', work, flush=True)
rules = work / 'rules.n'
rules.write_text('public rule Owner {owned;} public rule Writer {exclusive;}\n')
inner = work / 'inner.n'
def source(publish=False):
    return ('public class Inner {public static mutable Alias:Inner;public mutable Value:int;public this() {'
            + ('Alias=this;' if publish else '') + '}}\n')
inner.write_text(source())
outer = work / 'outer.n'
outer.write_text('using rules;using inner;public class Outer {' +
                 ('public decl Child[Owner]:Inner=Inner();public this() {}}\n' if a.field_initializer else
                  'public decl Child[Owner]:Inner;public this() {Child=Inner();}}\n'))
caller = work / 'caller.n'
caller.write_text('using rules;using outer;class Caller {public static Run():void {'
                  'decl root[Owner]:Outer=Outer();decl edit[Writer]:Outer=root;'
                  'System.Console.WriteLine(42);}}Caller.Run();\n')
command = ['dotnet', str(tc / 'ncc.exe'), str(rules), str(inner), str(outer), str(caller),
           '-target:library', '-launcher-', '-out:' + str(work / 'program.dll'),
           '-target-references:' + str(tc / 'references'), '-no-color',
           '-incremental:' + str(work / 'state')]
def build():
    result = subprocess.run(command, cwd=work, capture_output=True, text=True, timeout=120,
                            env=dict(os.environ, NEMERLE_INCREMENTAL_DEBUG='1'))
    return result.returncode, result.stdout + result.stderr
code, diagnostic = build()
assert code == 0, diagnostic
code, diagnostic = build()
assert code == 0, diagnostic
reuse = re.search(r'incremental: (\d+) of (\d+) files reused', diagnostic)
assert reuse and int(reuse[1]) >= 2, diagnostic
assert str(outer) + ' is compiled:' not in diagnostic, diagnostic
print('PASS: unchanged constructors replay freshness and dependency proofs', flush=True)
inner.write_text(source(True))
code, diagnostic = build()
assert code != 0 and 'exclusive storage has not been established' in diagnostic, diagnostic
assert str(outer) + ' is compiled: constructor dependency changed' in diagnostic, diagnostic
assert 'internal compiler error' not in diagnostic.lower(), diagnostic
print('PASS: changed child publication invalidates the unchanged parent proof', flush=True)
inner.write_text(source())
code, diagnostic = build()
assert code == 0, diagnostic
code, diagnostic = build()
assert code == 0, diagnostic
manifest = work / 'state/manifest.txt'
lines = manifest.read_text().splitlines()
for index, line in enumerate(lines):
    if line.startswith('freshness\t'):
        parts = line.split('\t')
        parts[-1] = base64.b64encode(b'broken').decode()
        lines[index] = '\t'.join(parts)
        break
else:
    raise AssertionError('no persisted constructor proof')
manifest.write_text('\n'.join(lines) + '\n')
code, diagnostic = build()
assert code == 0 and 'constructor freshness cache is incomplete or invalid' in diagnostic, diagnostic
print('PASS: corrupt freshness proof falls back to source checking', flush=True)
for source_file in (rules, inner, outer, caller):
    source_file.rename(source_file.with_suffix('.source'))
consumer = work / 'consumer.n'
consumer.write_text('using rules;using outer;Run():void {'
                    'decl root[Owner]:Outer=Outer();decl edit[Writer]:Outer=root;}Run();\n')
result = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(consumer), '-target:library',
                         '-r:' + str(work / 'program.dll'), '-out:' + str(work / 'consumer.dll'),
                         '-target-references:' + str(tc / 'references'), '-no-color'],
                        capture_output=True, text=True, timeout=120)
assert result.returncode == 0, result.stdout + result.stderr
print('PASS: fallback rebuild exports constructor proofs to DLL-only consumers', flush=True)
