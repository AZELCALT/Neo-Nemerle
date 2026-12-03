#!/usr/bin/env python3
"""Checked borrowed results retain their source parameter's owned-field origin."""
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
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-borrowed-projections-'))
print('Borrowed projection artifacts:', work, flush=True)
shutil.copy2(tc / 'Nemerle.dll', work / 'Nemerle.dll')
shutil.copy2(tc / 'ncc.runtimeconfig.json', work / 'program.runtimeconfig.json')
prefix = ('using Nemerle.Imperative;rule Owner {owned;}rule Reader {shared;}rule Writer {exclusive;}'
          'sealed class Box {public decl Left[Owner]:array[int]=array[40];'
          'public decl Right[Owner]:array[int]=array[2];}')
shared = ('[Nemerle.Internal.BorrowedResult(0)] '
          'ReadLeft(decl box[Reader]:Box):array[int] {box.Left}')
exclusive = ('[Nemerle.Internal.BorrowedResult(0)] '
             'WriteLeft(decl box[Writer]:Box):array[int] {box.Left}')
private_shared = ('sealed class PrivateBox {private decl Data[Owner]:array[int]=array[40];'
                  '[Nemerle.Internal.BorrowedResult(0)] '
                  'public static Read(decl box[Reader]:PrivateBox):array[int] {box.Data}}')
private_exclusive = (private_shared[:-1] + '[Nemerle.Internal.BorrowedResult(0)] '
                     'public static Write(decl box[Writer]:PrivateBox):array[int] {box.Data}}')
private_counter = ('sealed class PrivateCounter {private decl Value[Owner]:int=41;'
                   '[Nemerle.Internal.BorrowedResult(0)] '
                   'public static Borrow(decl box[Writer]:PrivateCounter):int {box.Value}'
                   '[Nemerle.Internal.BorrowedResult(0)] '
                   'public static Read(decl box[Reader]:PrivateCounter):int {box.Value}}')
