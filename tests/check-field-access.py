#!/usr/bin/env python3
"""Check access and alias rules of shared and immutable policy-bearing fields."""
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
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-field-access-'))
print('Field access artifacts:', work, flush=True)
shutil.copy2(tc / 'Nemerle.dll', work / 'Nemerle.dll')
shutil.copy2(tc / 'ncc.runtimeconfig.json', work / 'program.runtimeconfig.json')
rules = 'using Nemerle.Imperative;rule Owner {owned;} rule Reader {shared;} rule Writer {exclusive;} rule Frozen {immutable;} '
shared = 'class Box {public decl View[Reader]:array[int]=array[42];} '
owned = 'class Bundle {public decl Values[Owner]:array[int]=array[42];} '
cases = [
    ('shared-read', shared + 'def box=Box();System.Console.WriteLine(box.View[0]);', '42', None),
    ('shared-length', shared + 'def box=Box();System.Console.WriteLine(box.View.Length);', '1', None),
    ('shared-element-write', shared + 'def box=Box();box.View[0]=43;', None, 'a shared field is read-only'),
    ('shared-slot-write', shared + 'def box=Box();box.View=array[43];', None, 'a shared field is read-only'),
    ('shared-alias', shared + 'def box=Box();mutable alias=box.View;alias[0]=43;', None, 'a borrowed field cannot escape'),
    ('shared-static-call', shared + 'def box=Box();System.Array.Clear(box.View,0,1);', None, 'a borrowed field cannot escape'),
    ('shared-method-call',
     'class Data {public mutable Value:int=42;public Change():void {Value=43;}} '
     'class Box {public decl View[Reader]:Data=Data();} Box().View.Change();', None, 'a shared field is read-only'),
    ('shared-copy', shared + 'def box=Box();def image=copy box.View;System.Console.WriteLine(image[0]);', '42', None),
    ('immutable-initializer', 'class Box {public decl Value[Frozen]:int=42;} System.Console.WriteLine(Box().Value);', '42', None),
    ('immutable-constructor', 'class Box {public decl Value[Frozen]:int;public this() {Value=42;}} System.Console.WriteLine(Box().Value);', '42', None),
    ('immutable-constructor-other-instance',
     'class Box {public decl Value[Frozen]:int;public this(n:int) {Value=n;}'
     'public this() {def other=Box(42);other.Value=43;}} _=Box();', None, 'an immutable field is read-only'),
    ('immutable-escaping-closure',
     'class Box {public decl Value[Frozen]:int=42;public Write():void->void {()=>{Value=43;}}} _=Box();', None, 'an immutable field is read-only'),
    ('immutable-slot-write', 'class Box {public decl Value[Frozen]:int=42;} def box=Box();box.Value=43;', None, 'an immutable field is read-only'),
    ('immutable-method-write', 'class Box {public decl Value[Frozen]:int=42;public Change():void {Value=43;}} Box().Change();', None, 'an immutable field is read-only'),
    ('immutable-ref-write',
     'class Box {public decl Value[Frozen]:int=42;} Write(value:ref int):void {value=43;} def box=Box();Write(ref box.Value);', None, 'an immutable field is read-only'),
    ('immutable-value-copy', 'class Box {public decl Value[Frozen]:int=42;} def box=Box();mutable value=box.Value;value++;System.Console.WriteLine(value);', '43', None),
    ('owned-root-shared-write', shared + 'Run():void {decl box[Owner]:Box=Box();box.View[0]=43;}Run();', None, 'a shared field is read-only'),
    ('owned-field-shared-borrow', owned +
     'Run():void {decl box[Owner]:Bundle=Bundle();decl view[Reader]:array[int]=box.Values;System.Console.WriteLine(view[0]);}Run();', '42', None),
    ('owned-field-borrow-owner-replace', owned +
     'Run():void {decl box[Owner]:Bundle=Bundle();decl view[Reader]:array[int]=box.Values;box=Bundle();_=view[0];}Run();', None, 'while it is borrowed'),
    ('owned-field-borrow-slot-replace', owned +
     'Run():void {decl box[Owner]:Bundle=Bundle();decl view[Reader]:array[int]=box.Values;box.Values=array[43];_=view[0];}Run();', None, 'a shared borrow is still active'),
    ('owned-field-borrow-readonly', owned +
     'Run():void {decl box[Owner]:Bundle=Bundle();decl view[Reader]:array[int]=box.Values;view[0]=43;}Run();', None, 'a shared borrow is read-only'),
    ('owned-field-borrow-alias-reject', owned +
     'Run():void {decl box[Owner]:Bundle=Bundle();decl view[Reader]:array[int]=box.Values;mutable alias=view;alias[0]=43;}Run();', None, 'a borrow cannot escape'),
    ('owned-field-borrow-ends', owned +
     'Run():void {decl box[Owner]:Bundle=Bundle();{decl view[Reader]:array[int]=box.Values;_=view[0];}'
     'box.Values=array[43];System.Console.WriteLine(box.Values[0]);}Run();', '43', None),
    ('owned-field-borrow-after-sibling-move',
     'class Bundle {public decl First[Owner]:array[int]=array[42];public decl Second[Owner]:array[int]=array[43];}'
     'Run():void {decl box[Owner]:Bundle=Bundle();decl first[Owner]:array[int]=box.First;'
     'decl view[Reader]:array[int]=box.Second;System.Console.WriteLine(view[0]);}Run();', '43', None),
    ('owned-tuple-shared-borrow',
     'Run():void {decl pair[Owner]:(array[int]*array[int])=(array[42],array[43]);'
     'decl view[Reader]:array[int]=pair[1];System.Console.WriteLine(view[0]);}Run();', '43', None),
    ('owned-field-borrow-disjoint-move',
     'class Bundle {public decl First[Owner]:array[int]=array[42];public decl Second[Owner]:array[int]=array[43];}'
     'Run():void {decl box[Owner]:Bundle=Bundle();decl view[Reader]:array[int]=box.Second;'
     'decl first[Owner]:array[int]=box.First;System.Console.WriteLine(view[0]+first[0]);}Run();', '85', None),
    ('owned-field-borrow-disjoint-replace',
     'class Bundle {public decl First[Owner]:array[int]=array[42];public decl Second[Owner]:array[int]=array[43];}'
     'Run():void {decl box[Owner]:Bundle=Bundle();decl view[Reader]:array[int]=box.Second;'
     'box.First=array[44];System.Console.WriteLine(view[0]+box.First[0]);}Run();', '87', None),
    ('unqualified-field-borrow-reject',
     'class Bundle {public mutable Values:array[int]=array[42];}'
     'Run():void {decl box[Owner]:Bundle=Bundle();decl view[Reader]:array[int]=box.Values;_=view[0];}Run();', None, 'a borrow needs'),
    ('owned-field-exclusive-borrow', owned +
     'Run():void {decl box[Owner]:Bundle=Bundle();{decl edit[Writer]:array[int]=box.Values;edit[0]=43;}'
     'System.Console.WriteLine(box.Values[0]);}Run();', '43', None),
    ('owned-index-exclusive-scalar',
     'Run():void {decl values[Owner]:array[int]=array[1,2];'
     '{decl edit[Writer]:int=values[0];edit=42;}'
     'System.Console.WriteLine(values[0]);}Run();', '42', None),
    ('owned-index-exclusive-selection',
     'Run():void {decl values[Owner]:array[int]=array[1,2];mutable index=0;'
     '{decl edit[Writer]:int=values[index];index=1;edit=42;}'
     'System.Console.WriteLine(values[0]);System.Console.WriteLine(values[1]);}Run();', '42\n2', None),
    ('owned-index-exclusive-once',
     'Run():void {decl values[Owner]:array[int]=array[1];mutable calls=0;'
     'def Index():int {calls++;0}'
     '{decl edit[Writer]:int=values[Index()];edit=41;edit=42;}'
     'System.Console.WriteLine(values[0]);System.Console.WriteLine(calls);}Run();', '42\n1', None),
    ('owned-index-exclusive-disjoint',
     'Run():void {decl values[Owner]:array[int]=array[1,2];'
     '{decl first[Writer]:int=values[0];decl second[Writer]:int=values[1];first=40;second=2;}'
     'System.Console.WriteLine(values[0]+values[1]);}Run();', '42', None),
    ('owned-index-exclusive-overlap',
     'Run():void {decl values[Owner]:array[int]=array[1,2];mutable index=0;'
     'decl first[Writer]:int=values[index];decl second[Writer]:int=values[0];first=40;second=2;}Run();',
     None, 'an exclusive borrow is still active'),
    ('owned-index-exclusive-selection-replace-reject',
     'Run():void {decl values[Owner]:array[int]=array[1];'
     'def Index():int {values=array[2];0}'
     'decl edit[Writer]:int=values[Index()];edit=42;}Run();',
     None, 'while it is borrowed'),
    ('owned-index-exclusive-nested',
     'Run():void {decl values[Owner]:array[array[int]]=array[array[1],array[2]];'
     '{decl edit[Writer]:array[int]=values[0];edit[0]=42;}'
     'System.Console.WriteLine(values[0][0]);}Run();', '42', None),
    ('owned-index-exclusive-published-reject',
     'class Published {public static mutable Alias:Published;public mutable Value:int;'
     'public this() {Alias=this;}}'
     'Run():void {decl values[Owner]:array[Published]=array[Published()];'
     'decl edit[Writer]:Published=values[0];edit.Value=42;}Run();',
     None, 'exclusive storage has not been established'),
    ('owned-index-exclusive-cleanup',
     'class Resource:System.IDisposable {public static mutable Drops:int;public this() {}'
     'public Dispose():void {Drops++;}}'
     'Run():void {decl values[Owner]:array[Resource]=array[Resource()];'
     '{decl edit[Writer]:Resource=values[0];edit=Resource();System.Console.WriteLine(Resource.Drops);}}'
     'Run();System.Console.WriteLine(Resource.Drops);', '1\n2', None),
    ('owned-field-exclusive-overlap', owned +
     'Run():void {decl box[Owner]:Bundle=Bundle();decl edit[Writer]:array[int]=box.Values;'
     'System.Console.WriteLine(box.Values[0]);edit[0]=43;}Run();', None, 'an exclusive borrow is still active'),
    ('owned-field-exclusive-writeback', owned +
     'Run():void {decl box[Owner]:Bundle=Bundle();{decl edit[Writer]:array[int]=box.Values;edit=array[44];}'
     'System.Console.WriteLine(box.Values[0]);}Run();', '44', None),
    ('owned-field-exclusive-nested-writeback',
     'class Inner {public decl Values[Owner]:array[int]=array[42];}'
     'class Outer {public decl Child[Owner]:Inner=Inner();}'
     'Run():void {decl box[Owner]:Outer=Outer();{decl edit[Writer]:array[int]=box.Child.Values;edit=array[45];}'
     'System.Console.WriteLine(box.Child.Values[0]);}Run();', '45', None),
    ('owned-field-exclusive-writeback-cleanup',
     'class Resource:System.IDisposable {public static mutable Drops:int;public this() {}'
     'public Dispose():void {Drops++;}}'
     'class Bundle {public decl Values[Owner]:array[Resource]=array[Resource()];}'
     'Run():void {decl box[Owner]:Bundle=Bundle();{decl edit[Writer]:array[Resource]=box.Values;'
     'edit=array[Resource()];System.Console.WriteLine(Resource.Drops);}}'
     'Run();System.Console.WriteLine(Resource.Drops);', '1\n2', None),
    ('owned-field-exclusive-published-holder',
     'class Published {public static mutable Alias:Published;public decl Values[Owner]:array[int]=array[42];'
     'public this() {Alias=this;}}'
     'Run():void {decl box[Owner]:Published=Published();decl edit[Writer]:array[int]=box.Values;edit[0]=43;}Run();',
     None, 'exclusive storage has not been established'),
    ('owned-field-exclusive-joined-constructors',
     'class Bundle {public decl Values[Owner]:array[int];'
     'public this() {Values=array[42];}public this(n:int) {Values=array[n];}}'
     'Run(change:bool):void {decl box[Owner]:Bundle=Bundle();if(change) box=Bundle(43);'
     '{decl edit[Writer]:array[int]=box.Values;edit[0]=44;}System.Console.WriteLine(box.Values[0]);}'
     'Run(false);Run(true);', '44\n44', None),
    ('owned-field-exclusive-joined-publication',
     'class Bundle {public static mutable Alias:Bundle;public decl Values[Owner]:array[int];'
     'public this() {Values=array[42];}public this(n:int) {Values=array[n];Alias=this;}}'
     'Run(change:bool):void {decl box[Owner]:Bundle=Bundle();if(change) box=Bundle(43);'
     'decl edit[Writer]:array[int]=box.Values;edit[0]=44;}Run(false);',
     None, 'exclusive storage has not been established'),
    ('exclusive-root-shared-referent-guard',
     'class Aliased {public static mutable Shared:array[int]=array[42];'
     'public Values:array[int]=Shared;}'
     'class Probe {public static Update():void {'
     'decl box[Owner]:Aliased=Aliased();decl edit[Writer]:Aliased=box;edit.Values[0]=43;}'
     'public static Guards():int {mutable count=0;'
     'mutable method=typeof(Probe).GetMethod("Update") :> System.Reflection.MethodInfo;'
     'mutable body=method.GetMethodBody() :> System.Reflection.MethodBody;'
     'foreach(local in body.LocalVariables) when((local.LocalType.FullName ?? "").Replace("+",".")=='
     '"Nemerle.synchronization_runtime.SynchronizationSegment") count++;count;}}'
     'Probe.Update();System.Console.WriteLine(Aliased.Shared[0]);System.Console.WriteLine(Probe.Guards());',
     '43\n1', None),
]
for name, code, expected, error in cases:
    if a.case and name not in a.case:
        continue
    source = work / 'main.n'
    source.write_text(rules + code + '\n')
    result = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(source),
                             '-out:' + str(work / 'program.dll'), '-launcher-',
                             '-target-references:' + str(tc / 'references'), '-no-color'],
                            capture_output=True, text=True, timeout=120)
    diagnostic = result.stdout + result.stderr
    assert 'internal compiler error' not in diagnostic.lower(), (name, diagnostic)
    if error:
        assert result.returncode != 0 and error in diagnostic, (name, diagnostic)
    else:
        assert result.returncode == 0, (name, diagnostic)
        result = subprocess.run(['dotnet', str(work / 'program.dll')], capture_output=True, text=True, timeout=30)
        assert result.returncode == 0 and result.stdout.strip() == expected, (name, result.stdout, result.stderr)
    print('PASS:', name, 'as source', flush=True)
    script = work / 'main.ns'
    script.write_text(source.read_text())
    result = subprocess.run(['dotnet', str(tc / 'nscript.exe'), 'run', str(script), '--no-cache'],
                            capture_output=True, text=True, timeout=120)
    diagnostic = result.stdout + result.stderr
    assert 'internal compiler error' not in diagnostic.lower(), (name, diagnostic)
    if error:
        assert result.returncode != 0 and error in diagnostic, (name, diagnostic)
    else:
        assert result.returncode == 0 and result.stdout.strip() == expected, (name, diagnostic)
    print('PASS:', name, 'as script', flush=True)

