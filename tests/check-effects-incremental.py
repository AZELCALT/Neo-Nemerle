#!/usr/bin/env python3
"""A reused caller must be rechecked when a callee's effects change."""
import argparse
import base64
import os
import pathlib
import re
import subprocess
import struct
import tempfile

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--toolchain', type=pathlib.Path, required=True)
a = p.parse_args()
tc = a.toolchain.resolve()
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-effects-incremental-'))
print('Incremental effect artifacts:', work, flush=True)
worker = work / 'workers.n'
caller = work / 'callers.n'
external = work / 'forwarders.n'
external.write_text('public Forward(f:int->int,x:int):int { f(x) }\n')
library = work / 'forwarders.dll'
compiled = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(external), '-target:library',
                           '-out:' + str(library), '-target-references:' + str(tc / 'references'), '-no-color'],
                          capture_output=True, text=True, timeout=120)
assert compiled.returncode == 0, compiled.stdout + compiled.stderr
external.rename(work / 'forwarders.source')
def worker_source(value='42', failure='throw error; 0'):
    return ('public class Worker { public static Value():int { ' + value + ' } '
            'public static Fail(error:System.Exception):int { ' + failure + ' } '
            'public static Apply(f:int->int,x:int):int { f(x) } }\n')

worker.write_text(worker_source())
caller.write_text('using workers; using forwarders;\npublic class Caller { '
                  'public static Read():int \\ effect{} { '
                  'def Use(f:int->int,x:int):int { f(x) } '
                  'def Local(y:int):int { _=y; Worker.Value() } Use(z=>Forward(t=>Worker.Apply(Local,t),z),41) } '
                  'public static Fallible(error:System.Exception):int \\ effect{} { '
                  'try { Worker.Fail(error) } catch { | _ => 42 } } '
                  'public static Host():void \\ effect{IO} { System.Console.WriteLine(1); } '
                  'public static Mutable(values:array[int]):int \\ effect{State} { values[0] } }\n')
command = ['dotnet', str(tc / 'ncc.exe'), str(worker), str(caller), '-target:library',
           '-r:' + str(library),
           '-out:' + str(work / 'checks.dll'), '-target-references:' + str(tc / 'references'),
           '-incremental:' + str(work / 'state'), '-no-color']

def build():
    result = subprocess.run(command, cwd=work, env=dict(os.environ, NEMERLE_INCREMENTAL_DEBUG='1'),
                            capture_output=True, text=True, timeout=120)
    return result.returncode, result.stdout + result.stderr

code, diagnostic = build()
assert code == 0, diagnostic
code, diagnostic = build()
assert code == 0, diagnostic
reuse = re.search(r'incremental: (\d+) of (\d+) files reused', diagnostic)
assert reuse and int(reuse[1]) > 0, diagnostic
print('PASS: unchanged sources reuse their IL and semantic effect graphs', flush=True)
worker.write_text(worker_source(value='System.Console.WriteLine(1); 42'))
code, diagnostic = build()
assert code != 0 and 'declared effect' in diagnostic and 'Read' in diagnostic, diagnostic
assert 'contributes the IO' in diagnostic, diagnostic
print('PASS: a new callee effect rejects the unchanged pure caller', flush=True)
worker.write_text(worker_source(value='43'))
code, diagnostic = build()
assert code == 0, diagnostic
print('PASS: removing the callee effect restores validity', flush=True)
worker.write_text(worker_source(value='43', failure='System.Console.WriteLine(1); throw error; 0'))
code, diagnostic = build()
assert code != 0 and 'declared effect' in diagnostic and 'Fallible' in diagnostic, diagnostic
print('PASS: cached catch removal does not erase a new unrelated IO effect', flush=True)
worker.write_text(worker_source(value='43'))
code, diagnostic = build()
assert code == 0, diagnostic

# Corrupt graph data must cause source recompilation, never an ICE or a cached
# purity claim. Keep the source/output fingerprints intact to reach decoding.
manifest = work / 'state' / 'manifest.txt'
lines = manifest.read_text().splitlines()
found = False
for index, line in enumerate(lines):
    if line.startswith('effect\t'):
        parts = line.split('\t')
        parts[-1] = 'not valid base64'
        lines[index] = '\t'.join(parts)
        found = True