private_generic = private_exclusive.replace('PrivateBox', 'GenericPrivate[T]')
private_volatile_box = private_exclusive.replace('PrivateBox', 'VolatilePrivateBox').replace('private decl', 'private volatile decl')
private_volatile_counter = private_counter.replace('PrivateCounter', 'VolatilePrivateCounter').replace('private decl', 'private volatile decl')
cases = [
    ('private-shared-field-result', private_shared +
     'decl box[Owner]:PrivateBox=PrivateBox();'
     '{decl view[Reader]:array[int]=PrivateBox.Read(box);System.Console.WriteLine(view[0]+2);}',
     '42', None),
    ('private-shared-field-readonly', private_shared +
     'decl box[Owner]:PrivateBox=PrivateBox();'
     'decl view[Reader]:array[int]=PrivateBox.Read(box);view[0]=42;', None, 'read-only'),
    ('private-shared-field-owner-overlap', private_shared +
     'decl box[Owner]:PrivateBox=PrivateBox();'
     'decl view[Reader]:array[int]=PrivateBox.Read(box);'
     'decl writer[Writer]:PrivateBox=box;', None, 'borrow'),
    ('private-exclusive-field-result', private_exclusive +
     'decl box[Owner]:PrivateBox=PrivateBox();'
     '{decl view[Writer]:array[int]=PrivateBox.Write(box);view[0]=42;}'
     '{decl view[Reader]:array[int]=PrivateBox.Read(box);System.Console.WriteLine(view[0]);}', '42', None),
    ('private-exclusive-field-rebind', private_exclusive +
     'decl box[Owner]:PrivateBox=PrivateBox();'
     '{decl view[Writer]:array[int]=PrivateBox.Write(box);view=array[42];}'
     '{decl view[Reader]:array[int]=PrivateBox.Read(box);System.Console.WriteLine(view[0]);}', '42', None),
    ('private-exclusive-native-address', private_counter +
     'decl box[Owner]:PrivateCounter=PrivateCounter();'
     '{decl view[Writer]:int=PrivateCounter.Borrow(box);_=System.Threading.Interlocked.Increment(ref view);}'
     '{decl read[Reader]:int=PrivateCounter.Read(box);System.Console.WriteLine(read);}', '42', None),
    ('private-volatile-exclusive-rebind', private_exclusive.replace('private decl', 'private volatile decl') +
     'decl box[Owner]:PrivateBox=PrivateBox();'
     '{decl view[Writer]:array[int]=PrivateBox.Write(box);view=array[42];}'
     '{decl read[Reader]:array[int]=PrivateBox.Read(box);System.Console.WriteLine(read[0]);}', '42', None),
    ('private-volatile-native-address', private_counter.replace('private decl', 'private volatile decl') +
     'decl box[Owner]:PrivateCounter=PrivateCounter();'
     '{decl view[Writer]:int=PrivateCounter.Borrow(box);_=System.Threading.Interlocked.Increment(ref view);}'
     '{decl read[Reader]:int=PrivateCounter.Read(box);System.Console.WriteLine(read);}', '42', None),
    ('private-generic-exclusive-rebind', private_generic +
     'decl box[Owner]:GenericPrivate[int]=GenericPrivate.[int]();'
     '{decl view[Writer]:array[int]=GenericPrivate.[int].Write(box);view=array[42];}'
     '{decl read[Reader]:array[int]=GenericPrivate.[int].Read(box);System.Console.WriteLine(read[0]);}', '42', None),
    ('indexed-input-struct-receiver',
     'struct Counter {public mutable Calls:int;[Nemerle.Internal.BorrowedResult(0)] '
     'public WriteLeft(decl box[Writer]:Box):array[int] {Calls++;box.Left}}'
     'decl box[Owner]:array[Box]=array[Box()];mutable counter=Counter();'
     '{decl view[Writer]:array[int]=counter.WriteLeft(box[0]);view[0]=42;}'
     'System.Console.WriteLine(box[0].Left[0]);System.Console.WriteLine(counter.Calls);', '42\n1', None),
    ('indexed-input-selected-struct-receiver',
     'struct Counter {public mutable Calls:int;[Nemerle.Internal.BorrowedResult(0)] '
     'public WriteLeft(decl box[Writer]:Box):array[int] {Calls++;box.Left}}'
     'decl box[Owner]:array[Box]=array[Box()];mutable counters=array[Counter()];'
     'mutable selections=0;def Next():int {selections++;0}'
     '{decl view[Writer]:array[int]=counters[Next()].WriteLeft(box[0]);view[0]=42;}'
     'System.Console.WriteLine(counters[0].Calls);System.Console.WriteLine(selections);', '1\n1', None),
    ('indexed-input-ref-argument',
     '[Nemerle.Internal.BorrowedResult(0)] '
     'WriteLeft(decl box[Writer]:Box,n:ref int):array[int] {n++;box.Left}'
     'decl box[Owner]:array[Box]=array[Box()];mutable count=41;'
     '{decl view[Writer]:array[int]=WriteLeft(box[0],ref count);view[0]=count;}'
     'System.Console.WriteLine(box[0].Left[0]);System.Console.WriteLine(count);', '42\n42', None),
    ('indexed-input-out-argument',
     '[Nemerle.Internal.BorrowedResult(0)] '
     'WriteLeft(decl box[Writer]:Box,n:out int):array[int] {n=42;box.Left}'
     'decl box[Owner]:array[Box]=array[Box()];mutable count:int;'
     '{decl view[Writer]:array[int]=WriteLeft(box[0],out count);view[0]=count;}'
     'System.Console.WriteLine(box[0].Left[0]);System.Console.WriteLine(count);', '42\n42', None),
    ('indexed-input-ref-before-argument',
     'mutable calls=0;Amount():int {calls++;1}'
     '[Nemerle.Internal.BorrowedResult(0)] '
     'WriteLeft(decl box[Writer]:Box,n:ref int,amount:int):array[int] {n+=amount;box.Left}'
     'decl box[Owner]:array[Box]=array[Box()];mutable counts=array[41];'
     'try {decl view[Writer]:array[int]=WriteLeft(box[0],ref counts[2],Amount());}'
     'catch {| _ is System.IndexOutOfRangeException => ();}System.Console.WriteLine(calls);', '0', None),
    ('indexed-input-ref-selected-once',
     '[Nemerle.Internal.BorrowedResult(0)] '
     'WriteLeft(decl box[Writer]:Box,n:ref int,amount:int):array[int] {n+=amount;box.Left}'
     'decl box[Owner]:array[Box]=array[Box()];mutable counts=array[41];mutable original=counts;'
     '{decl view[Writer]:array[int]=WriteLeft(box[0],ref counts[0],{counts=array[0];1});}'
     'System.Console.WriteLine(original[0]);System.Console.WriteLine(counts[0]);', '42\n0', None),
    ('indexed-input-consuming-argument',
     'class Resource:System.IDisposable {public static mutable Drops:int=0;'
     'public Dispose():void {Drops++;}}'
     '[Nemerle.Internal.BorrowedResult(0)] '
     'WriteLeft(decl box[Writer]:Box,decl resource[Owner]:Resource):array[int] {box.Left}'
     'decl box[Owner]:array[Box]=array[Box()];decl resource[Owner]:Resource=Resource();'
     'mutable index=0;def Next():int {def saved=index;index++;saved}'
     '{decl view[Writer]:array[int]=WriteLeft(box[Next()],resource);view[0]=42;}'
     'System.Console.WriteLine(box[0].Left[0]);System.Console.WriteLine(index);'
     'System.Console.WriteLine(Resource.Drops);', '42\n1\n1', None),
    ('indexed-input-argument-unwind',
     'class Resource:System.IDisposable {public static mutable Drops:int=0;'
     'public Dispose():void {Drops++;}}'
     'Fail():int {throw System.Exception("argument");0}'
     '[Nemerle.Internal.BorrowedResult(0)] '
     'WriteLeft(decl box[Writer]:Box,decl resource[Owner]:Resource,n:int):array[int] {box.Left}'
     'decl box[Owner]:array[Box]=array[Box()];'
     '{decl resource[Owner]:Resource=Resource();try {'
     'decl view[Writer]:array[int]=WriteLeft(box[0],resource,Fail());'
     '} catch {| _ => ();}}System.Console.WriteLine(Resource.Drops);', '1', None),
    ('indexed-input-callee-unwind',
     'class Resource:System.IDisposable {public static mutable Drops:int=0;'
     'public Dispose():void {Drops++;}}mutable fail=true;'
     '[Nemerle.Internal.BorrowedResult(0)] '
     'WriteLeft(decl box[Writer]:Box,decl resource[Owner]:Resource):array[int] {'
     'when(fail) throw System.Exception("callee");box.Left}'
     'decl box[Owner]:array[Box]=array[Box()];'
     '{decl resource[Owner]:Resource=Resource();try {'
     'decl view[Writer]:array[int]=WriteLeft(box[0],resource);'
     '} catch {| _ => ();}}System.Console.WriteLine(Resource.Drops);', '1', None),
    ('indexed-input-call-once',
     'mutable calls=0;[Nemerle.Internal.BorrowedResult(0)] '
     'WriteLeft(decl box[Writer]:Box):array[int] {calls++;box.Left}'
     'decl box[Owner]:array[Box]=array[Box(),Box()];mutable index=0;'
     'def Next():int {def saved=index;index++;saved}'
     '{decl view[Writer]:array[int]=WriteLeft(box[Next()]);view[0]=42;}'
     'System.Console.WriteLine(box[0].Left[0]);System.Console.WriteLine(index);'
     'System.Console.WriteLine(calls);', '42\n1\n1', None),
    ('shared-field-alias-result',
     '[Nemerle.Internal.BorrowedResult(0)] '
     'ReadLeft(decl box[Reader]:Box):array[int] {decl view[Reader]:array[int]=box.Left;view}'
     'decl box[Owner]:Box=Box();{decl view[Reader]:array[int]=ReadLeft(box);'
     'System.Console.WriteLine(view[0]+2);}', '42', None),
    ('exclusive-field-alias-result',
     '[Nemerle.Internal.BorrowedResult(0)] '
     'WriteLeft(decl box[Writer]:Box):array[int] {decl view[Writer]:array[int]=box.Left;view}'
     'decl box[Owner]:Box=Box();{decl view[Writer]:array[int]=WriteLeft(box);view[0]=42;}'
     'System.Console.WriteLine(box.Left[0]);', '42', None),
    ('shared-field-result', shared +
     'decl box[Owner]:Box=Box();{decl view[Reader]:array[int]=ReadLeft(box);'
     'System.Console.WriteLine(view[0]+2);}box.Left[0]=42;', '42', None),
    ('exclusive-field-result', exclusive +
     'decl box[Owner]:Box=Box();{decl view[Writer]:array[int]=WriteLeft(box);view[0]=42;}'
     'System.Console.WriteLine(box.Left[0]);', '42', None),
    ('field-result-sibling-access', exclusive +
     'decl box[Owner]:Box=Box();{decl view[Writer]:array[int]=WriteLeft(box);'
     'System.Console.WriteLine(view[0]+box.Right[0]);}', '42', None),
    ('field-result-owner-overlap', exclusive +
     'decl box[Owner]:Box=Box();decl view[Writer]:array[int]=WriteLeft(box);'
     '_=box.Left[0];', None, 'exclusive borrow'),
    ('field-result-readonly', shared +
     'decl box[Owner]:Box=Box();decl view[Reader]:array[int]=ReadLeft(box);view[0]=42;',
     None, 'read-only'),
    ('field-result-finally-replacement',
     '[Nemerle.Internal.BorrowedResult(0)] '
     'ReadLeft(decl box[Writer]:Box):array[int] {try {box.Left} finally {box.Left=array[42];}}',
     None, 'borrow'),
    ('field-result-wrong-source',
     '[Nemerle.Internal.BorrowedResult(0)] '
     'ReadLeft(decl first[Reader]:Box,decl second[Reader]:Box):array[int] {second.Left}',
     None, 'declared source parameter'),
]
unknown = set(args.case) - ({row[0] for row in cases} | {'dll-field-result', 'dll-private-shared-field', 'dll-private-exclusive-field'})
if unknown:
    parser.error('unknown cases: ' + ', '.join(sorted(unknown)))
