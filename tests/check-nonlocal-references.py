#!/usr/bin/env python3
"""Logical field/slot references retain one selected location and its lifetime."""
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
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-nonlocal-references-'))
print('Nonlocal reference artifacts:', work, flush=True)
shutil.copy2(tc / 'Nemerle.dll', work / 'Nemerle.dll')
shutil.copy2(tc / 'ncc.runtimeconfig.json', work / 'program.runtimeconfig.json')
prelude = ('using Nemerle.Imperative; rule Owner {owned;}\n'
           'struct Point {public mutable X:int; public mutable Y:int;}\n'
           'class Cell {public mutable Value:int=41; public mutable Values:array[int]=array[41]; '
           'public Readonly:int=41; public mutable Point:Point; public FrozenPoint:Point;}\n'
           'class Static {public static mutable Value:int=41; public static Readonly:int=System.Int32.Parse("41"); '
           'public static Constant:int=41;}\n'
           'class GenericCell[T] {public mutable Value:T;public this(value:T) {Value=value;}}\n'
           'class Operands {public static mutable Calls:int=0; public static Receiver(value:Cell):Cell {Calls++;value} '
           'public static Index():int {Calls++;0} public static Amount():int {Calls++;1}}\n'
           'Increment(value:ref int):void {value++;}\n'
           'mutable topLevel:int=41;ReadTopLevel():int {topLevel}\n')
cases = [
    ('module-state-shadowed',
     'mutable topLevel:int=41;def view=ref topLevel;view=42;'
     'System.Console.WriteLine(topLevel);System.Console.WriteLine(ReadTopLevel());', '42\n41', None),
    ('module-field-initializer-order',
     'def original=Cell();original.Value=42;mutable alias:Cell=original;'
     'System.Console.WriteLine(System.Object.ReferenceEquals(original,alias));System.Console.WriteLine(alias.Value);',
     'True\n42', None),
    ('field', 'def cell=Cell(); def view=ref cell.Value; cell.Value=42; System.Console.WriteLine(view); '
     'view=43; System.Console.WriteLine(cell.Value);', '42\n43', None),
    ('typed-field', 'def cell=Cell(); def view:int=ref cell.Value; view=42; System.Console.WriteLine(cell.Value);', '42', None),
    ('field-selected-once', 'mutable cell=Cell(); mutable original=cell; def view=ref Operands.Receiver(cell).Value; '
     'cell=Cell();view=42;System.Console.WriteLine(original.Value);System.Console.WriteLine(cell.Value); '
     'System.Console.WriteLine(Operands.Calls);', '42\n41\n1', None),
    ('array-slot', 'def values=array[41]; def view=ref values[0]; view=42;System.Console.WriteLine(values[0]);', '42', None),
    ('typed-array-slot', 'def values=array[41]; def view:int=ref values[0]; view=42;System.Console.WriteLine(values[0]);', '42', None),
    ('array-selected-once', 'mutable values=array[41];mutable original=values;def view=ref values[Operands.Index()]; '
     'values=array[0];view=42;System.Console.WriteLine(original[0]);System.Console.WriteLine(values[0]); '
     'System.Console.WriteLine(Operands.Calls);', '42\n0\n1', None),
    ('field-alias-chain', 'def cell=Cell();def first=ref cell.Value;def second:int=ref first;second=42;System.Console.WriteLine(cell.Value);', '42', None),
    ('field-closure', 'def cell=Cell();def view=ref cell.Value;def write():void {view=42;} write();System.Console.WriteLine(cell.Value);', '42', None),
    ('array-closure', 'def values=array[41];def view=ref values[0];def write=fun():void {view=42;};write();System.Console.WriteLine(values[0]);', '42', None),
    ('static-field', 'def view=ref Static.Value;view=42;System.Console.WriteLine(Static.Value);', '42', None),
    ('module-state', 'def view=ref topLevel;view=42;System.Console.WriteLine(topLevel);', '42', None),
    ('readonly-field', 'def cell=Cell();def view=ref cell.Readonly;System.Console.WriteLine(view);', '41', None),
    ('readonly-static-field', 'def view=ref Static.Readonly;System.Console.WriteLine(view);', '41', None),
    ('readonly-write', 'def cell=Cell();def view=ref cell.Readonly;view=42;', None, 'read-only'),
    ('readonly-static-write', 'def view=ref Static.Readonly;view=42;', None, 'read-only'),
    ('constant-has-no-cell', 'def view=ref Static.Constant;', None, 'stable field or array-slot storage'),
    ('struct-local-field', 'mutable point:Point=Point();def view=ref point.X;view=42;System.Console.WriteLine(point.X);', '42', None),
    ('struct-heap-field', 'def cell=Cell();def view=ref cell.Point.X;view=42;System.Console.WriteLine(cell.Point.X);', '42', None),
    ('struct-array-field', 'def values=array[Point()];def view=ref values[0].X;view=42;System.Console.WriteLine(values[0].X);', '42', None),
    ('struct-closure', 'mutable point:Point=Point();def view=ref point.X;def write=fun():void {view=42;};write();System.Console.WriteLine(point.X);', '42', None),
    ('readonly-struct-field', 'def cell=Cell();def view=ref cell.FrozenPoint.X;System.Console.WriteLine(view);', '0', None),
    ('readonly-struct-write', 'def cell=Cell();def view=ref cell.FrozenPoint.X;view=42;', None, 'read-only'),
    ('null-at-selection', 'def cell:Cell=null;try {def view=ref cell.Value;_=Operands.Amount();} '
     'catch {| _ is System.NullReferenceException => ();}System.Console.WriteLine(Operands.Calls);', '0', None),
    ('bounds-at-selection', 'def values=array[41];try {def view=ref values[2];_=Operands.Amount();} '
     'catch {| _ is System.IndexOutOfRangeException => ();}System.Console.WriteLine(Operands.Calls);', '0', None),
    ('ref-argument', 'def cell=Cell();def view=ref cell.Value;Increment(ref view);System.Console.WriteLine(cell.Value);', '42', None),
    ('snapshot-of-cell', 'def cell=Cell();def view=ref cell.Values;def saved=copy view;view[0]=42;System.Console.WriteLine(saved[0]);System.Console.WriteLine(cell.Values[0]);', '41\n42', None),
    ('typed-mismatch', 'def cell=Cell();def view:object=ref cell.Value;', None, 'exactly match'),
    ('temporary-struct', 'def view=ref Point().X;', None, 'stable field or array-slot storage'),
    ('generic-field', 'def cell=GenericCell(41);def Change[T](owner:GenericCell[T],value:T):void '
     '{def view:T=ref owner.Value;view=value;}Change(cell,42);System.Console.WriteLine(cell.Value);', '42', None),
    ('owned-projection-boundary', 'let cell[Owner]:Cell=Cell();def view=ref cell.Value;System.Console.WriteLine(view);',
     None, 'ownership-qualified destination'),
    ('ref-struct-closure-boundary', 'def Read(value:ref Point):void->int {def view=ref value.X;fun():int {view}} '
     'mutable point:Point=Point();_=Read(ref point);', None, 'cannot store ref/out parameters in closures'),
    ('ref-object-selected-value', 'def Read(value:ref Cell):void->int {def view=ref value.Value;fun():int {view}} '
     'mutable cell=Cell();mutable original=cell;def read=Read(ref cell);cell=Cell();original.Value=42;System.Console.WriteLine(read());', '42', None),
]