if not a.case or 'dll' in a.case:
    producer = work / 'field_api.n'
    producer.write_text('public rule Reader {shared;} public rule Frozen {immutable;} '
                        'public rule Owner {owned;} public rule Writer {exclusive;} '
                        'public class Bundle {public decl Values[Owner]:array[int]=array[42];}'
                        'public class Published {public static mutable Alias:Published;'
                        'public decl Values[Owner]:array[int]=array[42];public this() {Alias=this;}}'
                        'public class Box {public decl View[Reader]:array[int]=array[42];'
                        'public decl Number[Frozen]:int=42;}\n')
    library = work / 'field_api.dll'
    built = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(producer), '-target:library',
                            '-out:' + str(library), '-launcher-',
                            '-target-references:' + str(tc / 'references'), '-no-color'],
                           capture_output=True, text=True, timeout=120)
    assert built.returncode == 0, built.stdout + built.stderr
    producer.rename(work / 'field_api.source')
    for name, text, error in [
        ('dll-read', 'System.Console.WriteLine(Box().View[0]+Box().Number);', None),
        ('dll-shared-write', 'def box=Box();box.View[0]=43;', 'a shared field is read-only'),
        ('dll-immutable-write', 'def box=Box();box.Number=43;', 'an immutable field is read-only'),
        ('dll-alias', 'mutable alias=Box().View;alias[0]=43;', 'a borrowed field cannot escape'),
        ('dll-exclusive-writeback',
         'Run():void {decl box[Owner]:Bundle=Bundle();{decl edit[Writer]:array[int]=box.Values;edit=array[84];}'
         'System.Console.WriteLine(box.Values[0]);}Run();', None),
        ('dll-exclusive-published-holder',
         'Run():void {decl box[Owner]:Published=Published();decl edit[Writer]:array[int]=box.Values;edit[0]=43;}Run();',
         'exclusive storage has not been established'),
    ]:
        consumer = work / 'main.n'
        consumer.write_text('using field_api;' + text + '\n')
        built = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(consumer), '-r:' + str(library),
                                '-out:' + str(work / 'program.dll'), '-launcher-',
                                '-target-references:' + str(tc / 'references'), '-no-color'],
                               capture_output=True, text=True, timeout=120)
        diagnostic = built.stdout + built.stderr
        assert 'internal compiler error' not in diagnostic.lower(), (name, diagnostic)
        if error:
            assert built.returncode != 0 and error in diagnostic, (name, diagnostic)
        else:
            assert built.returncode == 0, (name, diagnostic)
            ran = subprocess.run(['dotnet', str(work / 'program.dll')], capture_output=True, text=True, timeout=30)
            assert ran.returncode == 0 and ran.stdout.strip() == '84', (name, ran.stdout, ran.stderr)
        print('PASS:', name, 'with producer source removed', flush=True)