for name, text, expected, error in cases:
    if args.case and name not in args.case:
        continue
    source = work / 'main.n'
    declarations, marker, action = text.partition('decl box[Owner]')
    program = (declarations + 'Run():void {' + marker + action + '}Run();') if marker else text
    source.write_text(prefix + program + '\n')
    built = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(source), '-launcher-',
                            '-out:' + str(work / 'program.dll'),
                            '-target-references:' + str(tc / 'references'), '-no-color'],
                           capture_output=True, text=True, timeout=180)
    diagnostic = built.stdout + built.stderr
    assert 'internal compiler error' not in diagnostic.lower(), diagnostic
    if error:
        assert built.returncode != 0 and error in diagnostic, (name, diagnostic)
    else:
        assert built.returncode == 0, (name, diagnostic)
        ran = subprocess.run(['dotnet', str(work / 'program.dll')],
                             capture_output=True, text=True, timeout=30)
        assert ran.returncode == 0 and ran.stdout.strip() == expected, (name, ran.stdout, ran.stderr)
    print('PASS:', name, 'as source', flush=True)
    script = work / 'main.ns'
    script.write_text(source.read_text())
    ran = subprocess.run(['dotnet', str(tc / 'nscript.exe'), 'run', str(script), '--no-cache'],
                         capture_output=True, text=True, timeout=180)
    diagnostic = ran.stdout + ran.stderr
    assert 'internal compiler error' not in diagnostic.lower(), diagnostic
    if error:
        assert ran.returncode != 0 and error in diagnostic, (name, diagnostic)
    else:
        assert ran.returncode == 0 and ran.stdout.strip() == expected, (name, diagnostic)
    print('PASS:', name, 'as script', flush=True)

