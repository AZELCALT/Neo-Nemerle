#!/usr/bin/env python3
"""Ownership handoffs follow actual CLR dispatch without duplicating operands."""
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
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-ownership-dispatch-'))
print('Ownership dispatch artifacts:', work, flush=True)
shutil.copy2(tc / 'Nemerle.dll', work / 'Nemerle.dll')
shutil.copy2(tc / 'ncc.runtimeconfig.json', work / 'program.runtimeconfig.json')
rules = 'using Nemerle.Imperative; rule Owner {owned;} rule Reader {shared;}\n'
resource = ('class Resource:System.IDisposable {public static mutable Drops:int=0; '
            'public static mutable Fail:bool=false; public Dispose():void {Drops++; '
            'when(Fail) throw System.Exception("dispose");}}\n')
show = 'System.Console.WriteLine(Resource.Drops);'
cases = [
    ('virtual-consume', resource +
     'class Base {public virtual Take(decl x[Owner]:Resource):void {throw System.Exception("base");}} '
     'class Child:Base {public override Take(decl x[Owner]:Resource):void {System.Console.WriteLine(42);}}',
     'def target:Base=Child(); decl x[Owner]:Resource=Resource(); target.Take(x);' + show, '42\n1', None),
    ('interface-consume', resource +
     'interface I {Take(decl x[Owner]:Resource):void;} '
     'class Child:I {public Take(decl x[Owner]:Resource):void {()}}',
     'def target:I=Child(); decl x[Owner]:Resource=Resource(); target.Take(x);' + show, '1', None),
    ('generic-virtual-consume', resource +
     'class Base {public virtual Take[T](decl x[Owner]:Resource,item:T):void {()}} '
     'class Child:Base {public override Take[T](decl x[Owner]:Resource,item:T):void {System.Console.WriteLine(item);}}',
     'def target:Base=Child(); decl x[Owner]:Resource=Resource(); target.Take(x,42);' + show, '42\n1', None),
    ('generic-interface-consume', resource +
     'interface I {Take[T](decl x[Owner]:Resource,item:T):void;} '
     'class Child:I {public Take[T](decl x[Owner]:Resource,item:T):void {System.Console.WriteLine(item);}}',
     'def target:I=Child(); decl x[Owner]:Resource=Resource(); target.Take(x,42);' + show, '42\n1', None),
    ('base-consume', resource +
     'class Base {public virtual Take(decl x[Owner]:Resource):void {System.Console.WriteLine(42);}} '
     'class Child:Base {public override Take(decl x[Owner]:Resource):void {base.Take(x);}}',
     'decl x[Owner]:Resource=Resource(); Child().Take(x);' + show, '42\n1', None),
    ('null-virtual-keeps-owner', resource +
     'class Base {public virtual Take(decl x[Owner]:Resource,n:int):void {()}}',
     '{def target:Base=null; decl x[Owner]:Resource=Resource(); '
     'try {target.Take(x,{System.Console.WriteLine(42);0});} catch {| _ => ' + show + '}}' + show,
     '42\n0\n1', None),
    ('virtual-operand-order', resource +
     'class Base {public virtual Take(decl x[Owner]:Resource,n:int):void {()}} '
     'class Child:Base {public override Take(decl x[Owner]:Resource,n:int):void {System.Console.WriteLine(n);}} '
     'Receiver():Base {System.Console.WriteLine(1); Child()} '
     'Argument():int {System.Console.WriteLine(2);42}',
     'decl x[Owner]:Resource=Resource(); Receiver().Take(x,Argument());' + show, '1\n2\n42\n1', None),
    ('virtual-consume-throws', resource +
     'class Base {public virtual Take(decl x[Owner]:Resource):void {()}} '
     'class Child:Base {public override Take(decl x[Owner]:Resource):void {throw System.Exception();}}',
     '{def target:Base=Child(); decl x[Owner]:Resource=Resource(); try {target.Take(x);} catch {| _ => ();}}' + show,
     '1', None),
    ('virtual-owned-result', resource +
     'class Base {[Nemerle.Internal.OwnedResult] public virtual Make(n:int):Resource {Resource()}} '
     'class Child:Base {[Nemerle.Internal.OwnedResult] public override Make(n:int):Resource {System.Console.WriteLine(n);Resource()}} '
     'Receiver():Base {System.Console.WriteLine(1);Child()} Argument():int {System.Console.WriteLine(2);42}',
     '{decl x[Owner]:Resource=Receiver().Make(Argument());}' + show, '1\n2\n42\n1', None),
    ('interface-owned-result', resource +
     'interface I {[Nemerle.Internal.OwnedResult] Make():Resource;} '
     'class Child:I {[Nemerle.Internal.OwnedResult] public Make():Resource {Resource()}}',
     'def target:I=Child(); {decl x[Owner]:Resource=target.Make();}' + show, '1', None),
    ('explicit-interface-forward', resource +
     'interface I {[Nemerle.Internal.OwnedResult] Forward(decl x[Owner]:Resource):Resource;} '
     'class Child:I {[Nemerle.Internal.OwnedResult] public Forward(decl x[Owner]:Resource):Resource implements I.Forward {x}}',
     'def target:I=Child(); {decl x[Owner]:Resource=Resource(); decl y[Owner]:Resource=target.Forward(x);}' + show, '1', None),
    ('virtual-owned-forward', resource +
     'class Base {[Nemerle.Internal.OwnedResult] public virtual Forward(decl x[Owner]:Resource):Resource {x}} '
     'class Child:Base {[Nemerle.Internal.OwnedResult] public override Forward(decl x[Owner]:Resource):Resource {x}}',
     'def target:Base=Child(); {decl x[Owner]:Resource=Resource(); decl y[Owner]:Resource=target.Forward(x);' + show + '}' + show,
     '0\n1', None),
    ('generic-virtual-owned-result',
     'class Base {[Nemerle.Internal.OwnedResult] public virtual Make[T](decl item[Owner]:T):array[T] {array[item]}} '
     'class Child:Base {[Nemerle.Internal.OwnedResult] public override Make[T](decl item[Owner]:T):array[T] {array[item]}}',
     'def target:Base=Child(); decl x[Owner]:array[int]=target.Make(42); System.Console.WriteLine(x[0]);', '42', None),
    ('generic-class-owned-result',
     'class Base[T] {[Nemerle.Internal.OwnedResult] public virtual Make(decl item[Owner]:T):array[T] {array[item]}} '
     'class Child[T]:Base[T] {[Nemerle.Internal.OwnedResult] public override Make(decl item[Owner]:T):array[T] {array[item]}}',
     'def target:Base[int]=Child.[int](); decl x[Owner]:array[int]=target.Make(42); System.Console.WriteLine(x[0]);', '42', None),
    ('generic-virtual-owned-resource-result', resource +
     'class Base {[Nemerle.Internal.OwnedResult] public virtual Make[T](decl item[Owner]:T):array[T] {array[item]}} '
     'class Child:Base {[Nemerle.Internal.OwnedResult] public override Make[T](decl item[Owner]:T):array[T] {array[item]}}',
     'def target:Base=Child();{decl item[Owner]:Resource=Resource();'
     'decl result[Owner]:array[Resource]=target.Make(item);System.Console.WriteLine(result.Length);}' + show,
     '1\n1', None),
    ('generic-owned-result-rejects-unqualified-alias',
     'class Base {[Nemerle.Internal.OwnedResult] public virtual Make[T](item:T):array[T] {array[item]}}',
     '', None, 'an owned aggregate element requires'),
    ('base-owned-forward', resource +
     'class Base {[Nemerle.Internal.OwnedResult] public virtual Forward(decl x[Owner]:Resource):Resource {x}} '
     'class Child:Base {[Nemerle.Internal.OwnedResult] public override Forward(decl x[Owner]:Resource):Resource {base.Forward(x)}}',
     '{decl x[Owner]:Resource=Resource(); decl y[Owner]:Resource=Child().Forward(x);}' + show, '1', None),
    ('virtual-result-cleanup-fails', resource +
     'class Base {[Nemerle.Internal.OwnedResult] public virtual Make():Resource {Resource()}} '
     'class Child:Base {[Nemerle.Internal.OwnedResult] public override Make():Resource '
     '{decl local[Owner]:Resource=Resource();Resource.Fail=true;Resource()}}',
     'def target:Base=Child(); try {decl x[Owner]:Resource=target.Make();} catch {| _ => ();}' + show, '2', None),
    ('virtual-borrowed-result',
     'class Base {[Nemerle.Internal.BorrowedResult(0)] public virtual View(decl x[Reader]:array[int]):array[int] {x}} '
     'class Child:Base {[Nemerle.Internal.BorrowedResult(0)] public override View(decl x[Reader]:array[int]):array[int] {x}}',
     'def target:Base=Child(); decl x[Owner]:array[int]=array[42]; decl view[Reader]:array[int]=target.View(x); System.Console.WriteLine(view[0]);',
     '42', None),
    ('pure-virtual-consume',
     r'class Base {public virtual Take(decl x[Owner]:int):int \ effect{} {x}} '
     r'class Child:Base {public override Take(decl x[Owner]:int):int \ effect{} {x}} '
     r'Answer(target:Base):int \ effect{} {target.Take(42)}',
     'System.Console.WriteLine(Answer(Child()));', '42', None),
    ('pure-virtual-owned-result',
     r'class Base {[Nemerle.Internal.OwnedResult] public virtual Make():array[int] \ effect{} {array[42]}} '
     r'class Child:Base {[Nemerle.Internal.OwnedResult] public override Make():array[int] \ effect{} {array[42]}} '
     r'[Nemerle.Internal.OwnedResult] Answer(target:Base):array[int] \ effect{} {target.Make()}',
     'decl x[Owner]:array[int]=Answer(Child()); System.Console.WriteLine(x[0]);', '42', None),
    ('erased-owned-result',
     'class Base {[Nemerle.Internal.OwnedResult] public virtual Make():array[int] {array[42]}} '
     'class Child:Base {public override Make():array[int] {array[42]}}', '', None, 'preserve the owned result contract'),
    ('added-owned-result',
     'class Base {public virtual Make():array[int] {array[42]}} '
     'class Child:Base {[Nemerle.Internal.OwnedResult] public override Make():array[int] {array[42]}}', '', None, 'preserve the owned result contract'),
    ('changed-borrowed-source',
     'interface I {[Nemerle.Internal.BorrowedResult(0)] View(decl x[Reader]:array[int],decl y[Reader]:array[int]):array[int];} '
     'class Child:I {[Nemerle.Internal.BorrowedResult(1)] public View(decl x[Reader]:array[int],decl y[Reader]:array[int]):array[int] {y}}',
     '', None, 'preserve the borrowed result contract'),
    ('erased-consume', resource +
     'interface I {Take(decl x[Owner]:Resource):void;} class Child:I {public Take(x:Resource):void {()}}',
     '', None, 'preserve the ownership parameter contract'),
    ('erased-virtual-consume', resource +
     'class Base {public virtual Take(decl x[Owner]:Resource):void {()}} '
     'class Child:Base {public override Take(x:Resource):void {()}}',
     '', None, 'preserve the ownership parameter contract'),
    ('virtual-effect-contract',
     r'class Base {public virtual Read():int \ effect{} {42}} '
     'class Child:Base {public override Read():int {System.Console.WriteLine(0);42}}',
     '', None, 'implementation adds effects forbidden'),
    ('virtual-owned-ref-parameter',
     'class Base {[Nemerle.Internal.OwnedResult] public virtual Make(x:ref int):array[int] {x++;array[x]}} '
     'class Child:Base {[Nemerle.Internal.OwnedResult] public override Make(x:ref int):array[int] {x++;array[x]}}',
     'def target:Base=Child(); mutable value:int=41; decl xs[Owner]:array[int]=target.Make(ref value); '
     'System.Console.WriteLine(value);System.Console.WriteLine(xs[0]);', '42\n42', None),
    ('virtual-owned-out-parameter',
     'class Base {[Nemerle.Internal.OwnedResult] public virtual Make(x:out int):array[int] {x=42;array[42]}} '
     'class Child:Base {[Nemerle.Internal.OwnedResult] public override Make(x:out int):array[int] {x=42;array[42]}}',
     'def target:Base=Child(); mutable value:int; decl xs[Owner]:array[int]=target.Make(out value); '
     'System.Console.WriteLine(value);System.Console.WriteLine(xs[0]);', '42\n42', None),
    ('virtual-owned-ref-reference-value',
     'class Base {[Nemerle.Internal.OwnedResult] public virtual Make(x:ref string):array[string] {x="after";array[x]}}',
     'def target=Base(); mutable value:string="before"; decl xs[Owner]:array[string]=target.Make(ref value); '
     'System.Console.WriteLine(value);System.Console.WriteLine(xs[0]);', 'after\nafter', None),
    ('virtual-owned-ref-order',
     'class Trace {public static mutable Calls:int=0; public static Index():int {Calls++;System.Console.WriteLine(1);0} '
     'public static Amount():int {Calls++;System.Console.WriteLine(2);1}} '
     'class Base {[Nemerle.Internal.OwnedResult] public virtual Make(x:ref int,n:int):array[int] {x+=n;array[x]}} '
     'class Child:Base {[Nemerle.Internal.OwnedResult] public override Make(x:ref int,n:int):array[int] {x+=n;array[x]}}',
     'def target:Base=Child(); def values=array[41]; decl xs[Owner]:array[int]=target.Make(ref values[Trace.Index()],Trace.Amount()); '
     'System.Console.WriteLine(xs[0]);System.Console.WriteLine(Trace.Calls);', '1\n2\n42\n2', None),
    ('virtual-owned-invalid-ref-before-argument',
     'class Trace {public static mutable Calls:int=0; public static Amount():int {Calls++;1}} '
     'class Base {[Nemerle.Internal.OwnedResult] public virtual Make(x:ref int,n:int):array[int] {array[x+n]}}',
     'def target=Base(); def values=array[41]; try {decl xs[Owner]:array[int]=target.Make(ref values[2],Trace.Amount());} '
     'catch {| _ is System.IndexOutOfRangeException => ();} System.Console.WriteLine(Trace.Calls);', '0', None),
    ('virtual-owned-ref-selected-once',
     'class Base {[Nemerle.Internal.OwnedResult] public virtual Make(x:ref int,n:int):array[int] {x+=n;array[x]}}',
     'def target=Base(); mutable values=array[41]; mutable saved=values; '
     'decl xs[Owner]:array[int]=target.Make(ref values[0],{values=array[0];1}); '
     'System.Console.WriteLine(saved[0]);System.Console.WriteLine(values[0]);', '42\n0', None),
    ('virtual-owned-ref-aliases',
     'class Base {[Nemerle.Internal.OwnedResult] public virtual Make(x:ref int,y:out int):array[int] {y=42;array[x]}}',
     'def target=Base(); mutable value:int=0; decl xs[Owner]:array[int]=target.Make(ref value,out value); '
     'System.Console.WriteLine(value);System.Console.WriteLine(xs[0]);', '42\n42', None),
    ('virtual-owned-ref-roots',
     'class Cell {public mutable Value:int;} '
     'class Base {[Nemerle.Internal.OwnedResult] public virtual Make(x:ref int):array[int] {x=x+1;array[x]}} '
     'class Child:Base {[Nemerle.Internal.OwnedResult] public override Make(x:ref int):array[int] {x=x+1;array[x]}}',
     'def target:Base=Child();def cell=Cell();def Via():void {repeat(1000) {decl xs[Owner]:array[int]=target.Make(ref cell.Value);}} '
     'def Direct():void {repeat(1000) cell.Value=cell.Value+1;} '
     'def workers=array[System.Threading.Thread(Via),System.Threading.Thread(Direct),System.Threading.Thread(Via),System.Threading.Thread(Direct)]; '
     'foreach(worker in workers) worker.Start();foreach(worker in workers) worker.Join();System.Console.WriteLine(cell.Value);', '4000', None),
    ('virtual-owned-forwarded-ref-roots',
     'class Cell {public mutable Value:int;} '
     'class Base {[Nemerle.Internal.OwnedResult] public virtual Make(x:ref int):array[int] {x=x+1;array[x]}} '
     'class Child:Base {[Nemerle.Internal.OwnedResult] public override Make(x:ref int):array[int] {x=x+1;array[x]}} '
     'Forward(target:Base,value:ref int):void {decl xs[Owner]:array[int]=target.Make(ref value);_=xs[0];}',
     'def target:Base=Child();def cell=Cell();def Via():void {repeat(1000) Forward(target,ref cell.Value);} '
     'def Direct():void {repeat(1000) cell.Value=cell.Value+1;} '
     'def workers=array[System.Threading.Thread(Via),System.Threading.Thread(Direct),System.Threading.Thread(Via),System.Threading.Thread(Direct)]; '
     'foreach(worker in workers) worker.Start();foreach(worker in workers) worker.Join();System.Console.WriteLine(cell.Value);', '4000', None),
    ('changed-clr-mask', resource +
     'class Base {[Nemerle.Internal.OwnershipMask] public virtual Take(decl x[Owner]:Resource):void {()}} '
     'class Child:Base {public override Take(decl x[Owner]:Resource):void {()}}',
     '', None, 'preserve the CLR ownership mask'),
    ('virtual-clr-mask', resource +
     'class Base {[Nemerle.Internal.OwnershipMask] public virtual Take(decl x[Owner]:Resource):void {()}} '
     'class Child:Base {[Nemerle.Internal.OwnershipMask] public override Take(decl x[Owner]:Resource):void {()}}',
     'def target:Base=Child(); target.Take(Resource());' + show, '1', None),
]

