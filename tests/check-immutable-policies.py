#!/usr/bin/env python3
"""Check immutable variable policies without changing CLR representations."""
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
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-immutable-policies-'))
print('Immutable policy artifacts:', work, flush=True)
shutil.copy2(tc / 'Nemerle.dll', work / 'Nemerle.dll')
shutil.copy2(tc / 'ncc.runtimeconfig.json', work / 'program.runtimeconfig.json')
prefix = '''using Nemerle.Imperative;
rule Frozen { immutable; }
rule Owner { owned; }
rule Writer { exclusive; }
sealed class Data { public Value:int; public this(value:int) { Value=value; } }
sealed class Box[T] { public Value:T; public this(value:T) { Value=value; } }
sealed class MutableData { public mutable Value:int=42; }
sealed class HiddenArray { private values:array[int]=array[42]; }
'''
cases = [
    ('concrete-immutable-module-copy', 'mutable value=Data(42);def saved:Data=copy value;value=Data(43);System.Console.WriteLine(saved.Value);', '42', None),
    ('concrete-immutable-field-copy', 'class Holder {public static mutable Value:Data;}mutable value=Data(42);Holder.Value=copy value;value=Data(43);System.Console.WriteLine(Holder.Value.Value);', '42', None),
    ('concrete-immutable-array-copy', 'Run():void {mutable values=array[Data(42)];def saved:Nemerle.snapshot_runtime.FrozenArray[Data]=copy values;values[0]=Data(43);System.Console.WriteLine(saved[0].Value);}Run();', '42', None),
    ('concrete-immutable-struct-copy-receiver', 'struct Native {public Value:int;public this(value:int) {Value=value;}public Reset():void {this=Native(43);}}Run():void {mutable value=Native(42);def saved:Native=copy value;saved.Reset();}Run();', None, 'immutable'),
    ('shared-struct-replaced-deep', 'rule View {shared;} struct Native {public Value:int;public this(value:int) {Value=value;}public Reset():void {this=Native(43);}public Again():void {Reset();}public Read():int {Value}}Run():void {mutable value=Native(42);let saved[View]:Native=value;saved.Again();}Run();', None, 'changes its object'),
    ('concrete-immutable-inherited-copy', 'class Parent {public Value:int=42;} sealed class Child:Parent {} Run():void {mutable value=Child();def saved:Child=copy value;System.Console.WriteLine(saved.Value);}Run();', '42', None),
    ('concrete-immutable-native-copy', 'Run():void {mutable value=Data(42);def saved:Data=copy value;System.Console.WriteLine(saved.Value);}Run();', '42', None),
    ('generic-immutable-proof', 'Read[T](value:T):T where T:Frozen {let frozen[Frozen]:T=value; frozen} System.Console.WriteLine(Read.[int](42));', '42', None),
    ('generic-immutable-data', 'Read[T](value:T):T where T:Frozen {let frozen[Frozen]:T=value; frozen} System.Console.WriteLine(Read.[Data](Data(42)).Value);', '42', None),
    ('generic-immutable-inference', 'Read[T](value:T):T where T:Frozen {let frozen[Frozen]:T=value; frozen} System.Console.WriteLine(Read(42));', '42', None),
    ('generic-immutable-reference-method', 'Read[T](value:T):bool where T:class,Frozen {let frozen[Frozen]:T=value; frozen.GetType()==typeof(Data)} System.Console.WriteLine(Read.[Data](Data(42)));', 'True', None),
    ('generic-immutable-forwarding', 'Read[T](value:T):T where T:Frozen {let frozen[Frozen]:T=value; frozen} Forward[U](value:U):U where U:Frozen {Read.[U](value)} System.Console.WriteLine(Forward.[int](42));', '42', None),
    ('generic-immutable-mutable-argument', 'Read[T](value:T):T where T:Frozen {let frozen[Frozen]:T=value; frozen} _=Read.[MutableData](MutableData());', None, 'immutable'),
    ('generic-immutable-array-argument', 'Read[T](value:T):T where T:Frozen {let frozen[Frozen]:T=value; frozen} _=Read.[array[int]](array[42]);', None, 'immutable'),
    ('generic-immutable-unproven-parameter', 'Read[T](value:T):T {let frozen[Frozen]:T=value; frozen} _=Read.[int](42);', None, 'provably immutable'),
    ('generic-immutable-unproven-forwarding', 'Read[T](value:T):T where T:Frozen {value} Forward[U](value:U):U {Read.[U](value)} _=Forward.[int](42);', None, 'immutable'),
    ('generic-immutable-class', 'sealed class FrozenBox[T] where T:Frozen {public Value:T; public this(value:T) {Value=value;}} Run():void {let box[Frozen]:FrozenBox[int]=FrozenBox.[int](42); System.Console.WriteLine(box.Value);} Run();', '42', None),
    ('generic-immutable-class-mutable-argument', 'sealed class FrozenBox[T] where T:Frozen {public Value:T; public this(value:T) {Value=value;}} _=FrozenBox.[MutableData](MutableData());', None, 'immutable'),
    ('generic-owned-rule-is-not-a-type-bound', 'Read[T](value:T):T where T:Owner {value} _=Read.[int](42);', None, 'only an immutable rule'),
    ('generic-immutable-override-strengthening', 'class Base {public virtual Read[T](value:T):T {value}} class Bad:Base {public override Read[T](value:T):T where T:Frozen {value}} _=Bad();', None, 'inherited from the base method'),
    ('generic-immutable-override-inherits', 'class Base {public virtual Read[T](value:T):T where T:Frozen {value}} class Derived:Base {public override Read[T](value:T):T {let frozen[Frozen]:T=value; frozen}} System.Console.WriteLine(Derived().Read.[int](42));', '42', None),
    ('generic-immutable-pseudo', 'pseudo T; Read(value:T):T where T:Frozen {let frozen[Frozen]:T=value; frozen} System.Console.WriteLine(Read(42));', '42', None),
    ('generic-immutable-def-copy', 'Read[T](value:T):T where T:Frozen {mutable cell:T=value; def saved:T=cell; saved} System.Console.WriteLine(Read.[int](42));', '42', None),
    ('generic-immutable-explicit-copy', 'Read[T](value:T):T where T:Frozen {mutable cell:T=value; def saved:T=copy cell; saved} System.Console.WriteLine(Read.[Data](Data(42)).Value);', '42', None),
    ('generic-immutable-copy-retains-value', 'Read[T](value:T,other:T):T where T:Frozen {mutable cell:T=value; def saved:T=cell; cell=other; saved} System.Console.WriteLine(Read.[int](42,43));', '42', None),
    ('generic-immutable-copy-capture', 'Read[T](value:T):void->T where T:Frozen {mutable cell:T=value; def saved:T=cell; fun():T {saved}} System.Console.WriteLine(Read.[int](42)());', '42', None),
    ('generic-immutable-array-copy', 'Read[T](value:T,other:T):T where T:Frozen {mutable values:array[T]=array[value]; def saved=copy values; values[0]=other; saved[0]} System.Console.WriteLine(Read.[int](42,43));', '42', None),
    ('generic-immutable-array-data', 'Read[T](value:T,other:T):T where T:Frozen {mutable values:array[T]=array[value]; def saved=copy values; values[0]=other; saved[0]} System.Console.WriteLine(Read.[Data](Data(42),Data(43)).Value);', '42', None),
    ('generic-immutable-nested-array-copy', 'Read[T](value:T,other:T):T where T:Frozen {mutable values:array[array[T]]=array[array[value]]; def saved=copy values; values[0][0]=other; saved[0][0]} System.Console.WriteLine(Read.[Data](Data(42),Data(43)).Value);', '42', None),
    ('generic-immutable-payload-copy', 'class Payload[T] where T:Frozen {public mutable Value:T; public this(value:T) {Value=value;}} Read[T](value:T,other:T):T where T:Frozen {mutable payload:Payload[T]=Payload(value); def saved=copy payload; payload.Value=other; saved.Value} System.Console.WriteLine(Read.[Data](Data(42),Data(43)).Value);', '42', None),
    ('runtime-native-copy-rejects-array', 'try {_=Nemerle.snapshot_runtime.CopyObject.[array[int],array[int]](array[42]);} catch {| _ is System.NotSupportedException=>System.Console.WriteLine(42);}', '42', None),
    ('runtime-native-copy-rejects-mutable-data', 'try {_=Nemerle.snapshot_runtime.CopyObject.[MutableData,MutableData](MutableData());} catch {| _ is System.NotSupportedException=>System.Console.WriteLine(42);}', '42', None),
    ('generic-immutable-reserved-metadata', '[Nemerle.Internal.ImmutableGenericConstraint("1|0")] Read[T](value:T):T {value} _=Read.[int](42);', None, 'metadata is generated by the compiler'),
    ('scalar', 'Run():void { let x[Frozen]:int=42; System.Console.WriteLine(x); } Run();', '42', None),
    ('scalar-copy', 'Run():void { mutable source=42; let x[Frozen]:int=source; source=43; System.Console.WriteLine(x); } Run();', '42', None),
    ('rebind', 'Run():void { let x[Frozen]:int=42; x=43; } Run();', None, 'immutable binding is read-only'),
    ('uninitialized', 'Run():void { let x[Frozen]:int; } Run();', None, 'requires an initializer'),
    ('ref-write', 'Change(x:ref int):void {x=43;} Run():void { let x[Frozen]:int=42; Change(ref x); } Run();', None, 'read-only'),
    ('readonly-data', 'Run():void { let x[Frozen]:Data=Data(42); System.Console.WriteLine(x.Value); System.Console.WriteLine(x.GetType()==typeof(Data)); } Run();', '42\nTrue', None),
    ('mutable-data', 'Run():void { let x[Frozen]:MutableData=MutableData(); } Run();', None, 'provably immutable'),
    ('readonly-array-field', 'Run():void { let x[Frozen]:HiddenArray=HiddenArray(); } Run();', None, 'provably immutable'),
    ('generic-data', 'Run():void { let x[Frozen]:Box[Data]=Box(Data(42)); System.Console.WriteLine(x.Value.Value); } Run();', '42', None),
    ('generic-mutable', 'Run():void { let x[Frozen]:Box[MutableData]=Box(MutableData()); } Run();', None, 'provably immutable'),
    ('array', 'Run():void { let x[Frozen]:array[int]=array[42]; } Run();', None, 'provably immutable'),
    ('snapshot', 'Run():void { mutable source=array[42]; def snapshot=copy source; let x[Frozen]:Nemerle.snapshot_runtime.FrozenArray[int]=snapshot; source[0]=43; System.Console.WriteLine(x[0]); } Run();', '42', None),
    ('ordinary-alias', 'Run():void { let x[Frozen]:Data=Data(42); def y:Data=x; System.Console.WriteLine(y.Value); System.Console.WriteLine(x.Value); } Run();', '42\n42', None),
    ('escaped-closure', 'Make():void->int { let x[Frozen]:Data=Data(42); fun() {x.Value} } def f=Make(); System.Console.WriteLine(f());', '42', None),
    ('closure-rebind', 'Make():void->int { let x[Frozen]:int=42; fun() {x=43; x} } def f=Make(); System.Console.WriteLine(f());', None, 'read-only'),
    ('closure-ref-write', 'Change(x:ref int):void {x=43;} Make():void->int { let x[Frozen]:int=42; fun() {Change(ref x); x} } def f=Make(); System.Console.WriteLine(f());', None, 'read-only'),
    ('ordinary-return', 'Make():Data { let x[Frozen]:Data=Data(42); x } System.Console.WriteLine(Make().Value);', '42', None),
    ('ordinary-call', 'Read(value:Data):int { value.Value } Run():void { let x[Frozen]:Data=Data(42); System.Console.WriteLine(Read(x)); } Run();', '42', None),
    ('parameter', 'Read(value[Frozen]:Data):int {value.Value} System.Console.WriteLine(Read(Data(42)));', '42', None),
    ('parameter-mutable', 'Read(value[Frozen]:MutableData):int {value.Value} System.Console.WriteLine(Read(MutableData()));', None, 'provably immutable'),
    ('parameter-rebind', 'Read(value[Frozen]:int):int {value=43; value} System.Console.WriteLine(Read(42));', None, 'read-only'),
    ('exclusive-rejected', 'Run():void { let x[Frozen]:int=42; let y[Writer]:int=x; y=43; } Run();', None, 'read-only'),
    ('resource-rejected', 'sealed class Resource:System.IDisposable { public Dispose():void {} } Run():void { let x[Frozen]:Resource=Resource(); } Run();', None, 'provably immutable'),
    ('polymorphic-rejected', 'class Base { public Value:int=42; } class Derived:Base {public mutable Other:int=1;} Run():void {let x[Frozen]:Base=Derived();} Run();', None, 'provably immutable'),
    ('inherited-readonly', 'class Base {private Value:int=42; public Read():int {Value}} sealed class Derived:Base {} Run():void {let x[Frozen]:Derived=Derived(); System.Console.WriteLine(x.Read());} Run();', '42', None),
    ('inherited-mutable', 'class Base {private mutable Value:int=42;} sealed class Derived:Base {} Run():void {let x[Frozen]:Derived=Derived();} Run();', None, 'provably immutable'),
    ('inherited-generic', 'class Base[T] {public Value:T; public this(value:T) {Value=value;}} sealed class Derived[T]:Base[T] {public this(value:T) {base(value);}} Run():void {let x[Frozen]:Derived[Data]=Derived(Data(42)); System.Console.WriteLine(x.Value.Value);} Run();', '42', None),
    ('inherited-generic-mutable', 'class Base[T] {public Value:T; public this(value:T) {Value=value;}} sealed class Derived[T]:Base[T] {public this(value:T) {base(value);}} Run():void {let x[Frozen]:Derived[MutableData]=Derived(MutableData());} Run();', None, 'provably immutable'),
    ('native-handle-rejected', 'Run():void {let x[Frozen]:System.IntPtr=System.IntPtr.Zero;} Run();', None, 'provably immutable'),
    ('readonly-struct', 'struct DataValue { public Value:int; public this(value:int) {Value=value;} } Run():void {let x[Frozen]:DataValue=DataValue(42); System.Console.WriteLine(x.Value);} Run();', '42', None),
]
for name, source, expected, error in cases:
    if a.case and name not in a.case:
        continue
    main = work / 'main.n'
    main.write_text(prefix + source + '\n')
    built = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(main), '-out:' + str(work / 'program.dll'),
                            '-launcher-', '-target-references:' + str(tc / 'references'), '-no-color'],
                           capture_output=True, text=True, timeout=120)
    diagnostic = built.stdout + built.stderr
    assert 'internal compiler error' not in diagnostic.lower(), (name, diagnostic)
    if error:
        assert built.returncode != 0 and error in diagnostic, (name, diagnostic)
    else:
        assert built.returncode == 0, (name, diagnostic)
        ran = subprocess.run(['dotnet', str(work / 'program.dll')], capture_output=True, text=True, timeout=30)
        assert ran.returncode == 0 and ran.stdout.strip() == expected, (name, ran.stdout, ran.stderr)
    print('PASS:', name, flush=True)

    if (tc / 'nscript.exe').exists():
        script = work / 'check.ns'
        script.write_text(prefix + source + '\n')
        ran = subprocess.run(['dotnet', str(tc / 'nscript.exe'), '--cache-dir', str(work / 'cache'), 'run', str(script)],
                             capture_output=True, text=True, timeout=120)
        diagnostic = ran.stdout + ran.stderr
        assert 'internal compiler error' not in diagnostic.lower(), (name, 'script', diagnostic)
        if error:
            assert ran.returncode != 0 and error in diagnostic, (name, 'script', diagnostic)
        else:
            assert ran.returncode == 0 and ran.stdout.strip() == expected, (name, 'script', diagnostic)
        print('PASS:', name, 'as script', flush=True)