if not args.case or 'dll-field-result' in args.case:
    library_source = work / 'viewlib.n'
    library_source.write_text(prefix.replace('sealed class Box', 'public sealed class Box')
                              + shared.replace('ReadLeft(', 'public ReadLeft(', 1)
                              + exclusive.replace('WriteLeft(', 'public WriteLeft(', 1) + '\n')
    library = work / 'viewlib.dll'
    common = ['-launcher-', '-target-references:' + str(tc / 'references'), '-no-color']
    built = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(library_source),
                            '-target:library', '-out:' + str(library), *common],
                           capture_output=True, text=True, timeout=180)
    assert built.returncode == 0, built.stdout + built.stderr
    library_source.rename(work / 'viewlib.source')
    consumer = work / 'consumer.n'
    rules = prefix.partition('sealed class Box')[0]
    consumer.write_text('using viewlib;' + rules +
                        'Run():void {decl box[Owner]:Box=Box();'
                        '{decl view[Reader]:array[int]=ReadLeft(box);'
                        'unless(view[0]==40) throw System.Exception("shared field origin");}'
                        '{decl view[Writer]:array[int]=WriteLeft(box);view[0]=42;}'
                        'System.Console.WriteLine(box.Left[0]);}Run();\n')
    built = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(consumer),
                            '-r:' + str(library), '-out:' + str(work / 'program.dll'), *common],
                           capture_output=True, text=True, timeout=180)
    assert built.returncode == 0, built.stdout + built.stderr
    ran = subprocess.run(['dotnet', str(work / 'program.dll')],
                         capture_output=True, text=True, timeout=30)
    assert ran.returncode == 0 and ran.stdout.strip() == '42', ran.stdout + ran.stderr
    print('PASS: projected shared/exclusive origins through DLL metadata with producer source removed', flush=True)