for name, declarations, body, expected, error in cases:
    if a.case and name not in a.case:
        continue
    source = rules + declarations + '\nRun():void {' + body + '} Run();\n'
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

if not a.case or 'library-dispatch' in a.case:
    library = work / 'dispatch_api.n'
    library.write_text('using Nemerle.Imperative; public rule Owner {owned;} '
                       'public class Ticket:System.IDisposable {public static mutable Drops:int=0; public Dispose():void {Drops++;}} '
                       'public interface I {[Nemerle.Internal.OwnedResult] Make():Ticket; Take(decl ticket[Owner]:Ticket):void;} '
                       'public class Base {[Nemerle.Internal.OwnedResult] public virtual Make():Ticket {Ticket()} '
                       r'public virtual Read():int \ effect{} {42} '
                       'public virtual Take(decl ticket[Owner]:Ticket):void {()}} '
                       'public class Concrete:Base,I {[Nemerle.Internal.OwnedResult] public override Make():Ticket {Ticket()} '
                       'public override Take(decl ticket[Owner]:Ticket):void {()}} '
                       '[Nemerle.Internal.OwnershipMask] public RunForClr(target:I):int '
                       '{decl ticket[Owner]:Ticket=target.Make(); target.Take(ticket);42}\n')
    result = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(library), '-target:library',
                             '-out:' + str(work / 'dispatch_api.dll'), '-target-references:' + str(tc / 'references'), '-no-color'],
                            capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stdout + result.stderr
    library.rename(work / 'dispatch_api.source')
    for name, source, error in [
        ('library-interface', 'using dispatch_api; Run():void {def target:I=Concrete(); '
         'decl ticket[Owner]:Ticket=target.Make(); target.Take(ticket); System.Console.WriteLine(Ticket.Drops+41);} Run();', None),
        ('library-constrained', 'using dispatch_api; Run[T](target:T):void where T:I '
         '{decl ticket[Owner]:Ticket=target.Make(); target.Take(ticket);} Run(Concrete()); System.Console.WriteLine(Ticket.Drops+41);', None),
        ('library-result-erasure', 'using dispatch_api; class Bad:Base {public override Make():Ticket {Ticket()}}',
         'preserve the owned result contract'),
        ('library-effect-erasure', 'using dispatch_api; class Bad:Base {public override Read():int {System.Console.WriteLine(0);42}}',
         'implementation adds effects forbidden'),
    ]:
        path = work / 'main.n'
        path.write_text(source + '\n')
        result = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(path), '-r:' + str(work / 'dispatch_api.dll'),
                                 '-out:' + str(work / 'program.dll'), '-launcher-',
                                 '-target-references:' + str(tc / 'references'), '-no-color'],
                                capture_output=True, text=True, timeout=120)
        diagnostic = result.stdout + result.stderr
        if error:
            assert result.returncode != 0 and error in diagnostic, (name, diagnostic)
        else:
            assert result.returncode == 0, (name, diagnostic)
            result = subprocess.run(['dotnet', str(work / 'program.dll')], capture_output=True, text=True, timeout=30)
            assert result.returncode == 0 and result.stdout.strip() == '42', (name, result.stdout, result.stderr)
        print('PASS:', name, flush=True)
    csc = None
    for line in subprocess.run(['dotnet', '--list-sdks'], capture_output=True, text=True).stdout.splitlines():
        version, root = line.split(' ', 1)
        candidate = pathlib.Path(root.strip('[]')) / version / 'Roslyn' / 'bincore' / 'csc.dll'
        if candidate.exists():
            csc = candidate
    assert csc, 'a C# compiler is required for the ownership boundary checks'
    for name, statement, accepted in [
        ('clr-mask-dispatch', 'Console.WriteLine(dispatch_api.RunForClr(new dispatch_api.Concrete()));', True),
        ('clr-owned-result-rejected', 'var value=((dispatch_api.I)new dispatch_api.Concrete()).Make();', False),
        ('clr-owned-input-rejected', '((dispatch_api.I)new dispatch_api.Concrete()).Take(new dispatch_api.Ticket());', False),
    ]:
        path = work / 'Consumer.cs'
        path.write_text('using System; class Consumer {static void Main(){' + statement + '}}\n')
        result = subprocess.run(['dotnet', str(csc), '-nologo', '-target:exe', '-out:' + str(work / 'Consumer.dll'),
                                 *['-r:' + str(ref) for ref in sorted((tc / 'references').glob('*.dll'))],
                                 '-r:' + str(work / 'Nemerle.dll'), '-r:' + str(work / 'dispatch_api.dll'), str(path)],
                                capture_output=True, text=True, timeout=120)
        diagnostic = result.stdout + result.stderr
        if accepted:
            assert result.returncode == 0, (name, diagnostic)
            shutil.copy2(tc / 'ncc.runtimeconfig.json', work / 'Consumer.runtimeconfig.json')
            result = subprocess.run(['dotnet', str(work / 'Consumer.dll')], capture_output=True, text=True, timeout=30)
            assert result.returncode == 0 and result.stdout.strip() == '42', (name, result.stdout, result.stderr)
        else:
            assert result.returncode != 0 and 'NemerleOwnership' in diagnostic, (name, diagnostic)
        assert not (work / 'Nemerle.Compiler.dll').exists()
        print('PASS:', name, flush=True)