# Immutable snapshot values can be stored globally. A top-level binding with an explicit policy is a local of the
# top-level code (lexical storage, ended where that code ends), not the module's state: it builds and runs, and the
# file's functions do not see it.
for name, declaration, builds in [
    ('explicit-immutable-module-policy', 'let saved[Frozen]:Data=Data(42);_=saved;', True),
    ('explicit-owned-module-policy', 'let saved[Owner]:array[int]=array[42];_=saved;', True),
    ('explicit-policy-not-module-state', 'Peek():int { saved.Length } let saved[Owner]:array[int]=array[42];_=saved;', False),
]:
    main = work / 'module_policy.n'
    main.write_text(prefix + declaration + '\n')
    built = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(main), '-out:' + str(work / 'program.dll'),
                            '-launcher-', '-target-references:' + str(tc / 'references'), '-no-color'],
                           capture_output=True, text=True, timeout=120)
    diagnostic = built.stdout + built.stderr
    assert 'internal compiler error' not in diagnostic.lower(), (name, diagnostic)
    if builds:
        assert built.returncode == 0, (name, diagnostic)
        ran = subprocess.run(['dotnet', str(work / 'program.dll')], capture_output=True, text=True, timeout=60)
        assert ran.returncode == 0, (name, ran.stdout + ran.stderr)
    else:
        assert built.returncode != 0 and 'unbound name' in diagnostic, (name, diagnostic)
    print('PASS:', name, flush=True)