assert found, 'no effect graph was persisted'
manifest.write_text('\n'.join(lines) + '\n')
code, diagnostic = build()
assert code == 0 and 'semantic effect cache is incomplete or invalid' in diagnostic, diagnostic
print('PASS: corrupt graph data safely falls back to source checking', flush=True)

# A valid envelope is insufficient: malformed callable summaries must be
# rejected during cache restoration, before any cached graph is published.
def frozen_graph(formula, bindings):
    def string(value):
        encoded = value.encode()
        assert len(encoded) < 128
        return bytes([len(encoded)]) + encoded
    return base64.b64encode(bytes([3]) + struct.pack('<i', 0) + bytes([0, 10]) +
                            string(formula) + bytes([0]) + struct.pack('<i', len(bindings)) +
                            b''.join(struct.pack('<i', index) + string(symbol)
                                     for index, symbol in bindings)).decode()

for formula, bindings in [('{', []), ('MissingEffect', []),
                           ('f', [(0, 'f'), (0, 'g')]), ('f', [(-1, 'f')])]:
    lines = manifest.read_text().splitlines()
    for index, line in enumerate(lines):
        if line.startswith('effect\t'):
            parts = line.split('\t')
            parts[-1] = frozen_graph(formula, bindings)
            lines[index] = '\t'.join(parts)
            break
    manifest.write_text('\n'.join(lines) + '\n')
    code, diagnostic = build()
    assert code == 0 and 'semantic effect cache is incomplete or invalid' in diagnostic, diagnostic
print('PASS: malformed callable formulas and bindings trigger source recompilation', flush=True)

# Mask bodies are declaration contracts. A dependent annotation must be checked
# against the current expansion even when the method source is unchanged.
mask = work / 'masks.n'
reader = work / 'masked_read.n'
mask.write_text('public effect Reading {}\n')
reader.write_text('using masks; public Read():int \\ effect{Reading} {42}\n')
mask_command = ['dotnet', str(tc / 'ncc.exe'), str(mask), str(reader), '-target:library',
                '-out:' + str(work / 'masked.dll'), '-target-references:' + str(tc / 'references'),
                '-incremental:' + str(work / 'mask-state'), '-no-color']
def build_mask():
    result = subprocess.run(mask_command, cwd=work, capture_output=True, text=True, timeout=120)
    return result.returncode, result.stdout + result.stderr
code, diagnostic = build_mask()
assert code == 0, diagnostic
code, diagnostic = build_mask()
assert code == 0, diagnostic
mask.write_text('public effect Reading {IO}\n')
code, diagnostic = build_mask()
assert code != 0 and 'declared effect' in diagnostic and 'Read' in diagnostic, diagnostic
print('PASS: changing a named mask rechecks its unchanged consumer', flush=True)

# A factory is pure even when calling its returned closure performs IO. Until
# result schemes are serialized, these sources must be checked again rather
# than restoring an incomplete purity claim from the ordinary call graph.
factory = work / 'factories.n'
consumer = work / 'closure_user.n'
factory.write_text('public Make():int->int { x=>x+1 }\n')
consumer.write_text(r'using factories; public Read():int \ effect{} { def f=Make(); f(41) }' + '\n')
returned_command = ['dotnet', str(tc / 'ncc.exe'), str(factory), str(consumer), '-target:library',
                    '-out:' + str(work / 'returned.dll'), '-target-references:' + str(tc / 'references'),
                    '-incremental:' + str(work / 'returned-state'), '-no-color']
def build_returned():
    result = subprocess.run(returned_command, cwd=work, capture_output=True, text=True, timeout=120)
    return result.returncode, result.stdout + result.stderr
for _ in range(2):
    code, diagnostic = build_returned()
    assert code == 0, diagnostic
factory.write_text('public Make():int->int { x=>{System.Console.WriteLine(x); x+1} }\n')
code, diagnostic = build_returned()
assert code != 0 and 'declared effect' in diagnostic and 'Read' in diagnostic, diagnostic
factory.write_text('public Make():int->int { x=>x+1 }\n')
code, diagnostic = build_returned()
assert code == 0, diagnostic
print('PASS: changed returned-closure effects recheck an unchanged consumer', flush=True)