if not args.case or 'dll-private-shared-field' in args.case:
    rules = prefix.partition('sealed class Box')[0]
    producer = work / 'privateview.n'
    producer.write_text(rules + private_shared.replace('sealed class PrivateBox', 'public sealed class PrivateBox'))
    library = work / 'privateview.dll'
    common = ['-launcher-', '-target-references:' + str(tc / 'references'), '-no-color']
    built = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(producer), '-target:library',
                            '-out:' + str(library), *common], capture_output=True, text=True, timeout=180)
    assert built.returncode == 0, built.stdout + built.stderr
    producer.rename(work / 'privateview.source')
    consumer = work / 'consumer.n'
    for action, expected, error in [
        ('System.Console.WriteLine(view[0]+2);', '42', None),
        ('view[0]=42;', None, 'read-only'),
        ('decl writer[Writer]:PrivateBox=box;', None, 'borrow'),
        ('_=box.Data;', None, "no member named `Data'"),
    ]:
        consumer.write_text('using privateview;' + rules +
                            'Run():void {decl box[Owner]:PrivateBox=PrivateBox();'
                            'decl view[Reader]:array[int]=PrivateBox.Read(box);' + action + '}Run();')
        built = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(consumer), '-r:' + str(library),
                                '-out:' + str(work / 'program.dll'), *common],
                               capture_output=True, text=True, timeout=180)
        diagnostic = built.stdout + built.stderr
        assert 'internal compiler error' not in diagnostic.lower(), diagnostic
        if error:
            assert built.returncode != 0 and error in diagnostic, diagnostic
        else:
            assert built.returncode == 0, diagnostic
            ran = subprocess.run(['dotnet', str(work / 'program.dll')], capture_output=True, text=True, timeout=30)
            assert ran.returncode == 0 and ran.stdout.strip() == expected, ran.stdout + ran.stderr
    print('PASS: private shared origins survive DLL metadata without exposing field access or mutation', flush=True)

