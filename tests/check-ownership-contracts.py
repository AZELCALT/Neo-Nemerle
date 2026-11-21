#!/usr/bin/env python3
"""Check ownership parameter contracts in source, scripts, and compiled APIs."""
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
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-ownership-contracts-'))
print('Ownership contract artifacts:', work, flush=True)
shutil.copy2(tc / 'Nemerle.dll', work / 'Nemerle.dll')
shutil.copy2(tc / 'ncc.runtimeconfig.json', work / 'program.runtimeconfig.json')
rules = 'using Nemerle.Imperative; rule Owner {owned;} rule Reader {shared;} rule Writer {exclusive;}\n'
read = 'Read(decl xs[Reader]:array[int]):int { xs[0] }\n'
owner = 'decl xs[Owner]:array[int]=array[42]; '
resource = ('class Resource : System.IDisposable { public static mutable Drops:int=0; '
            'public static mutable Fail:bool=false; public Dispose():void { Drops++; '
            'when(Fail) throw System.Exception("dispose"); } } ')
owned_resource = 'decl x[Owner]:Resource=Resource(); '
take_resource = 'static Take(decl value[Owner]:Resource):void {_=value;} '
show_drops = 'System.Console.WriteLine(Resource.Drops);'
cases = [
    ('ordinary-decl-name', 'Read(decl:int):int {decl}', 'System.Console.WriteLine(Read(42));', '42', None),
    ('read', read, owner + 'System.Console.WriteLine(Read(xs));', '42', None),
    ('shared-source', read, owner + 'decl view[Reader]:array[int]=xs; System.Console.WriteLine(Read(view));', '42', None),
    ('exclusive-source', read, owner + '{decl view[Writer]:array[int]=xs; System.Console.WriteLine(Read(view)); view[0]=43;} System.Console.WriteLine(xs[0]);', '42\n43', None),
    ('reborrow', 'Read(decl xs[Reader]:array[int]):int { decl view[Reader]:array[int]=xs; view[0] }', owner + 'System.Console.WriteLine(Read(xs));', '42', None),
    ('fresh-array', read, 'System.Console.WriteLine(Read(array[42]));', '42', None),
    ('shared-aliases', 'Read(decl a[Reader]:array[int],decl b[Reader]:array[int]):int {a[0]+b[0]}', owner + 'System.Console.WriteLine(Read(xs,xs));', '84', None),
    ('argument-mutation', 'Read(decl a[Reader]:array[int],n:int):int {a[0]+n}', owner + '_=Read(xs,{xs[0]=0;1});', None, 'shared borrow'),
    ('argument-exception-release', 'Read(decl a[Reader]:array[int],n:int):int {a[0]+n} Fail():int {throw System.Exception();0}', owner + 'try {_=Read(xs,Fail());} catch {| _ => xs[0]=43;} System.Console.WriteLine(xs[0]);', '43', None),
    ('argument-catch-keeps-loan', 'Read(decl a[Reader]:array[int],n:int):int {a[0]+n} Fail():int {throw System.Exception();0}', owner + '_=Read(xs,try {Fail()} catch {| _ => xs[0]=0;1});', None, 'shared borrow'),
    ('unqualified-source', read, 'def xs=array[42]; _=Read(xs);', None, 'requires an ownership-qualified argument'),
    ('callee-write', 'Read(decl xs[Reader]:array[int]):int {xs[0]=1;xs[0]}', '', None, 'read-only'),
    ('callee-return', 'Leak(decl xs[Reader]:array[int]):array[int] {xs}', '', None, 'escape'),
    ('callee-array-return', 'Leak(decl xs[Reader]:array[int]):array[array[int]] {array[xs]}', '', None, 'escape'),
    ('callee-tuple-return', 'Leak(decl xs[Reader]:array[int]):array[int]*int {(xs,1)}', '', None, 'escape'),
    ('callee-store', 'mutable Saved:array[int]; Leak(decl xs[Reader]:array[int]):void {Saved=xs;}', '', None, 'escape'),
    ('callee-unqualified-call', 'Other(xs:array[int]):void {_=xs;} Leak(decl xs[Reader]:array[int]):void {Other(xs);}', '', None, 'escape'),
    ('callee-closure', 'Leak(decl xs[Reader]:array[int]):System.Func[int] {def f():int {xs[0]} f}', '', None, 'borrowed policy binding cannot escape into a closure'),
    ('callee-inline-return', 'Leak(decl xs[Reader]:array[int]):array[int] {def f():array[int] {xs} f()}', '', None, 'escape'),
    ('callee-method-capture', 'Leak(decl xs[Reader]:array[int]):System.Func[int,int] {xs.GetLength}', '', None, 'ownership'),
    ('async-capture', 'async Leak(decl xs[Reader]:array[int]):System.Threading.Tasks.Task[int] {await System.Threading.Tasks.Task.Yield(); xs[0]}', '', None, 'ownership'),
    ('iterator-capture', 'Leak(decl xs[Reader]:array[int]):System.Collections.Generic.IEnumerable[int] {yield xs[0];}', '', None, 'ownership'),
    ('completed-task', 'Read(decl xs[Reader]:array[int]):System.Threading.Tasks.Task[int] {System.Threading.Tasks.Task.FromResult(xs[0])}', owner + 'System.Console.WriteLine(Read(xs).Result);', '42', None),
    ('callee-throw', 'Leak(decl xs[Reader]:array[System.Exception]):void {throw xs[0];}', '', None, 'escape'),
    ('bad-rule', 'Read(decl xs[int]:array[int]):int {xs[0]}', '', None, 'standalone ownership rule'),
    ('borrowed-result-read', '[Nemerle.Internal.BorrowedResult(0)] static Borrow(decl xs[Reader]:array[int]):array[int] {xs}',
     owner + '{decl view[Reader]:array[int]=Borrow(xs); System.Console.WriteLine(view[0]);} xs[0]=43; System.Console.WriteLine(xs[0]);', '42\n43', None),
    ('borrowed-result-exclusive', '[Nemerle.Internal.BorrowedResult(0)] static Borrow(decl xs[Writer]:array[int]):array[int] {xs}',
     owner + '{decl view[Writer]:array[int]=Borrow(xs); view[0]=43;} System.Console.WriteLine(xs[0]);', '43', None),
    ('borrowed-result-blocks-owner', '[Nemerle.Internal.BorrowedResult(0)] static Borrow(decl xs[Writer]:array[int]):array[int] {xs}',
     owner + 'decl view[Writer]:array[int]=Borrow(xs); _=xs[0];', None, 'exclusive borrow is still active'),
    ('borrowed-result-readonly', '[Nemerle.Internal.BorrowedResult(0)] static Borrow(decl xs[Reader]:array[int]):array[int] {xs}',
     owner + 'decl view[Reader]:array[int]=Borrow(xs); view[0]=43;', None, 'read-only'),
    ('borrowed-result-replace-fresh', '[Nemerle.Internal.BorrowedResult(0)] static Borrow(decl xs[Writer]:array[int]):array[int] {xs}',
     owner + '{decl view[Writer]:array[int]=Borrow(xs); view=array[43];} System.Console.WriteLine(xs[0]);', '43', None),
    ('borrowed-result-replace-owner', '[Nemerle.Internal.BorrowedResult(0)] static Borrow(decl xs[Writer]:array[int]):array[int] {xs}',
     owner + 'decl other[Owner]:array[int]=array[43]; {decl view[Writer]:array[int]=Borrow(xs); view=other;} System.Console.WriteLine(xs[0]);', '43', None),
    ('borrowed-result-replace-aliased', '[Nemerle.Internal.BorrowedResult(0)] static Borrow(decl xs[Writer]:array[int]):array[int] {xs}',
     owner + 'def other=array[43]; decl view[Writer]:array[int]=Borrow(xs); view=other;', None, 'exclusive storage has not been established for the replacement'),
    ('borrowed-result-shared-upgrade', '[Nemerle.Internal.BorrowedResult(0)] static Borrow(decl xs[Reader]:array[int]):array[int] {xs}',
     owner + 'decl view[Writer]:array[int]=Borrow(xs);', None, 'a shared result cannot initialize an exclusive borrow'),
    ('borrowed-result-forward-upgrade', '[Nemerle.Internal.BorrowedResult(0)] static Shared(decl xs[Reader]:array[int]):array[int] {xs} [Nemerle.Internal.BorrowedResult(0)] static Borrow(decl xs[Writer]:array[int]):array[int] {Shared(xs)}',
     '', None, 'an exclusive result cannot be returned through a shared borrow'),
    ('borrowed-result-wrong-source', '[Nemerle.Internal.BorrowedResult(0)] static Borrow(decl xs[Reader]:array[int],decl ys[Reader]:array[int]):array[int] {ys}',
     '', None, 'must refer to its declared source parameter'),
    ('borrowed-result-fresh', '[Nemerle.Internal.BorrowedResult(0)] static Borrow(decl xs[Reader]:array[int]):array[int] {array[42]}',
     '', None, 'must refer to its declared source parameter'),
    ('borrowed-result-unqualified', '[Nemerle.Internal.BorrowedResult(0)] static Borrow(decl xs[Reader]:array[int]):array[int] {xs}',
     owner + 'def view=Borrow(xs);', None, 'must go directly into a borrowed binding'),
    ('borrowed-result-bad-index', '[Nemerle.Internal.BorrowedResult(1)] static Borrow(decl xs[Reader]:array[int]):array[int] {xs}',
     '', None, 'valid checked source parameter index'),
    ('borrowed-result-ordinary-parameter', '[Nemerle.Internal.BorrowedResult(0)] static Borrow(xs:array[int]):array[int] {xs}',
     '', None, 'must name a shared or exclusive parameter'),
    ('borrowed-result-type-change', '[Nemerle.Internal.BorrowedResult(0)] static Borrow(decl xs[Reader]:array[int]):object {xs}',
     '', None, 'must preserve its source parameter'),
    ('borrowed-result-owner-parameter', '[Nemerle.Internal.BorrowedResult(0)] static Borrow(decl xs[Owner]:array[int]):array[int] {xs}',
     '', None, 'must name a shared or exclusive parameter'),
    ('borrowed-result-forward', '[Nemerle.Internal.BorrowedResult(0)] static Borrow(decl xs[Reader]:array[int]):array[int] {xs} [Nemerle.Internal.BorrowedResult(0)] static Forward(decl xs[Reader]:array[int]):array[int] {Borrow(xs)}',
     owner + 'decl view[Reader]:array[int]=Forward(xs); System.Console.WriteLine(view[0]);', '42', None),
    ('borrowed-result-alias', '[Nemerle.Internal.BorrowedResult(0)] static Borrow(decl xs[Reader]:array[int]):array[int] {decl view[Reader]:array[int]=xs; view}',
     owner + 'decl view[Reader]:array[int]=Borrow(xs); System.Console.WriteLine(view[0]);', '42', None),
    ('borrowed-result-with-consume', resource + '[Nemerle.Internal.BorrowedResult(0)] static Borrow(decl xs[Reader]:array[int],decl resource[Owner]:Resource):array[int] {xs}',
     owner + owned_resource + '{decl view[Reader]:array[int]=Borrow(xs,x); System.Console.WriteLine(view[0]);} ' + show_drops, '42\n1', None),
    ('borrowed-result-unwind', '[Nemerle.Internal.BorrowedResult(0)] static Borrow(decl xs[Reader]:array[int]):array[int] {try {xs} finally {throw System.Exception();}}',
     owner + 'try {decl view[Reader]:array[int]=Borrow(xs);} catch {| _ => xs[0]=43;} System.Console.WriteLine(xs[0]);', '43', None),
    ('borrowed-result-consume-unwind', resource + '[Nemerle.Internal.BorrowedResult(0)] static Borrow(decl xs[Reader]:array[int],decl resource[Owner]:Resource):array[int] {Resource.Fail=true; xs}',
     owner + owned_resource + 'try {decl view[Reader]:array[int]=Borrow(xs,x);} catch {| _ => xs[0]=43;} System.Console.WriteLine(xs[0]); ' + show_drops, '43\n1', None),
    ('borrowed-result-explicit', '[Nemerle.Internal.BorrowedResult(0)] static Borrow(decl xs[Reader]:array[int]):array[int] {return xs; xs}',
     owner + 'decl view[Reader]:array[int]=Borrow(xs); System.Console.WriteLine(view[0]);', '42', None),
    ('clr-mask-read', read.replace('Read(', 'static Read(', 1) + '[Nemerle.Internal.OwnershipMask] static ReadClr(decl xs[Reader]:array[int]):int {Read(xs)}',
     'def xs=array[42]; System.Console.WriteLine(ReadClr(xs));', '42', None),
    ('clr-mask-consume', resource + take_resource + '[Nemerle.Internal.OwnershipMask] static TakeClr(decl value[Owner]:Resource):void {Take(value);}',
     'def value=Resource(); TakeClr(value); ' + show_drops, '1', None),
    ('clr-mask-borrowed-result', '[Nemerle.Internal.BorrowedResult(0)] static Borrow(decl xs[Reader]:array[int]):array[int] {xs} [Nemerle.Internal.OwnershipMask,Nemerle.Internal.BorrowedResult(0)] static ViewClr(decl xs[Reader]:array[int]):array[int] {Borrow(xs)}',
     'def xs=array[42]; def view=ViewClr(xs); view[0]=43; System.Console.WriteLine(xs[0]);', '43', None),
    ('clr-mask-recursive-cleanup', resource + '[Nemerle.Internal.OwnershipMask] static Loop(decl value[Owner]:Resource,n:int):void {when(n>0) Loop(Resource(),n-1);}',
     'Loop(Resource(),2); ' + show_drops, '3', None),
    ('clr-mask-async', '[Nemerle.Internal.OwnershipMask] static async TakeClr(decl value[Owner]:array[int]):System.Threading.Tasks.Task {await System.Threading.Tasks.Task.Yield();}',
     '', None, 'a CLR ownership mask needs a synchronous checked method'),
    ('owned-result-mask', resource + '[Nemerle.Internal.OwnedResult] static Make():Resource {Resource()} [Nemerle.Internal.OwnershipMask, Nemerle.Internal.OwnedResult] static OpenClr():Resource {Make()}',
     'def value=OpenClr(); ' + show_drops + 'value.Dispose(); ' + show_drops, '0\n1', None),
    ('owned-result-mask-local', resource + '[Nemerle.Internal.OwnershipMask, Nemerle.Internal.OwnedResult] static OpenClr():Resource {decl value[Owner]:Resource=Resource(); value}',
     'def value=OpenClr(); value.Dispose(); ' + show_drops, '1', None),
    ('owned-result-mask-finally-throws', resource + '[Nemerle.Internal.OwnershipMask, Nemerle.Internal.OwnedResult] static OpenClr():Resource {try {Resource()} finally {throw System.Exception();}}',
     'try {_=OpenClr();} catch {| _ => ();} ' + show_drops, '1', None),
    ('owned-result-mask-explicit', resource + '[Nemerle.Internal.OwnershipMask, Nemerle.Internal.OwnedResult] static OpenClr():Resource {return Resource(); Resource()}',
     'def value=OpenClr(); value.Dispose(); ' + show_drops, '1', None),
    ('owned-result-mask-qualified-parameter', resource + '[Nemerle.Internal.OwnershipMask, Nemerle.Internal.OwnedResult] static OpenClr(decl value[Owner]:Resource):Resource {value}',
     'def value=Resource(); def result=OpenClr(value); ' + show_drops + 'result.Dispose(); ' + show_drops, '0\n1', None),
    ('owned-result-resource', resource + '[Nemerle.Internal.OwnedResult] static Make():Resource {Resource()}',
     '{decl x[Owner]:Resource=Make();} ' + show_drops, '1', None),
    ('owned-result-replace', resource + '[Nemerle.Internal.OwnedResult] static Make():Resource {Resource()}',
     '{' + owned_resource + 'x=Make(); ' + show_drops + '} ' + show_drops, '1\n2', None),
    ('owned-result-ignored', resource + '[Nemerle.Internal.OwnedResult] static Make():Resource {Resource()}',
     '_=Make();', None, 'must go directly into an owned binding'),
    ('owned-result-unqualified', resource + '[Nemerle.Internal.OwnedResult] static Make():Resource {Resource()}',
     'def x=Make();', None, 'must go directly into an owned binding'),
    ('owned-result-cached', resource + 'static Saved:Resource=Resource(); [Nemerle.Internal.OwnedResult] static Make():Resource {Saved}',
     '', None, 'fresh allocation or an owned binding'),
    ('owned-result-cleanup', resource + '[Nemerle.Internal.OwnedResult] static Make():Resource {decl x[Owner]:Resource=Resource(); Resource()}',
     '{decl x[Owner]:Resource=Make(); ' + show_drops + '} ' + show_drops, '1\n2', None),
    ('owned-result-move', resource + '[Nemerle.Internal.OwnedResult] static Make():Resource {decl x[Owner]:Resource=Resource(); x}',
     '{decl x[Owner]:Resource=Make(); ' + show_drops + '} ' + show_drops, '0\n1', None),
    ('owned-result-consume', resource + '[Nemerle.Internal.OwnedResult] static Forward(decl x[Owner]:Resource):Resource {x}',
     '{' + owned_resource + 'decl y[Owner]:Resource=Forward(x); ' + show_drops + '} ' + show_drops, '0\n1', None),
    ('owned-result-cleanup-throws', resource + '[Nemerle.Internal.OwnedResult] static Make():Resource {decl x[Owner]:Resource=Resource(); Resource.Fail=true; Resource()}',
     'try {decl x[Owner]:Resource=Make();} catch {| _ => ();} ' + show_drops, '2', None),
    ('owned-result-branches', resource + '[Nemerle.Internal.OwnedResult] static Make(flag:bool):Resource {if(flag) Resource() else Resource()}',
     '{decl x[Owner]:Resource=Make(true); decl y[Owner]:Resource=Make(false);} ' + show_drops, '2', None),
    ('owned-result-forward', resource + '[Nemerle.Internal.OwnedResult] static Make():Resource {Resource()} [Nemerle.Internal.OwnedResult] static Forward():Resource {Make()}',
     '{decl x[Owner]:Resource=Forward();} ' + show_drops, '1', None),
    ('owned-result-finally', resource + '[Nemerle.Internal.OwnedResult] static Make():Resource {try {Resource()} finally {System.Console.WriteLine(0);}}',
     '{decl x[Owner]:Resource=Make();} ' + show_drops, '0\n1', None),
    ('owned-result-finally-throws', resource + '[Nemerle.Internal.OwnedResult] static Make():Resource {try {Resource()} finally {throw System.Exception();}}',
     'try {decl x[Owner]:Resource=Make();} catch {| _ => ();} ' + show_drops, '1', None),
    ('owned-result-explicit-return', resource + '[Nemerle.Internal.OwnedResult] static Make(flag:bool):Resource {when(flag) return Resource(); Resource()}',
     '{decl x[Owner]:Resource=Make(true); decl y[Owner]:Resource=Make(false);} ' + show_drops, '2', None),
    ('owned-result-explicit-move', resource + '[Nemerle.Internal.OwnedResult] static Make():Resource {decl x[Owner]:Resource=Resource(); return x; Resource()}',
     '{decl x[Owner]:Resource=Make(); ' + show_drops + '} ' + show_drops, '0\n1', None),
    ('owned-result-unqualified-source', resource + '[Nemerle.Internal.OwnedResult] static Make():Resource {def x=Resource(); x}',
     '', None, 'fresh allocation or an owned binding'),
    ('owned-result-borrowed-source', '[Nemerle.Internal.OwnedResult] static Make(decl xs[Reader]:array[int]):array[int] {xs}',
     '', None, 'a borrow cannot transfer ownership'),
    ('owned-result-async', '[Nemerle.Internal.OwnedResult] static async Make():System.Threading.Tasks.Task[int] {await System.Threading.Tasks.Task.Yield(); 42}',
     '', None, 'an owned result needs a synchronous checked method'),
    ('owned-result-pure-array', r'[Nemerle.Internal.OwnedResult] static Make():array[int] \ effect{} {array[42]}',
     'decl xs[Owner]:array[int]=Make(); System.Console.WriteLine(xs[0]);', '42', None),
    ('owned-result-failure-keeps-owner', resource + '[Nemerle.Internal.OwnedResult] static Make():Resource {throw System.Exception(); Resource()}',
     '{' + owned_resource + 'try {x=Make();} catch {| _ => ' + show_drops + '}} ' + show_drops, '0\n1', None),
    ('owned-result-explicit-finally', resource + '[Nemerle.Internal.OwnedResult] static Make():Resource {try {return Resource(); Resource()} finally {System.Console.WriteLine(0);}}',
     '{decl x[Owner]:Resource=Make();} ' + show_drops, '0\n1', None),
    ('owned-result-property', resource + 'class Factory {public static Value:Resource {[Nemerle.Internal.OwnedResult] get {Resource()}}}',
     '{decl x[Owner]:Resource=Factory.Value;} ' + show_drops, '1', None),
    ('owned-result-property-ignored', resource + 'class Factory {public static Value:Resource {[Nemerle.Internal.OwnedResult] get {Resource()}}}',
     '_=Factory.Value;', None, 'must go directly into an owned binding'),
    ('owned-result-erased', resource + '[Nemerle.Internal.OwnedResult] static Make():Resource {Resource()}',
     'def factory:System.Func[Resource]=Make;', None, 'requires a direct checked call'),
    ('owned-result-array', '[Nemerle.Internal.OwnedResult] static Make():array[int] {array[42]} Write(decl xs[Writer]:array[int]):void {xs[0]=43;}',
     'decl xs[Owner]:array[int]=Make(); Write(xs); System.Console.WriteLine(xs[0]);', '43', None),
    ('consume-resource', resource + take_resource, owned_resource + 'Take(x); ' + show_drops, '1', None),
    ('consume-use-after-move', resource + take_resource, owned_resource + 'Take(x); _=x.ToString();', None, 'moved'),
    ('consume-instance', resource + 'class Sink { public Take(decl value[Owner]:Resource):void {()} }',
     owned_resource + 'Sink().Take(x); ' + show_drops, '1', None),
    ('consume-null-receiver', resource + 'class Sink { public Take(decl value[Owner]:Resource,n:int):void {()} }',
     '{' + owned_resource + 'def target:Sink=null; try {target.Take(x,{System.Console.WriteLine(42);0});} catch {| _ => '
     + show_drops + '}} ' + show_drops, '42\n0\n1', None),
    ('consume-virtual', resource + 'class Sink { public virtual Take(decl value[Owner]:Resource):void {()} }',
     owned_resource + 'Sink().Take(x); ' + show_drops, '1', None),
    ('consume-duplicate', resource + 'static Take(decl a[Owner]:Resource,decl b[Owner]:Resource):void {()}',
     owned_resource + 'Take(x,x);', None, 'moved'),
    ('consume-replace-during-arguments', resource + 'static Take(decl value[Owner]:Resource,n:int):void {()}',
     owned_resource + 'Take(x,{x=Resource();0});', None, 'cannot replace an owned cell while it is borrowed'),
    ('consume-replace-after-unwind', resource + 'static Take(decl value[Owner]:Resource,n:int):void {()} Fail():int {throw System.Exception();0}',
     '{' + owned_resource + 'try {Take(x,Fail());} catch {| _ => x=Resource(); ' + show_drops + '}} '
     + show_drops, '1\n2', None),
    ('consume-with-shared-loan', resource + 'static Take(decl a[Reader]:Resource,decl b[Owner]:Resource):void {()}',
     owned_resource + 'Take(x,x);', None, 'shared borrow is still active'),
    ('consume-borrowed-source', resource + take_resource,
     owned_resource + 'decl view[Reader]:Resource=x; Take(view);', None, 'a borrow cannot transfer ownership'),
    ('consume-nested', resource + take_resource + 'static Forward(decl value[Owner]:Resource):void {Take(value);}',
     owned_resource + 'Forward(x); ' + show_drops, '1', None),
    ('consume-move-into-local', resource + 'static Take(decl value[Owner]:Resource):void {decl local[Owner]:Resource=value;}',
     owned_resource + 'Take(x); ' + show_drops, '1', None),
    ('consume-argument-throws', resource + 'static Take(decl value[Owner]:Resource,n:int):void {()} Fail():int {throw System.Exception();0}',
     '{' + owned_resource + 'try {Take(x,Fail());} catch {| _ => ' + show_drops + '}} ' + show_drops, '0\n1', None),
    ('consume-type-initializer-throws', resource + 'class Broken {static this() {throw System.Exception();} public static Take(decl value[Owner]:Resource):void {()}}',
     '{' + owned_resource + 'try {Broken.Take(x);} catch {| _ => ' + show_drops + '}} ' + show_drops, '0\n1', None),
    ('consume-drop-throws', resource + take_resource,
     '{' + owned_resource + 'Resource.Fail=true; try {Take(x);} catch {| _ => ' + show_drops + '}} ' + show_drops, '1\n1', None),
    ('consume-two-drops-throw', resource + 'static Take(decl a[Owner]:Resource,decl b[Owner]:Resource):void {()}',
     '{' + owned_resource + 'decl y[Owner]:Resource=Resource(); Resource.Fail=true; try {Take(x,y);} catch {| _ => ' + show_drops + '}} ' + show_drops, '2\n2', None),
    ('consume-value-in-argument', resource + 'static Take(decl value[Owner]:Resource):int {2} Add(a:int,b:int):int {a+b}',
     owned_resource + 'System.Console.WriteLine(Add(40,Take(x))); ' + show_drops, '42\n1', None),
    ('consume-unused-async', 'static async Take(decl value[Owner]:array[int]):void {await System.Threading.Tasks.Task.Yield();}', '', None, 'consuming parameters cannot be retained'),
    ('consume-unused-iterator', 'static Take(decl value[Owner]:array[int]):System.Collections.Generic.IEnumerable[int] {yield 1;}', '', None, 'consuming parameters cannot be retained'),
    ('consume-pure-scalar', r'static Take(decl value[Owner]:int):int \ effect{} {value} Answer():int \ effect{} {Take(42)}',
     'System.Console.WriteLine(Answer());', '42', None),
    ('exclusive-write', 'Write(decl xs[Writer]:array[int]):void {xs[0]=43;}',
     owner + 'Write(xs); System.Console.WriteLine(xs[0]);', '43', None),
    ('exclusive-reborrow', 'Write(decl xs[Writer]:array[int]):void {xs[0]=43;} Forward(decl xs[Writer]:array[int]):void {Write(xs);}',
     owner + 'Forward(xs); System.Console.WriteLine(xs[0]);', '43', None),
    ('exclusive-shared-conflict', 'Write(decl xs[Writer]:array[int]):void {xs[0]=43;}',
     owner + 'decl view[Reader]:array[int]=xs; Write(view);', None, 'exclusive borrow cannot be made from a shared borrow'),
    ('exclusive-argument-conflict', 'Write(decl xs[Writer]:array[int], n:int):void {xs[0]=n;}',
     owner + 'Write(xs,xs[0]);', None, 'exclusive borrow is still active'),
    ('exclusive-argument-unwinds', 'Write(decl xs[Writer]:array[int], n:int):void {xs[0]=n;} Fail():int {throw System.Exception();0}',
     owner + 'try {Write(xs,Fail());} catch {| _ => xs[0]=43;} System.Console.WriteLine(xs[0]);', '43', None),
    ('exclusive-rebind', 'Write(decl xs[Writer]:array[int]):void {xs=array[43];}', '', None, 'read-only'),
    ('exclusive-escape', 'Leak(decl xs[Writer]:array[int]):array[int] {xs}', '', None, 'escape'),
    ('local-contract-not-yet', '', 'def Read(decl xs[Reader]:array[int]):int {xs[0]} _=Read(array[42]);', None, 'named member function'),
    ('method-contract-erasure', read, 'def f:array[int]->int=Read; _=f(array[42]);', None, 'ownership'),
    ('interface-preserved', 'interface I {Read(decl xs[Reader]:array[int]):int;} class C:I {public Read(decl xs[Reader]:array[int]):int {xs[0]}}', owner + 'def target:I=C(); System.Console.WriteLine(target.Read(xs));', '42', None),
    ('interface-erased', 'interface I {Read(decl xs[Reader]:array[int]):int;} class C:I {public Read(xs:array[int]):int {xs[0]=1;xs[0]}}', '', None, 'preserve the ownership parameter contract'),
]
for name, declarations, body, expected, error in cases:
    if a.case and name not in a.case:
        continue
    source = rules + declarations + '\nRun():void { ' + body + ' }\nRun();\n'
    main = work / 'main.n'
    main.write_text(source)
    result = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(main), '-out:' + str(work / 'program.dll'),
                             '-launcher-', '-target-references:' + str(tc / 'references'), '-no-color'],
                            capture_output=True, text=True, timeout=120)
    diagnostic = result.stdout + result.stderr
    if error:
        assert result.returncode != 0 and error in diagnostic, (name, diagnostic)
    else:
        assert result.returncode == 0, (name, diagnostic)
        run = subprocess.run(['dotnet', str(work / 'program.dll')], capture_output=True, text=True, timeout=30)
        assert run.returncode == 0 and run.stdout.strip() == expected, (name, run.stdout, run.stderr)
    print('PASS:', name, flush=True)
    if (tc / 'nscript.exe').exists():
        script = work / 'check.ns'
        script.write_text(source)
        result = subprocess.run(['dotnet', str(tc / 'nscript.exe'), '--cache-dir', str(work / 'cache'), 'run', str(script)],
                                capture_output=True, text=True, timeout=120)
        diagnostic = result.stdout + result.stderr
        if error:
            assert result.returncode != 0 and error in diagnostic, (name, 'script', diagnostic)
        else:
            assert result.returncode == 0 and result.stdout.strip() == expected, (name, 'script', diagnostic)
        print('PASS:', name, 'as script', flush=True)