# CLR init setters can write initonly backing fields outside a constructor.
# A readonly-field proof alone must not classify such a public API as immutable.
csc = None
for line in subprocess.run(['dotnet', '--list-sdks'], capture_output=True, text=True).stdout.splitlines():
    version, root = line.split(' ', 1)
    candidate = pathlib.Path(root.strip('[]')) / version / 'Roslyn' / 'bincore' / 'csc.dll'
    if candidate.exists():
        csc = candidate
if csc:
    foreign = work / 'ClrData.cs'
    foreign.write_text('''namespace ClrData {
public sealed class ReadonlyData { public readonly int Value=42; }
public sealed class InitData { public int Value { get; init; }=42; }
public sealed class ReadonlyArray { public readonly int[] Values=new[]{42}; }
public class InitBase { public int Value { get; init; }=42; }
public sealed class InitDerived:InitBase {}
public interface IReset {void Reset();}
public struct Swappable : IReset {
  public readonly int Value;
  public Swappable(int value) { Value=value; }
  public void Reset() {this=new Swappable(43);}
}
public static class BadConstraints {
  [Nemerle.Internal.ImmutableGenericConstraint("2|0")]
  public static T Version<T>(T value)=>value;
  [Nemerle.Internal.ImmutableGenericConstraint("1|1")]
  public static T Index<T>(T value)=>value;
  [Nemerle.Internal.ImmutableGenericConstraint("1|0,0")]
  public static T Duplicate<T>(T value)=>value;
}
[Nemerle.Internal.ImmutableGenericConstraint("1|0")]
public class BadClassConstraint {}
}''')
    built = subprocess.run(['dotnet', str(csc), '-nologo', '-target:library', '-out:' + str(work / 'ClrData.dll'),
                            *['-r:' + str(r) for r in sorted((tc / 'references').glob('*.dll'))],
                            '-r:' + str(tc / 'Nemerle.dll'), str(foreign)],
                           capture_output=True, text=True, timeout=120)
    assert built.returncode == 0, built.stdout + built.stderr
    for name, body, error in [
        ('CLR-readonly-fields', 'let x[Frozen]:ClrData.ReadonlyData=ClrData.ReadonlyData(); System.Console.WriteLine(x.Value);', None),
        ('CLR-init-setter', 'let x[Frozen]:ClrData.InitData=ClrData.InitData();', 'provably immutable'),
        ('CLR-inherited-init-setter', 'let x[Frozen]:ClrData.InitDerived=ClrData.InitDerived();', 'provably immutable'),
        ('CLR-struct-receiver', 'let x[Frozen]:ClrData.Swappable=ClrData.Swappable(42); x.Reset();', 'a borrow cannot call `Reset'),
        ('CLR-generic-struct-receiver', 'def Reset[T](value:T):void where T:Frozen,ClrData.IReset {let frozen[Frozen]:T=value; frozen.Reset();} Reset.[ClrData.Swappable](ClrData.Swappable(42));', 'a borrow cannot call `Reset'),
        ('CLR-boxed-struct-copy', 'let frozen[Frozen]:ClrData.Swappable=ClrData.Swappable(42); (frozen:ClrData.IReset).Reset(); System.Console.WriteLine(frozen.Value);', None),
        ('CLR-generic-copy-struct-receiver', 'def Reset[T](value:T):void where T:Frozen,ClrData.IReset {mutable cell:T=value; def frozen:T=copy cell; frozen.Reset();} Reset.[ClrData.Swappable](ClrData.Swappable(42));', 'a borrow cannot call `Reset'),
        ('CLR-generic-snapshot-field-copy', 'def Read[T](value:T):T where T:Frozen,ClrData.IReset {mutable payload:Payload[T]=Payload(value); def frozen=copy payload; frozen.Value.Reset(); frozen.Value} System.Console.WriteLine(Read.[ClrData.Swappable](ClrData.Swappable(42)).Value);', None),
        ('CLR-runtime-copy-rejects-init-setter', 'try {_=Nemerle.snapshot_runtime.CopyObject.[ClrData.InitData,ClrData.InitData](ClrData.InitData());} catch {| _ is System.NotSupportedException=>System.Console.WriteLine(42);}', None),
        ('CLR-runtime-copy-rejects-array-field', 'try {_=Nemerle.snapshot_runtime.CopyObject.[ClrData.ReadonlyArray,ClrData.ReadonlyArray](ClrData.ReadonlyArray());} catch {| _ is System.NotSupportedException=>System.Console.WriteLine(42);}', None),
        ('CLR-generic-contract-version', '_=ClrData.BadConstraints.Version.[int](42);', 'unsupported immutable generic constraint'),
        ('CLR-generic-contract-index', '_=ClrData.BadConstraints.Index.[int](42);', 'invalid immutable generic parameter index'),
        ('CLR-generic-contract-duplicate', '_=ClrData.BadConstraints.Duplicate.[int](42);', 'invalid immutable generic parameter index'),
        ('CLR-class-contract-index', '_=ClrData.BadClassConstraint();', 'invalid immutable generic parameter index'),
    ]:
        main = work / 'main.n'
        extra = ('class Payload[T] where T:Frozen {public mutable Value:T; public this(value:T) {Value=value;}}\n'
                 if name == 'CLR-generic-snapshot-field-copy' else '')
        main.write_text('rule Frozen {immutable;} ' + extra + 'Run():void {' + body + '} Run();\n')
        built = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(main), '-r:' + str(work / 'ClrData.dll'),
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
            assert ran.returncode == 0 and ran.stdout.strip() == '42', (name, ran.stdout, ran.stderr)
        print('PASS:', name, flush=True)