for name, body, expected, error in cases:
    if a.case and name not in a.case:
        continue
    source = prelude + (body + '\n' if name == 'module-field-initializer-order'
                        else 'Run():void {' + body + '} Run();\n')
    for suffix in ('.n', '.ns'):
        path = work / ('main' + suffix)
        path.write_text(source)
        command = (['dotnet', str(tc / 'ncc.exe'), str(path), '-out:' + str(work / 'program.dll'),
                    '-launcher-', '-target-references:' + str(tc / 'references'), '-no-color'] if suffix == '.n'
                   else ['dotnet', str(tc / 'nscript.exe'), 'run', str(path), '--no-cache'])
        result = subprocess.run(command, capture_output=True, text=True, timeout=120)
        diagnostic = result.stdout + result.stderr
        if error:
            assert result.returncode != 0 and error in diagnostic, (name, suffix, diagnostic)
        else:
            assert result.returncode == 0, (name, suffix, diagnostic)
            if suffix == '.n':
                result = subprocess.run(['dotnet', str(work / 'program.dll')], capture_output=True, text=True, timeout=30)
            assert result.returncode == 0 and result.stdout.strip() == expected, (name, suffix, result.stdout, result.stderr)
        print('PASS:', name, suffix, flush=True)

if not a.case or 'library-closures' in a.case:
    library = work / 'places.n'
    library.write_text('using Nemerle.Imperative;\n'
                       'public class Cell {public mutable Value:int=41;}\n'
                       'struct Point {public mutable X:int;}\n'
                       'public ReadCell(cell:Cell):void->int {def view=ref cell.Value; fun():int {view}}\n'
                       'public WriteSlot(values:array[int]):int->void {def view=ref values[0]; fun(value:int):void {view=value;}}\n'
                       'public Counter():void->int {mutable point:Point=Point();def view=ref point.X; '
                       'def Next():int {view++;view} Next}\n')
    result = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(library), '-target:library',
                             '-out:' + str(work / 'places.dll'), '-target-references:' + str(tc / 'references'), '-no-color'],
                            capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stdout + result.stderr
    library.rename(work / 'places.source')
    source = ('using places;def cell=Cell();def read=ReadCell(cell);cell.Value=42;System.Console.WriteLine(read()); '
              'def values=array[0];def write=WriteSlot(values);write(42);System.Console.WriteLine(values[0]); '
              'def next=Counter();System.Console.WriteLine(next());System.Console.WriteLine(next());\n')
    main = work / 'main.n'
    main.write_text(source)
    result = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(main), '-r:' + str(work / 'places.dll'),
                             '-out:' + str(work / 'program.dll'), '-launcher-',
                             '-target-references:' + str(tc / 'references'), '-no-color'],
                            capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stdout + result.stderr
    result = subprocess.run(['dotnet', str(work / 'program.dll')], capture_output=True, text=True, timeout=30)
    assert result.returncode == 0 and result.stdout.strip() == '42\n42\n1\n2', (result.stdout, result.stderr)
    assert not (work / 'Nemerle.Compiler.dll').exists()
    print('PASS: field/array/struct reference closures retain storage across a runtime-only DLL boundary', flush=True)
    script = work / 'library.ns'
    script.write_text('[assembly: DependsOn("places.dll")]\n' + source)
    result = subprocess.run(['dotnet', str(tc / 'nscript.exe'), 'run', str(script), '--no-cache'],
                            capture_output=True, text=True, timeout=120)
    assert result.returncode == 0 and result.stdout.strip() == '42\n42\n1\n2', (result.stdout, result.stderr)
    print('PASS: escaped nonlocal reference closures from a DLL as script', flush=True)