library = work / 'borrowed.n'
library.write_text('rule Owner {owned;} public rule Reader {shared;} public rule Writer {exclusive;}\n'
                   'public Read(decl xs[Reader]:array[int]):int {xs[0]}\n'
                   'public Write(decl xs[Writer]:array[int]):void {xs[0]=42;}\n'
                   '[Nemerle.Internal.BorrowedResult(0)] public Borrow(decl xs[Reader]:array[int]):array[int] {xs}\n'
                   '[Nemerle.Internal.BorrowedResult(0)] public BorrowExclusive(decl xs[Writer]:array[int]):array[int] {xs}\n'
                   '[Nemerle.Internal.OwnedResult] public Fresh():array[int] {array[42]}\n'
                   'public class Product:System.IDisposable {public static mutable Drops:int=0; public Dispose():void {Drops++;}}\n'
                   '[Nemerle.Internal.OwnedResult] public FreshProduct():Product {Product()}\n'
                   '[Nemerle.Internal.OwnershipMask, Nemerle.Internal.OwnedResult] public OpenForClr():Product {FreshProduct()}\n'
                   '[Nemerle.Internal.OwnershipMask] public ReadForClr(decl xs[Reader]:array[int]):int {Read(xs)}\n'
                   '[Nemerle.Internal.OwnershipMask] public TakeForClr(decl value[Owner]:Product):void {()}\n'
                   '[Nemerle.Internal.OwnershipMask,Nemerle.Internal.BorrowedResult(0)] public ViewForClr(decl xs[Reader]:array[int]):array[int] {Borrow(xs)}\n'
                   'public Bridge(value:int):int {decl xs[Owner]:array[int]=array[value]; Read(xs)}\n'
                    'public Take[T](decl value[Owner]:T):int {42}\n'
                   'public interface IReader {Read(decl xs[Reader]:array[int]):int;}\n')
result = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(library), '-target:library',
                         '-out:' + str(work / 'borrowed.dll'), '-target-references:' + str(tc / 'references'), '-no-color'],
                        capture_output=True, text=True, timeout=120)
assert result.returncode == 0, result.stdout + result.stderr
library.rename(work / 'borrowed.source')
for name, source, error in [
    ('library-read', rules + 'using borrowed; Run():void {' + owner + 'System.Console.WriteLine(Read(xs));} Run();', None),
    ('library-mask-input', 'using borrowed; System.Console.WriteLine(ReadForClr(array[42]));', None),
    ('library-mask-view', 'using borrowed; def xs=array[0]; def view=ViewForClr(xs); view[0]=42; System.Console.WriteLine(xs[0]);', None),
    ('library-borrowed-result', rules + 'using borrowed; Run():void {' + owner
     + 'decl view[Reader]:array[int]=Borrow(xs); System.Console.WriteLine(view[0]);} Run();', None),
    ('library-borrowed-exclusive', rules + 'using borrowed; Run():void {' + owner
     + '{decl view[Writer]:array[int]=BorrowExclusive(xs); view[0]=42;} System.Console.WriteLine(xs[0]);} Run();', None),
    ('library-borrowed-upgrade', rules + 'using borrowed; Run():void {' + owner
     + 'decl view[Writer]:array[int]=Borrow(xs);} Run();', 'a shared result cannot initialize an exclusive borrow'),
    ('library-borrowed-escape', rules + 'using borrowed; Run():void {' + owner + 'def view=Borrow(xs);} Run();', 'must go directly into a borrowed binding'),
    ('library-owned-result', rules + 'using borrowed; Run():void {decl xs[Owner]:array[int]=Fresh(); '
     + 'Write(xs); System.Console.WriteLine(xs[0]);} Run();', None),
    ('library-owned-resource', rules + 'using borrowed; Run():void {{decl product[Owner]:Product=FreshProduct();} '
     + 'System.Console.WriteLine(Product.Drops+41);} Run();', None),
    ('library-owned-escape', 'using borrowed; _=Fresh();', 'must go directly into an owned binding'),
    ('library-write', rules + 'using borrowed; Run():void {decl xs[Owner]:array[int]=array[0]; '
     + 'Write(xs); System.Console.WriteLine(xs[0]);} Run();', None),
    ('library-consume', rules + resource + 'using borrowed; Run():void {' + owned_resource
     + '_=Take(x); System.Console.WriteLine(Resource.Drops + 41);} Run();', None),
    ('library-unqualified', 'using borrowed; def xs=array[42]; _=Read(xs);', 'requires an ownership-qualified argument'),
    ('library-interface-erasure', 'using borrowed; class C:IReader {public Read(xs:array[int]):int {xs[0]}}', 'preserve the ownership parameter contract'),
]:
    main = work / 'main.n'
    main.write_text(source + '\n')
    result = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(main), '-r:' + str(work / 'borrowed.dll'),
                             '-out:' + str(work / 'program.dll'), '-launcher-',
                             '-target-references:' + str(tc / 'references'), '-no-color'],
                            capture_output=True, text=True, timeout=120)
    diagnostic = result.stdout + result.stderr
    assert (result.returncode == 0) == (error is None), (name, diagnostic)
    if error:
        assert error in diagnostic, (name, diagnostic)
    else:
        run = subprocess.run(['dotnet', str(work / 'program.dll')], capture_output=True, text=True, timeout=30)
        assert run.returncode == 0 and run.stdout.strip() == '42', run.stdout + run.stderr
    print('PASS:', name, flush=True)

