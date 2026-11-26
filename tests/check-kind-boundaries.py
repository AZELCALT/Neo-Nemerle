#!/usr/bin/env python3
"""Check native value-kind arguments without losing Nemerle constructor use."""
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
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-kind-boundaries-'))
print('Kind boundary artifacts:', work, flush=True)
shutil.copy2(tc / 'Nemerle.dll', work / 'Nemerle.dll')
shutil.copy2(tc / 'ncc.runtimeconfig.json', work / 'program.runtimeconfig.json')
common = ['-launcher-', '-target-references:' + str(tc / 'references'), '-no-color']
box = ('using System.Collections.Generic;pseudo F,T;class Box {'
       'public Values:F[T];public this(values:F[T]){Values=values;}'
       'public First():T{Values[0]}} ')
cases = [
    ('native-container-constructor-reject',
     'using System.Collections.Generic;def value:List[Dictionary]=null;System.Console.WriteLine(42);',
     None, 'type-constructor kinds'),
    ('exact-native-arity',
     'using System.Collections.Generic;def pairs:List[System.Tuple[string,string]]=List();'
     'def callbacks:List[System.Func[int,int,int]]=List();System.Console.WriteLine(42);', '42', None),
    ('source-constructor-class', box +
     'def values=List.[int]();values.Add(42);def value=Box(values);System.Console.WriteLine(value.First());', '42', None),
    ('explicit-constructor-class', box +
     'def values=List.[int]();values.Add(42);def value=Box.[List,int](values);System.Console.WriteLine(value.First());', '42', None),
    ('source-wrong-constructor-arity', box +
     'def value:Box[Dictionary,int]=null;System.Console.WriteLine(42);', None, 'type-constructor kinds'),
    ('explicit-constructor-function',
     'using System.Collections.Generic;pseudo F,T;First(values:F[T]):T{values[0]}'
     'def values=List.[int]();values.Add(42);System.Console.WriteLine(First.[List,int](values));', '42', None),
    ('native-method-constructor-reject',
     'using System.Collections.Generic;_=System.Array.Empty.[Dictionary]();', None, 'type-constructor kinds'),
]
for name, text, expected, error in cases:
    if a.case and name not in a.case:
        continue
    source = work / 'main.n'
    source.write_text(text + '\n')
    built = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(source), '-out:' + str(work / 'program.dll'), *common],
                           capture_output=True, text=True, timeout=120)
    diagnostic = built.stdout + built.stderr
    assert 'internal compiler error' not in diagnostic.lower(), (name, diagnostic)
    if error:
        assert built.returncode != 0 and error in diagnostic, (name, diagnostic)
    else:
        assert built.returncode == 0, (name, diagnostic)
        ran = subprocess.run(['dotnet', str(work / 'program.dll')], capture_output=True, text=True, timeout=30)
        assert ran.returncode == 0 and ran.stdout.strip() == expected, (name, ran.stdout, ran.stderr)
    print('PASS:', name, 'as source', flush=True)
    if (tc / 'nscript.exe').exists():
        script = work / 'check.ns'
        script.write_text(text + '\n')
        ran = subprocess.run(['dotnet', str(tc / 'nscript.exe'), '--cache-dir', str(work / 'cache'), 'run', str(script)],
                             capture_output=True, text=True, timeout=120)
        diagnostic = ran.stdout + ran.stderr
        assert 'internal compiler error' not in diagnostic.lower(), (name, diagnostic)
        if error:
            assert ran.returncode != 0 and error in diagnostic, (name, 'script', diagnostic)
        else:
            assert ran.returncode == 0 and ran.stdout.strip() == expected, (name, 'script', diagnostic)
        print('PASS:', name, 'as script', flush=True)

if not a.case or 'constructor-class-dll' in a.case:
    source = work / 'box_library.n'
    source.write_text(box.replace('class Box', 'public class Box') + '\n')
    library = work / 'box_library.dll'
    built = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(source), '-target:library', '-out:' + str(library), *common],
                           capture_output=True, text=True, timeout=120)
    assert built.returncode == 0, built.stdout + built.stderr
    source.rename(work / 'box_library.source')
    consumer = work / 'main.n'
    consumer.write_text('using System.Collections.Generic;using box_library;'
                        'def values=List.[int]();values.Add(42);def value=Box(values);System.Console.WriteLine(value.First());\n')
    built = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(consumer), '-r:' + str(library),
                            '-out:' + str(work / 'program.dll'), *common], capture_output=True, text=True, timeout=120)
    assert built.returncode == 0, built.stdout + built.stderr
    ran = subprocess.run(['dotnet', str(work / 'program.dll')], capture_output=True, text=True, timeout=30)
    assert ran.returncode == 0 and ran.stdout.strip() == '42', ran.stdout + ran.stderr
    print('PASS: constructor class and access requirements across a DLL with source removed', flush=True)

    for name, text, error in [
        ('imported-exact-kind',
         'using System.Collections.Generic;using box_library;'
         'def value:Box[List,int]=null;System.Console.WriteLine(42);', None),
        ('imported-wrong-constructor-arity',
         'using System.Collections.Generic;using box_library;'
         'def value:Box[Dictionary,int]=null;System.Console.WriteLine(42);', 'type-constructor kinds'),
        ('imported-value-in-constructor-slot',
         'using box_library;def value:Box[int,int]=null;System.Console.WriteLine(42);', 'type-constructor kinds'),
    ]:
        consumer.write_text(text + '\n')
        built = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(consumer), '-r:' + str(library),
                                '-out:' + str(work / 'program.dll'), *common], capture_output=True, text=True, timeout=120)
        diagnostic = built.stdout + built.stderr
        assert 'internal compiler error' not in diagnostic.lower(), (name, diagnostic)
        if error:
            assert built.returncode != 0 and error in diagnostic, (name, diagnostic)
        else:
            assert built.returncode == 0, (name, diagnostic)
            ran = subprocess.run(['dotnet', str(work / 'program.dll')], capture_output=True, text=True, timeout=30)
            assert ran.returncode == 0 and ran.stdout.strip() == '42', (name, ran.stdout, ran.stderr)
        print('PASS:', name, flush=True)