if not args.case or 'dll-private-exclusive-field' in args.case:
    rules = prefix.partition('sealed class Box')[0]
    producer = work / 'privatewrite.n'
    producer.write_text(rules + private_exclusive.replace('sealed class PrivateBox', 'public sealed class PrivateBox')
                        + private_counter.replace('sealed class PrivateCounter', 'public sealed class PrivateCounter')
                        + private_generic.replace('sealed class GenericPrivate', 'public sealed class GenericPrivate')
                        + private_volatile_box.replace('sealed class VolatilePrivateBox', 'public sealed class VolatilePrivateBox')
                        + private_volatile_counter.replace('sealed class VolatilePrivateCounter', 'public sealed class VolatilePrivateCounter'))
    library = work / 'privatewrite.dll'
    common = ['-launcher-', '-target-references:' + str(tc / 'references'), '-no-color']
    built = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(producer), '-target:library',
                            '-out:' + str(library), *common], capture_output=True, text=True, timeout=180)
    assert built.returncode == 0, built.stdout + built.stderr
    producer.rename(work / 'privatewrite.source')
    consumer = work / 'consumer.n'
    for action, expected, error in [
        ('{decl view[Writer]:array[int]=PrivateBox.Write(box);view=array[42];}'
         '{decl read[Reader]:array[int]=PrivateBox.Read(box);System.Console.WriteLine(read[0]);}', '42', None),
        ('decl counter[Owner]:PrivateCounter=PrivateCounter();'
         '{decl value[Writer]:int=PrivateCounter.Borrow(counter);_=System.Threading.Interlocked.Increment(ref value);}'
         '{decl read[Reader]:int=PrivateCounter.Read(counter);System.Console.WriteLine(read);}', '42', None),
        ('decl generic[Owner]:GenericPrivate[int]=GenericPrivate.[int]();'
         '{decl view[Writer]:array[int]=GenericPrivate.[int].Write(generic);view=array[42];}'
         '{decl read[Reader]:array[int]=GenericPrivate.[int].Read(generic);System.Console.WriteLine(read[0]);}', '42', None),
        ('decl volatileBox[Owner]:VolatilePrivateBox=VolatilePrivateBox();'
         '{decl view[Writer]:array[int]=VolatilePrivateBox.Write(volatileBox);view=array[42];}'
         '{decl read[Reader]:array[int]=VolatilePrivateBox.Read(volatileBox);System.Console.WriteLine(read[0]);}', '42', None),
        ('decl counter[Owner]:VolatilePrivateCounter=VolatilePrivateCounter();'
         '{decl value[Writer]:int=VolatilePrivateCounter.Borrow(counter);_=System.Threading.Interlocked.Increment(ref value);}'
         '{decl read[Reader]:int=VolatilePrivateCounter.Read(counter);System.Console.WriteLine(read);}', '42', None),
        ('{decl view[Writer]:array[int]=PrivateBox.Write(box);_=PrivateBox.Read(box);}', None, 'borrow'),
        ('_=PrivateBox._N_ownership_storage_get_Data(box);', None, 'unbound'),
    ]:
        consumer.write_text('using privatewrite;' + rules +
                            'Run():void {decl box[Owner]:PrivateBox=PrivateBox();' + action + '}Run();')
        built = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(consumer), '-r:' + str(library),
                                '-out:' + str(work / 'program.dll'), *common],
                               capture_output=True, text=True, timeout=180)
        diagnostic = built.stdout + built.stderr
        assert 'internal compiler error' not in diagnostic.lower(), diagnostic
        if error:
            assert built.returncode != 0 and error in diagnostic, diagnostic
        else:
            assert built.returncode == 0, diagnostic
            ran = subprocess.run(['dotnet', str(work / 'program.dll')], capture_output=True, text=True, timeout=30)
            assert ran.returncode == 0 and ran.stdout.strip() == expected, ran.stdout + ran.stderr
    print('PASS: private exclusive rebinding and managed addresses through source-removed DLLs; storage entries stay hidden', flush=True)