csc = None
for line in subprocess.run(['dotnet', '--list-sdks'], capture_output=True, text=True).stdout.splitlines():
    version, root = line.split(' ', 1)
    candidate = pathlib.Path(root.strip('[]')) / version / 'Roslyn' / 'bincore' / 'csc.dll'
    if candidate.exists():
        csc = candidate
assert csc, 'the C# compiler is required to verify the ownership boundary'
for call, accepted in [('borrowed.Read(new int[] {42})', False), ('borrowed.Take(42)', False), ('borrowed.Write(new int[] {42})', False), ('borrowed.Fresh()', False), ('borrowed.Borrow(new int[] {42})', False), ('borrowed.Bridge(42)', True)]:
    source = work / 'Consumer.cs'
    statement = call if call.startswith('borrowed.Write') else 'System.Console.WriteLine(' + call + ')'
    source.write_text('public static class Consumer { public static void Main() { ' + statement + '; } }\n')
    result = subprocess.run(['dotnet', str(csc), '-nologo', '-target:exe', '-out:' + str(work / 'Consumer.dll'),
                             *['-r:' + str(r) for r in sorted((tc / 'references').glob('*.dll'))],
                             '-r:' + str(tc / 'Nemerle.dll'), '-r:' + str(work / 'borrowed.dll'), str(source)],
                            capture_output=True, text=True, timeout=120)
    diagnostic = result.stdout + result.stderr
    assert (result.returncode == 0) == accepted, (call, diagnostic)
    if accepted:
        shutil.copy2(tc / 'ncc.runtimeconfig.json', work / 'Consumer.runtimeconfig.json')
        run = subprocess.run(['dotnet', str(work / 'Consumer.dll')], capture_output=True, text=True, timeout=30)
        assert run.returncode == 0 and run.stdout.strip() == '42', run.stdout + run.stderr
    else:
        assert 'NemerleOwnership' in diagnostic, diagnostic