library = work / 'immutable_lib.n'
library.write_text('public rule Frozen { immutable; } '
                   'public sealed class Data { public Value:int; public this(value:int) {Value=value;} } '
                   'public sealed class MutableData { public mutable Value:int=42; } '
                   'public Read(value[Frozen]:Data):int {value.Value}\n'
                   'public Identity[T](value:T):T where T:Frozen {let frozen[Frozen]:T=value; frozen}\n'
                   'public sealed class FrozenBox[T] where T:Frozen {public Value:T; public this(value:T) {Value=value;}}\n'
                   'public abstract class GenericBase {public abstract Read[T](value:T):T where T:Frozen;}\n'
                   'public class GenericMask {public static Answer():int {Identity.[int](42)}}\n')
built = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(library), '-target:library',
                        '-out:' + str(work / 'immutable_lib.dll'), '-target-references:' + str(tc / 'references'),
                        '-no-color'], capture_output=True, text=True, timeout=120)
assert built.returncode == 0, built.stdout + built.stderr
library.rename(work / 'immutable_lib.source')
for name, source, error in [
    ('DLL-parameter', 'System.Console.WriteLine(Read(Data(42)));', None),
    ('DLL-rule-and-layout', 'Run():void {let x[Frozen]:Data=Data(42); def y:Data=x; System.Console.WriteLine(y.Value);} Run();', None),
    ('DLL-mutable-layout', 'Run():void {let x[Frozen]:MutableData=MutableData();} Run();', 'provably immutable'),
    ('DLL-immutable-generic', 'System.Console.WriteLine(Identity.[int](42));', None),
    ('DLL-immutable-generic-data', 'System.Console.WriteLine(Identity.[Data](Data(42)).Value);', None),
    ('DLL-immutable-generic-mutable', '_=Identity.[MutableData](MutableData());', 'immutable'),
    ('DLL-immutable-generic-class', 'System.Console.WriteLine(FrozenBox.[int](42).Value);', None),
    ('DLL-immutable-generic-class-mutable', '_=FrozenBox.[MutableData](MutableData());', 'immutable'),
    ('DLL-immutable-generic-override', 'class Derived:GenericBase {public override Read[T](value:T):T {let frozen[Frozen]:T=value; frozen}} System.Console.WriteLine(Derived().Read.[int](42));', None),
]:
    main = work / 'main.n'
    main.write_text('using immutable_lib;\n' + source + '\n')
    built = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(main), '-r:' + str(work / 'immutable_lib.dll'),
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
        assert ran.returncode == 0 and ran.stdout.strip() == '42', (name, ran.stdout, ran.stderr)
    print('PASS:', name, flush=True)

    if (tc / 'nscript.exe').exists():
        script = work / 'library_check.ns'
        script.write_text('[assembly: DependsOn("immutable_lib.dll")]\nusing immutable_lib;\n' + source + '\n')
        ran = subprocess.run(['dotnet', str(tc / 'nscript.exe'), '--cache-dir', str(work / 'library-cache'), 'run', str(script)],
                             capture_output=True, text=True, timeout=120)
        diagnostic = ran.stdout + ran.stderr
        assert 'internal compiler error' not in diagnostic.lower(), (name, 'script', diagnostic)
        if error:
            assert ran.returncode != 0 and error in diagnostic, (name, 'script', diagnostic)
        else:
            assert ran.returncode == 0 and ran.stdout.strip() == '42', (name, 'script', diagnostic)
        print('PASS:', name, 'as script', flush=True)

if csc:
    for name, expression, accepted in [
        ('CLR-immutable-generic-method', 'immutable_lib.Identity<int>(42)', False),
        ('CLR-immutable-generic-class', 'new immutable_lib.FrozenBox<int>(42).Value', False),
        ('CLR-immutable-generic-mask', 'immutable_lib.GenericMask.Answer()', True),
    ]:
        caller = work / 'GenericCaller.cs'
        caller.write_text('public static class GenericCaller {public static int Read()=>'+expression+';}')
        result = subprocess.run(['dotnet', str(csc), '-nologo', '-target:library',
                                 '-out:' + str(work / 'GenericCaller.dll'),
                                 *['-r:' + str(r) for r in sorted((tc / 'references').glob('*.dll'))],
                                 '-r:' + str(tc / 'Nemerle.dll'), '-r:' + str(work / 'immutable_lib.dll'), str(caller)],
                                capture_output=True, text=True, timeout=120)
        diagnostic = result.stdout + result.stderr
        assert (result.returncode == 0) == accepted, (name, diagnostic)
        if not accepted:
            assert 'NemerleImmutableGenerics' in diagnostic, (name, diagnostic)
        print('PASS:', name, flush=True)