print('PASS: C# requires an ordinary library mask for ownership-qualified methods', flush=True)


# The public library mask returns a normal CLR value after its cleanup finishes.
source = work / 'OwnedMaskConsumer.cs'
source.write_text('public static class Consumer { public static void Main() { '
                  'var values = new int[] {42}; System.Console.WriteLine(borrowed.ReadForClr(values)); '
                  'var view = borrowed.ViewForClr(values); view[0] = 43; System.Console.WriteLine(values[0]); '
                  'using (var product = borrowed.OpenForClr()) {} '
                  'borrowed.TakeForClr(new borrowed.Product()); '
                  'System.Console.WriteLine(borrowed.Product.Drops); } }\n')
result = subprocess.run(['dotnet', str(csc), '-nologo', '-target:exe', '-out:' + str(work / 'OwnedMaskConsumer.dll'),
                         *['-r:' + str(r) for r in sorted((tc / 'references').glob('*.dll'))],
                         '-r:' + str(tc / 'Nemerle.dll'), '-r:' + str(work / 'borrowed.dll'), str(source)],
                        capture_output=True, text=True, timeout=120)
assert result.returncode == 0, result.stdout + result.stderr
shutil.copy2(tc / 'ncc.runtimeconfig.json', work / 'OwnedMaskConsumer.runtimeconfig.json')
run = subprocess.run(['dotnet', str(work / 'OwnedMaskConsumer.dll')], capture_output=True, text=True, timeout=30)
assert run.returncode == 0 and run.stdout.strip() == '42\n43\n2', run.stdout + run.stderr
print('PASS: C# receives and disposes an owned result through an ordinary CLR mask', flush=True)
