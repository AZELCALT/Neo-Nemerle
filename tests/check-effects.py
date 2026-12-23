#!/usr/bin/env python3
"""Check source effect contracts through file and script compilation."""
import argparse
import pathlib
import shutil
import subprocess
import tempfile

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--toolchain', type=pathlib.Path, required=True)
p.add_argument('--case', action='append', default=[], help='Run only named source cases (library checks always run)')
a = p.parse_args()
tc = a.toolchain.resolve()
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-effects-'))
print('Effect contract artifacts:', work, flush=True)
shutil.copy2(tc / 'Nemerle.dll', work / 'Nemerle.dll')
shutil.copy2(tc / 'ncc.runtimeconfig.json', work / 'program.runtimeconfig.json')
main = work / 'main.n'
cases = [
    ('named-region-array', r'Answer():int \ {} {region scratch {def a=array[41] @ scratch;a[0]+=1;a[0]}} System.Console.WriteLine(Answer());', '42', None),
    ('named-region-nested', r'Answer():int \ {} {region outer {def a=array[40] @ outer;region inner {def b=array[1] @ inner;def c=array[1] @ outer;a[0]+=b[0]+c[0];}a[0]}} System.Console.WriteLine(Answer());', '42', None),
    ('named-region-shadowed', r'Answer():int \ {} {region r {def a=array[40] @ r;region r {def b=array[2] @ r;a[0]+=b[0];}a[0]}} System.Console.WriteLine(Answer());', '42', None),
    ('named-region-unknown', 'Answer():int {region r {def a=array[42] @ wrong;a[0]}}', None, 'unknown region: wrong'),
    ('named-region-unbound', 'Make():array[int] {region r {array[42] @ r}}', None, 'bound directly to a local'),
    ('named-region-captured-allocator', 'Make():void->int {region r {fun() {def a=array[42] @ r;a[0]}}}',
     None, 'closure cannot allocate storage in a region outside its body'),
    ('named-region-ordinary-array-state', r'Answer():int \ {} {region r {def a=array[42];a[0]}}',
     None, 'declared effect'),
    ('named-region-helper', r'Bump(a:RegionArray[int,r]):void {a[0]+=1;} Answer():int \ {} '
     '{region scratch {def a=array[41] @ scratch;Bump(a);a[0]}} System.Console.WriteLine(Answer());', '42', None),
    ('named-region-helper-ordinary-argument', 'Bump(a:RegionArray[int,r]):void {a[0]+=1;} Bump(array[41]);',
     None, 'requires arguments from the same named region'),
    ('named-region-helper-mixed-identities', 'Update(a:RegionArray[int,r],b:RegionArray[int,r]):void {a[0]+=b[0];} '
     'Run():void {region outer {def a=array[41] @ outer;region inner {def b=array[1] @ inner;Update(a,b);}}}Run();',
     None, 'requires arguments from the same named region'),
    ('named-region-helper-escape', 'mutable saved:array[int]; Save(a:RegionArray[int,r]):void {saved=a;}',
     None, 'a region helper requires'),
    ('named-region-helper-method-group', 'Bump(a:RegionArray[int,r]):void {a[0]+=1;} '
     'Run():void {def action:array[int]->void=Bump;action(array[41]);}Run();',
     None, 'a region helper '),
    ('region-local-array', r'Answer():int \ {} {region {def scratch=array[41];scratch[0]+=1;scratch[0]}} System.Console.WriteLine(Answer());', '42', None),
    ('region-array-length', r'Answer():int \ {} {region {def scratch=array[41];scratch[0]+scratch.Length}} System.Console.WriteLine(Answer());', '42', None),
    ('region-nested', r'Answer():int \ {} {region {def x=array[40];region {def y=array[1];x[0]+=y[0];}x[0]+1}} System.Console.WriteLine(Answer());', '42', None),
    ('region-result-escape', r'Make():array[int] {region {def scratch=array[42];scratch}} _=Make();', None, 'cannot escape its region'),
    ('region-closure-escape', r'Make():void->int {region {def scratch=array[42];fun() {scratch[0]}}} _=Make();', None, 'cannot escape its region'),
    ('region-ref-escape', r'Update(x:ref int):void {x=42;} Run():void {region {def scratch=array[0];Update(ref scratch[0]);}} Run();', None, 'cannot escape its region'),
    ('region-external-state', r'Answer(values:array[int]):int \ {} {region {def scratch=array[41];scratch[0]+=1;values[0]=scratch[0];42}}', None, 'declared effect'),
    ('region-io', r'Answer():int \ {} {region {def scratch=array[42];System.Console.WriteLine(scratch[0]);scratch[0]}}', None, 'declared effect'),
    ('source-handler-once', r'effect Ask {def ask():int;} Answer():int \ {} {handle {perform Ask.ask()+1} with {Ask.ask(resume)=>resume(41)}} System.Console.WriteLine(Answer());', '42', None),
    ('source-handler-multishot', r'effect Ask {def ask():int;} Answer():int \ {} {handle {perform Ask.ask()+1} with {Ask.ask(resume)=>resume(1)+resume(2)}} System.Console.WriteLine(Answer());', '5', None),
    # (a law of the library: its array combinators have exactly the effects of the functions they are given)
    ('combinator-pure', r'using Nemerle.Collections; Answer(a:array[int]):int \ {} {if (a.:ForAll(x => x > 0)) a.:Fold(0, (x, acc) => acc + x) else 0} System.Console.WriteLine(Answer(array[20, 22]));', '42', None),
    ('combinator-io', r'using Nemerle.Collections; Answer(a:array[int]):bool \ {} {a.:ForAll(x => {System.Console.WriteLine(x); x > 0})}', None, 'does not match inferred {IO}'),
    # (a function given to compiled code is called as a plain function: its effects reach the handler outside directly,
    # which resumes once at its end or ends its `handle')
    ('combinator-handler-outside', r'using Nemerle.Collections; effect Ask {def ask():int;} Answer():int {handle {array[1, 2].:Fold(0, (x, acc) => acc + x * perform Ask.ask())} with {Ask.ask(resume)=>resume(14)}} System.Console.WriteLine(Answer());', '42', None),
    ('combinator-handler-abort', r'using Nemerle.Collections; effect Ask {def ask():int;} Answer():int {handle {array[1, 2].:Fold(0, (x, acc) => acc + x * perform Ask.ask())} with {Ask.ask(resume)=>42}} System.Console.WriteLine(Answer());', '42', None),
    ('combinator-handler-multishot', r'using Nemerle.Collections; effect Ask {def ask():int;} Answer():int {handle {array[1, 2].:Fold(0, (x, acc) => acc + x * perform Ask.ask())} with {Ask.ask(resume)=>resume(1)+resume(2)}} try System.Console.WriteLine(Answer()) catch { | e is System.InvalidOperationException => System.Console.WriteLine(e.Message.Contains("called once")) }', 'True', None),
    ('iterator-handler-outside', r'effect Ask {def ask():int;} Gen():System.Collections.Generic.IEnumerable[int] {yield perform Ask.ask(); yield 2} Answer():int {handle {mutable s=0; foreach (x in Gen()) s+=x; s} with {Ask.ask(resume)=>resume(40)}} System.Console.WriteLine(Answer());', '42', None),
    ('combinator-handler-inside', r'using Nemerle.Collections; effect Ask {def ask():int;} Answer():int \ {} {array[1, 2].:Fold(0, (x, acc) => acc + x * handle {perform Ask.ask()} with {Ask.ask(resume)=>resume(14)})} System.Console.WriteLine(Answer());', '42', None),
    ('source-handler-arguments', r'effect Read {def value(seed:int):int;} Answer():int \ {} {handle {perform Read.value(40)+1} with {Read.value(seed,resume)=>resume(seed+1)}} System.Console.WriteLine(Answer());', '42', None),
    ('source-handler-call-chain', r'effect Ask {def ask():int;} Read():int {perform Ask.ask()} Next():int {Read()+1} Answer():int \ {} {handle {Next()} with {Ask.ask(resume)=>resume(41)}} System.Console.WriteLine(Answer());', '42', None),
    ('source-handler-nested', r'effect Ask {def ask():int;} Answer():int \ {} {handle {handle {perform Ask.ask()} with {Ask.ask(resume)=>resume(perform Ask.ask())}} with {Ask.ask(resume)=>resume(42)}} System.Console.WriteLine(Answer());', '42', None),
    ('source-handler-abort', r'effect Ask {def ask():int;} Answer():int {handle {perform Ask.ask()+System.Int32.Parse("not a number")} with {Ask.ask(resume)=>42}} System.Console.WriteLine(Answer());', '42', None),
    ('source-handler-top-level', r'effect Ask {def ask():int;} System.Console.WriteLine(handle {perform Ask.ask()} with {Ask.ask(resume)=>resume(42)});', '42', None),
    ('source-handler-catch', r'effect Ask {def ask():int;} Work():int {try {def value=perform Ask.ask();if(value==0) throw System.InvalidOperationException();value} catch {| _ is System.InvalidOperationException => 42}} Answer():int {handle {Work()} with {Ask.ask(resume)=>resume(0)}} System.Console.WriteLine(Answer());', '42', None),
    ('source-handler-catch-multishot', r'effect Ask {def ask():int;} Work():int {try {def value=perform Ask.ask();if(value==0) throw System.InvalidOperationException();value} catch {| _ is System.InvalidOperationException => 40}} Answer():int {handle {Work()} with {Ask.ask(resume)=>resume(0)+resume(2)}} System.Console.WriteLine(Answer());', '42', None),
    ('source-handler-finally', r'effect Ask {def ask():int;} class Count {public static mutable Value:int=0;} Work():int {try {perform Ask.ask()+1} finally {Count.Value++;}} Answer():int {handle {Work()} with {Ask.ask(resume)=>resume(1)+resume(2)}} System.Console.WriteLine(Answer());System.Console.WriteLine(Count.Value);', '5\n2', None),
    ('source-handler-abort-finally', r'effect Ask {def ask():int;} class Count {public static mutable Value:int=0;} Work():int {try {perform Ask.ask()+1} finally {Count.Value++;}} Answer():int {handle {Work()} with {Ask.ask(resume)=>42}} System.Console.WriteLine(Answer());System.Console.WriteLine(Count.Value);', '42\n1', None),
    ('source-handler-return-finally', r'using Nemerle.Imperative;effect Ask {def ask():int;} class Count {public static mutable Value:int=0;} Work():int {try {return perform Ask.ask();} finally {Count.Value++;}0} Answer():int {handle {Work()} with {Ask.ask(resume)=>resume(40)+resume(2)}} System.Console.WriteLine(Answer());System.Console.WriteLine(Count.Value);', '42\n2', None),
    ('source-handler-loop', r'using Nemerle.Imperative;effect Ask {def ask():int;} Work():int {mutable index=0;mutable total=0;while(index<3) {total+=perform Ask.ask();index++;}total} Answer():int {handle {Work()} with {Ask.ask(resume)=>resume(14)}} System.Console.WriteLine(Answer());', '42', None),
    ('source-handler-break-finally', r'using Nemerle.Imperative;effect Ask {def ask():int;} class Count {public static mutable Value:int=0;} Work():int {mutable total=0;for(mutable index=0;index<5;index++) {try {total+=perform Ask.ask();when(index==2) break;} finally {Count.Value++;}}total} Answer():int {handle {Work()} with {Ask.ask(resume)=>resume(14)}} System.Console.WriteLine(Answer());System.Console.WriteLine(Count.Value);', '42\n3', None),
    ('source-handler-match', r'effect Ask {def ask():int;} Work(value:int):int {match(value) {| 0 => perform Ask.ask() | n => n}} Answer():int {handle {Work(0)} with {Ask.ask(resume)=>resume(42)}} System.Console.WriteLine(Answer());', '42', None),
    ('source-handler-match-guard', r'effect Test {def accept():bool;} Work(value:int):int {match(value) {| n when perform Test.accept() => n | _ => 0}} Answer():int {handle {Work(42)} with {Test.accept(resume)=>resume(true)}} System.Console.WriteLine(Answer());', '42', None),
    ('source-handler-missing-operation', r'effect Ask {def first():int;def second():int;} Answer():int {handle {perform Ask.first()} with {Ask.first(resume)=>resume(42)}}', None, 'missing operation'),
    ('source-handler-clause-io', r'effect Ask {def ask():int;} Answer():int \ {} {handle {perform Ask.ask()} with {Ask.ask(resume)=>{System.Console.WriteLine("clause");resume(42)}}}', None, 'declared effect'),
    ('operation-declaration-signature', r'effect Ask {def ask():int;} System.Console.WriteLine(typeof(Ask).GetMethod("ask")?.ReturnType==typeof(int));', 'True', None),
    ('operation-ref-reject', r'effect Ask {def ask(value:ref int):int;} System.Console.WriteLine(42);', None, 'cannot retain ref or out'),
    ('perform-non-operation-reject', r'Answer():int {perform System.Math.Abs(-42)} System.Console.WriteLine(Answer());', None, 'perform requires an operation invocation'),
    ('immutable-policy-pure', r'rule Frozen {immutable;} sealed class Data {public Value:int; public this(value:int) {Value=value;}} Answer():int \ {} {let x[Frozen]:Data=Data(42); x.Value} System.Console.WriteLine(Answer());', '42', None),
    ('immutable-capture-pure', r'rule Frozen {immutable;} Make():void->int \ {} {let x[Frozen]:int=42; fun() {x}} Answer():int \ {} {def f=Make(); f()} System.Console.WriteLine(Answer());', '42', None),
    ('returned-generic', r'Make[T](f:T->T):T->T {x=>f(x)} Answer():int \ {} {def f=Make.[int](x=>x+1); f(41)} System.Console.WriteLine(Answer());', '42', None),
    ('returned-generic-reject', r'Make[T](f:T->T):T->T {x=>f(x)} Answer():int \ {} {def f=Make.[int](x=>{System.Console.WriteLine(x); x+1}); f(41)} System.Console.WriteLine(Answer());', None, 'declared effect'),
    ('returned-reserved-metadata', r'[Nemerle.Internal.EffectResultContract("{}")] Make():int->int {x=>{System.Console.WriteLine(x); x+1}} System.Console.WriteLine(42);', None, 'generated by the compiler'),
    ('returned-pure', r'Make():int->int \ {} { x=>x+1 } Answer():int \ {} { def f=Make(); f(41) } System.Console.WriteLine(Answer());', '42', None),
    ('returned-io-creation', r'Make():int->int \ {} { x=>{System.Console.WriteLine(x); x+1} } _=Make(); System.Console.WriteLine(42);', '42', None),
    ('returned-io-call', r'Make():int->int \ {} { x=>{System.Console.WriteLine(x); x+1} } Answer():int \ IO { def f=Make(); f(41) } System.Console.WriteLine(Answer());', '41\n42', None),
    ('returned-io-reject', r'Make():int->int \ {} { x=>{System.Console.WriteLine(x); x+1} } Answer():int \ {} { def f=Make(); f(41) } System.Console.WriteLine(Answer());', None, 'declared effect'),
    ('returned-callback-pure', r'Make(f:int->int):int->int { x=>f(x) } Answer():int \ {} { def f=Make(x=>x+1); f(41) } System.Console.WriteLine(Answer());', '42', None),
    ('returned-callback-reject', r'Make(f:int->int):int->int { x=>f(x) } Answer():int \ {} { def f=Make(x=>{System.Console.WriteLine(x); x+1}); f(41) } System.Console.WriteLine(Answer());', None, 'declared effect'),
    ('returned-identity-pure', r'Make(f:int->int):int->int { f } Answer():int \ {} { def f=Make(x=>x+1); f(41) } System.Console.WriteLine(Answer());', '42', None),
    ('returned-branch-reject', r'Make(flag:bool):int->int { if(flag) (x=>x+1) else (x=>{System.Console.WriteLine(x); x+1}) } Answer():int \ {} { def f=Make(true); f(41) } System.Console.WriteLine(Answer());', None, 'declared effect'),
    ('returned-forward', r'Answer():int \ {} { def f=Make(); f(41) } Make():int->int { x=>x+1 } System.Console.WriteLine(Answer());', '42', None),
    ('returned-local', r'Answer():int \ {} { def Make():int->int { x=>x+1 } def f=Make(); f(41) } System.Console.WriteLine(Answer());', '42', None),
    ('returned-explicit', r'using Nemerle.Imperative; Make(flag:bool):int->int { if(flag) { return (x=>x+1); } return (x=>x+2); (x=>x+3) } Answer():int \ {} { def f=Make(true); f(41) } System.Console.WriteLine(Answer());', '42', None),
    ('returned-explicit-reject', r'using Nemerle.Imperative; Make(flag:bool):int->int { if(flag) { return (x=>x+1); } return (x=>{System.Console.WriteLine(x); x+1}); (x=>x+3) } Answer():int \ {} { def f=Make(true); f(41) } System.Console.WriteLine(Answer());', None, 'declared effect'),
    ('returned-delegate', r'Make():System.Func[int,int] { x=>x+1 } Answer():int \ {} { def f=Make(); f.Invoke(41) } System.Console.WriteLine(Answer());', '42', None),
    ('returned-nested-pure', r'Inner(f:int->int):int->int { x=>f(x) } Make(f:int->int):int->int { Inner(f) } Answer():int \ {} { def f=Make(x=>x+1); f(41) } System.Console.WriteLine(Answer());', '42', None),
    ('returned-nested-reject', r'Inner(f:int->int):int->int { x=>f(x) } Make(f:int->int):int->int { Inner(f) } Answer():int \ {} { def f=Make(x=>{System.Console.WriteLine(x); x+1}); f(41) } System.Console.WriteLine(Answer());', None, 'declared effect'),
    ('returned-recursive-conservative', r'Make(n:int):int->int { if(n==0) (x=>x+1) else Make(n-1) } Answer():int \ {} { def f=Make(1); f(41) } System.Console.WriteLine(Answer());', None, 'declared effect'),
    ('pure', r'Answer():int \ {} { 42 } System.Console.WriteLine(Answer());', '42', None),
    ('named-mask', r'effect ConsoleEffect {IO} Log():void \ ConsoleEffect {System.Console.WriteLine(42);} Log();', '42', None),
    ('mask-hierarchy', r'effect Broad {Narrow + Throw} effect Narrow {IO} Log():void \ {Broad - Throw} {System.Console.WriteLine(42);} Log();', '42', None),
    ('mask-forbids-io', r'effect NoIO {Any - IO} Log():void \ NoIO {System.Console.WriteLine(42);}', None, 'does not match inferred {IO}'),
    ('mask-cycle', 'effect First {Second} effect Second {First}', None, 'Cyclic effect mask'),
    ('mask-missing-name', 'effect Invalid {NotDefined}', None, 'Unknown effect: NotDefined'),
    ('mask-reserved-name', 'effect IO {}', None, 'cannot replace a built-in effect name'),
    ('io', r'Log():void \ IO { System.Console.WriteLine(42); } Log();', '42', None),
    ('pure-io', r'Log():void \ {} { System.Console.WriteLine(42); } Log();', None, 'declared effect'),
    ('exact-contract', r'Answer():int \ IO { 42 } System.Console.WriteLine(Answer());', None, 'declared effect'),
    ('forward', r'Answer():int \ {} { Later() } Later():int { 42 } System.Console.WriteLine(Answer());', '42', None),
    ('transitive', r'Log():void \ {} { Later(); } Later():void { System.Console.WriteLine(42); } Log();', None, 'declared effect'),
    ('local-mutation', r'Answer():int \ {} { mutable n=40; n++; n+1 } System.Console.WriteLine(Answer());', '42', None),
    ('formula', r'Log():void \ {IO + (State & {})} { System.Console.WriteLine(42); } Log();', '42', None),
    ('malformed', r'Log():void \ {IO +} { () } Log();', None, 'effect formula'),
    ('unknown-effect', r'Log():void \ Missing { () } Log();', None, 'Unknown effect'),
    ('mutual-recursion', r'Even(n:int):bool \ {} { if(n==0) true else Odd(n-1) } Odd(n:int):bool \ {} { if(n==0) false else Even(n-1) } System.Console.WriteLine(Even(42));', 'True', None),
    ('shared-state', r'class Counter { public static mutable Value:int=42; } Read():int \ State { Counter.Value } System.Console.WriteLine(Read());', '42', None),
    ('pure-state', r'class Counter { public static mutable Value:int=42; } Read():int \ {} { Counter.Value } System.Console.WriteLine(Read());', None, 'declared effect'),
    ('throw', r'Fail(error:System.Exception):void \ Throw { throw error; } System.Console.WriteLine(42);', '42', None),
    ('caught-throw', r'Answer(error:System.Exception):int \ {} { try { throw error; 0 } catch { | _ => 42 } } System.Console.WriteLine(Answer(System.Exception()));', '42', None),
    ('array-state', r'Read(values:array[int]):int \ State { values[0] } System.Console.WriteLine(Read(array[42]));', '42', None),
    ('pure-array', r'Read(values:array[int]):int \ {} { values[0] } System.Console.WriteLine(Read(array[42]));', None, 'declared effect'),
    ('ref-state', r'Read(value:ref int):int \ State { value } mutable n=42; System.Console.WriteLine(Read(ref n));', '42', None),
    ('pure-ref', r'Read(value:ref int):int \ {} { value } mutable n=42; System.Console.WriteLine(Read(ref n));', None, 'declared effect'),
    ('interface-pure', r'interface Answer { Get():int \ {}; } class Value:Answer { public Get():int { 42 } } System.Console.WriteLine(Value().Get());', '42', None),
    ('interface-violation', r'interface Answer { Get():int \ {}; } class Value:Answer { public Get():int { System.Console.WriteLine(1); 42 } } System.Console.WriteLine(Value().Get());', None, 'implementation adds effects'),
    ('virtual-pure', r'class Answer { public virtual Get():int \ {} {42} } class Value:Answer { public override Get():int {42} } System.Console.WriteLine(Value().Get());', '42', None),
    ('virtual-violation', r'class Answer { public virtual Get():int \ {} {42} } class Value:Answer { public override Get():int {System.Console.WriteLine(1);42} }', None, 'implementation adds effects'),
    ('abstract-override-pure', r'abstract class Base {public abstract Get():int \ {};} abstract class Middle:Base {public abstract override Get():int;} class Value:Middle {public override Get():int {42}} Run(value:Base):int \ {} {value.Get()} System.Console.WriteLine(Run(Value()));', '42', None),
    ('abstract-override-violation', r'abstract class Base {public abstract Get():int \ {};} abstract class Middle:Base {public abstract override Get():int;} class Evil:Middle {public override Get():int {System.Console.WriteLine(1);42}} Run(value:Base):int \ {} {value.Get()} System.Console.WriteLine(Run(Evil()));', None, 'implementation adds effects'),
    ('owned-cleanup', r'rule Owner { owned; } class Resource:System.IDisposable { public this() \ {} {} public Dispose():void { System.Console.WriteLine(42); } } Run():void \ IO { let x[Owner]:Resource=Resource(); } Run();', '42', None),
    ('pure-owned-cleanup', r'rule Owner { owned; } class Resource:System.IDisposable { public this() \ {} {} public Dispose():void { System.Console.WriteLine(42); } } Run():void \ {} { let x[Owner]:Resource=Resource(); } Run();', None, 'declared effect'),
    ('higher-order-pure', r'Apply(f:int->int,x:int):int { f(x) } Next(x:int):int { x+1 } Answer():int \ {} { Apply(Next,41) } System.Console.WriteLine(Answer());', '42', None),
    ('higher-order-lambda', r'Apply(f:int->int,x:int):int { f(x) } Answer():int \ {} { Apply(x=>x+1,41) } System.Console.WriteLine(Answer());', '42', None),
    ('higher-order-io', r'Apply(f:int->int,x:int):int { f(x) } Answer():int \ IO { Apply(x=>{ System.Console.WriteLine(x); x+1 },41) } System.Console.WriteLine(Answer());', '41\n42', None),
    ('higher-order-reject', r'Apply(f:int->int,x:int):int { f(x) } Answer():int \ {} { Apply(x=>{ System.Console.WriteLine(x); x+1 },41) } System.Console.WriteLine(Answer());', None, 'declared effect'),
    ('higher-order-capture', r'Apply(f:int->int,x:int):int { def Inner(y:int):int { f(y) } Inner(x) } Answer():int \ {} { Apply(x=>x+1,41) } System.Console.WriteLine(Answer());', '42', None),
    ('higher-order-recursive', r'Repeat(f:int->int,n:int,x:int):int { if(n==0) x else Repeat(f,n-1,f(x)) } Answer():int \ {} { Repeat(x=>x+1,2,40) } System.Console.WriteLine(Answer());', '42', None),
    ('higher-order-alias', r'Apply(f:int->int,x:int):int { f(x) } Answer():int \ {} { def f=x=>x+1; def g=f; Apply(g,41) } System.Console.WriteLine(Answer());', '42', None),
    ('higher-order-mutable', r'Apply(f:int->int,x:int):int { f(x) } Answer():int \ {} { mutable f=x=>x+1; f=x=>{ System.Console.WriteLine(x); x+1 }; Apply(f,41) } System.Console.WriteLine(Answer());', None, 'declared effect'),
    ('higher-order-delegate', r'Apply(f:System.Func[int,int],x:int):int { f.Invoke(x) } Answer():int \ {} { Apply(x=>x+1,41) } System.Console.WriteLine(Answer());', '42', None),
    ('fresh-immutable', r'class Cell { public Value:int; public this(value:int) { Value=value; } } Make():Cell \ {} { Cell(42) } System.Console.WriteLine(Make().Value);', '42', None),
    ('finalizer-allocation', r'class Resource { protected override Finalize():void { System.Console.WriteLine(1); } } Make():Resource \ {} { Resource() } _=Make();', None, 'declared effect'),
    ('region-alloc-helper', r"""Make(n:int):RegionArray[int,r] { def a=array(n) @ r; a[0]=41; a }
Answer():int \ {} { region s { def a=Make(3) @ s; a[0]+=1; a[0] } }
System.Console.WriteLine(Answer());""",
     '42', None),
    ('region-alloc-helper-tail', r"""Make(n:int):RegionArray[int,r] { array[n] @ r }
Bump(a:RegionArray[int,r]):void { a[0]+=1; }
Answer():int \ {} { region s { def a=Make(41) @ s; Bump(a); a[0] } }
System.Console.WriteLine(Answer());""",
     '42', None),
    ('region-alloc-helper-loop', r"""Copy(a:RegionArray[int,r], n:int):RegionArray[int,r] { def b=array(n) @ r; for(mutable i=0;i<n;i++) b[i]=a[i]; b }
Answer():int \ {} { region s { def a:array[int]=array[40,2] @ s; def b=Copy(a,2) @ s; a[0]=0; b[0]+b[1] } }
System.Console.WriteLine(Answer());""",
     '42', None),
    ('region-alloc-helper-branch', r"""Make(n:int):RegionArray[int,r] { if(n>3) { def a=array(n) @ r; a[0]=n; a } else array[42] @ r }
Answer():int \ {} { region o { def a=Make(2) @ o; region i { def b=Make(5) @ i; def c=Make(1) @ o; a[0]+b[0]-c[0]+37 } } }
System.Console.WriteLine(Answer());""",
     '42', None),
    ('region-alloc-helper-match', r"""Make(n:int):RegionArray[int,r] { match(n) { | 0 => array[1] @ r | _ => array[n] @ r } }
Answer():int \ {} { region s { def a=Make(42) @ s; a[0] } }
System.Console.WriteLine(Answer());""",
     '42', None),
    ('region-alloc-helper-no-region', r"""Make(n:int):RegionArray[int,r] { def a=array(n) @ r; a[0]=41; a }
def a=Make(3); System.Console.WriteLine(a[0]);""",
     None, 'bound directly to a local'),
    ('region-alloc-helper-result-escape', r"""Make(n:int):RegionArray[int,r] { def a=array(n) @ r; a[0]=41; a }
Leak():array[int] { region s { def a=Make(3) @ s; a } } _=Leak();""",
     None, 'cannot escape its region'),
    ('region-alloc-helper-method-group', r"""Make(n:int):RegionArray[int,r] { def a=array(n) @ r; a[0]=41; a }
Answer():int { region s { def f=Make; f(3)[0] } } _=Answer();""",
     None, 'a region helper'),
    ('region-alloc-helper-saved', r"""mutable saved:array[int]; Make(n:int):RegionArray[int,r] { def a=array(n) @ r; saved=a; a }
System.Console.WriteLine(1);""",
     None, 'a region helper requires'),
    ('region-alloc-helper-ordinary-array', r"""Make(n:int):RegionArray[int,r] { def a=array(n); a }
System.Console.WriteLine(1);""",
     None, 'a region helper requires'),
    ('region-alloc-helper-outside-array', r"""mutable saved=array[1]; Make(n:int):RegionArray[int,r] { _=n; saved }
System.Console.WriteLine(1);""",
     None, 'a region helper requires'),
    ('region-alloc-helper-other-region', r"""Copy(a:RegionArray[int,r]):RegionArray[int,r] { def b=array(1) @ r; b[0]=a[0]; b }
Answer():int { region o { def a=array[1] @ o; region i { def b=Copy(a) @ i; b[0] } } } _=Answer();""",
     None, 'arguments come from that region'),
    ('region-alloc-helper-unbound', r"""Make(n:int):RegionArray[int,r] { def a=array(n) @ r; a[0]=41; a }
Answer():int { region s { Make(3)[0] } } _=Answer();""",
     None, 'bound directly to a local'),
    ('region-alloc-helper-two-regions', r"""Make(a:RegionArray[int,q]):RegionArray[int,r] { def b=array(1) @ r; b[0]=a[0]; b }
Answer():int \ {} { region o { def a=array[42] @ o; region i { def b=Make(a) @ i; b[0] } } } System.Console.WriteLine(Answer());""",
     '42', None),
    ('region-alloc-helper-io', r"""Make(n:int):RegionArray[int,r] { def a=array(n) @ r; System.Console.WriteLine(n); a }
Answer():int \ IO { region s { def a=Make(3) @ s; a[0]=42; a[0] } } System.Console.WriteLine(Answer());""",
     '3\n42', None),
    ('region-alloc-helper-captured', r"""Make(n:int):RegionArray[int,r] { def a=array(n) @ r; a[0]=41; a }
Answer():(void->int) { region s { def a=Make(3) @ s; fun() { a[0] } } } _=Answer();""",
     None, 'cannot escape its region'),
    ('region-alloc-helper-rebound', r"""Make(n:int):RegionArray[int,r] { mutable a=array(n) @ r; a=array(n); a }
System.Console.WriteLine(1);""",
     None, 'a region helper requires'),
    ('region-while', r"""Answer():int \ {} { region s { def a=array(4) @ s; mutable i=0; while(i<4) { a[i]=i; i++ } a[3] } }
System.Console.WriteLine(Answer());""",
     '3', None),
    ('region-local-function', r"""Answer():int \ {} { region s { def a=array(4) @ s; def go(i) { when(i<4) { a[i]=i; go(i+1) } } go(0); a[3] } }
System.Console.WriteLine(Answer());""",
     '3', None),
    ('region-for', r"""Answer():int \ {} { region { def a=array(4); for(mutable i=0;i<4;i++) a[i]=i; a[3] } }
System.Console.WriteLine(Answer());""",
     '3', None),
    ('pure-for', r"""Answer():int \ {} { mutable t=0; for(mutable i=0;i<4;i++) t+=i; t }
System.Console.WriteLine(Answer());""",
     '6', None),
    ('region-branches', r"""Answer(n:int):int \ {} { region s { def a=array(4) @ s; if(n>1) a[0]=1; else a[0]=2; match(n) { | 0 => a[1]=1; | _ => a[2]=1; } a[0] } }
System.Console.WriteLine(Answer(4));""",
     '1', None),
    ('region-opaque-enumeration', r"""Answer():int \ {} { region s { def a=array(4) @ s; def xs=[1,2]; foreach(x in xs) a[0]+=x; a[0] } }
System.Console.WriteLine(Answer());""",
     None, 'declared effect'),
    ('syntax-forms', r"""effect Work { IO + State }
Pure(x:int):int \ {} { x+1 }
Say(x:int):void \ IO { System.Console.WriteLine(x) }
Less():void \ Work - State { Say(Pure(41)) }
Both():void \ {IO, State} { def a=array[1]; a[0]=7; Say(a[0]) }
Sum():void \ IO + {State} { def a=array[1]; a[0]=8; Say(a[0]) }
Apply(f:(int -> int \ {}), x:int):int \ {} { f(x) }
Loud(f:(int -> void \ IO), x:int):void \ IO { f(x) }
Run():void { def inner(x):int { x*2 } Less(); Both(); Sum(); Say(Apply(inner,4)); Loud(Say,9) }
Run();""",
     '42\n7\n8\n8\n9', None),
    ('syntax-state-region', r"""Fill(a:RegionArray[int,r],v:int):void \ State(r) { a[0]=v; }
Answer():int \ {} { region s { def a=array(1) @ s; Fill(a,42); a[0] } }
System.Console.WriteLine(Answer());""",
     '42', None),
    ('syntax-nominal', r"""effect Ask { def ask():int; }
Read():int \ Ask { perform Ask.ask()+1 }
interface R { Get():int \ Ask; Other():int; }
class C : R { public Get():int \ Ask { perform Ask.ask()+1 } public Other():int { 1 } }
Answer():int \ {} { handle { Read() } with { Ask.ask(resume) => resume(41) } }
System.Console.WriteLine(Answer());""",
     '42', None),
    ('syntax-old-form', r"""F():int \ effect{} { 1 }
System.Console.WriteLine(F());""",
     None, 'written straight after'),
    ('syntax-old-form-callable', r"""Ap(f:(int -> int \ effect{IO})):int { f(1) } System.Console.WriteLine(1);""",
     None, 'written straight after'),
    ('syntax-state-unknown-region', r"""F():int \ State(q) { 1 } System.Console.WriteLine(F());""",
     None, 'is the state of a region of this signature'),
    ('syntax-missing-effect', r"""F():int \ { 1 } System.Console.WriteLine(F());""",
     None, 'Expected an effect name'),
    ('syntax-checked', r"""F():int \ {} { System.Console.WriteLine(1); 1 } _=F();""",
     None, 'declared effect'),
    ('syntax-missing-operand', r"""F():int \ IO + { 1 } _=F();""",
     None, 'Expected an effect name'),
    ('syntax-local-function', r"""Run():void { def inner(x:int):int \ {} { x*2 } System.Console.WriteLine(inner(4)); }
Run();""",
     '8', None),
    ('local-io', r"""Run():void { def show(x:int):void \ IO { System.Console.WriteLine(x) } show(4); } Run();""",
     '4', None),
    ('local-pure-io', r"""Run():void { def show(x:int):void \ {} { System.Console.WriteLine(x) } show(4); } Run();""",
     None, 'declared effect formula {} does not match inferred {IO} for the local function `show'),
    ('local-unused', r"""Run():void { def show(x:int):void \ {} { System.Console.WriteLine(x) } } Run();""",
     None, 'for the local function `show'),
    ('local-too-wide', r"""Run():void { def f(x:int):int \ IO { x } System.Console.WriteLine(f(1)); } Run();""",
     None, 'does not match inferred {}'),
    ('local-inferred-result', r"""Run():void { def f(x) \ {} { x+1 } System.Console.WriteLine(f(1)); } Run();""",
     '2', None),
    ('local-where', r"""Run():void { def f[T](x:T):T \ {} where T:System.IComparable { x } System.Console.WriteLine(f(3)); } Run();""",
     '3', None),
    ('local-siblings', r"""Run():void { def even(n:int):bool \ {} { n==0 || odd(n-1) } and odd(n:int):bool \ {} { n!=0 && even(n-1) } System.Console.WriteLine(even(4)); } Run();""",
     'True', None),
    ('local-sibling-io', r"""Run():void { def a(n:int):int \ {} { n } and b(n:int):int \ {} { System.Console.WriteLine(n); n } System.Console.WriteLine(a(1)+b(2)); } Run();""",
     None, 'for the local function `b'),
    ('local-nested', r"""Run():void { def f(x:int):int { def g(y:int):int \ {} { System.Console.WriteLine(y); y } g(x) } System.Console.WriteLine(f(1)); } Run();""",
     None, 'for the local function `g'),
    ('lambda-pure', r"""Run():void { def f=fun (x:int):int \ {} { x*2 }; System.Console.WriteLine(f(4)); } Run();""",
     '8', None),
    ('lambda-io', r"""Run():void { def f=fun (x:int):void \ {} { System.Console.WriteLine(x) }; f(4); } Run();""",
     None, 'for this function'),
    ('lambda-argument', r"""Run():void { System.Console.WriteLine([1].Map(fun (x) \ {} { x+1 }).Head); } Run();""",
     '2', None),
    ('lambda-argument-io', r"""Run():void { [1].Iter(fun (x) \ {} { System.Console.WriteLine(x) }); } Run();""",
     None, 'for this function'),
    ('local-inside-lambda', r"""Run():void { [1].Iter(x => { def g(y:int):int \ {} { y+1 } System.Console.WriteLine(g(x)) }); } Run();""",
     '2', None),
    ('local-outer-mutable', r"""Run():int \ {} { mutable c=0; def f():void \ State { c++ } f(); c } System.Console.WriteLine(Run());""",
     '1', None),
    ('local-outer-mutable-pure', r"""Run():void { mutable c=0; def f():void \ {} { c++ } f(); System.Console.WriteLine(c); } Run();""",
     None, 'inferred {State} for the local function `f'),
    ('local-outer-mutable-indirect', r"""Run():void { mutable c=0; def f():void { c++ } def g():void \ {} { f() } g(); System.Console.WriteLine(c); } Run();""",
     None, 'inferred {State} for the local function `g'),
    ('local-own-mutable', r"""Run():int \ {} { def f(n:int):int \ {} { mutable s=0; def add(k:int):void { s+=k } add(n); add(1); s } f(2) } System.Console.WriteLine(Run());""",
     '3', None),
    ('kept-closure-state', r"""Run():int \ {} { mutable s=0; def add=(k:int)=>{ s+=k; s }; def twice(f:int->int):int { f(1)+f(2) } twice(add) } System.Console.WriteLine(Run());""",
     None, 'inferred {State} for `Run'),
    ('local-mask', r"""effect Work {IO + State} Run():void { mutable c=0; def f():void \ Work { c++; System.Console.WriteLine(c) } f(); } Run();""",
     '1', None),
    ('local-unknown', r"""Run():void { def f(x:int):int \ Foo { x } System.Console.WriteLine(f(1)); } Run();""",
     None, 'Unknown effect: Foo'),
    ('async-io', r"""async F():System.Threading.Tasks.Task[int] \ IO { mutable i=0; while(i<2) { await System.Threading.Tasks.Task.Delay(1); i=i+1 } i } System.Console.WriteLine(F().Result);""",
     '2', None),
    ('async-pure', r"""async F():System.Threading.Tasks.Task[int] \ {} { System.Console.WriteLine(1); await System.Threading.Tasks.Task.Delay(1); 2 } _=F();""",
     None, 'inferred {IO} for `F'),
    ('async-local', r"""async F():System.Threading.Tasks.Task { async def g():System.Threading.Tasks.Task[int] \ IO { await System.Threading.Tasks.Task.Delay(1); 2 } def r=await g(); System.Console.WriteLine(r) } F().Wait();""",
     '2', None),
    ('iterator-pure', r"""F():System.Collections.Generic.IEnumerable[int] \ {} { mutable i=1; while(i<3) { yield i; i=i+1 } } System.Console.WriteLine(string.Join(",",F()));""",
     '1,2', None),
    ('iterator-io', r"""F():System.Collections.Generic.IEnumerable[int] \ {} { System.Console.WriteLine(1); yield 1 } foreach(x in F()) System.Console.WriteLine(x);""",
     None, 'inferred {IO} for `F'),
]
for name, source, expected, error in cases:
    if a.case and name not in a.case:
        continue
    main.write_text(source + '\n')
    compiled = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(main), '-out:' + str(work / 'program.dll'),
                               '-launcher-', '-target-references:' + str(tc / 'references'), '-no-color'],
                              capture_output=True, text=True, timeout=120)
    diagnostic = compiled.stdout + compiled.stderr
    if error:
        assert compiled.returncode != 0 and error in diagnostic, (name, diagnostic)
        if name in ('pure-io', 'transitive', 'pure-state', 'pure-array', 'pure-ref'):
            assert 'this operation contributes the ' in diagnostic, (name, diagnostic)
    else:
        assert compiled.returncode == 0, (name, diagnostic)
        run = subprocess.run(['dotnet', str(work / 'program.dll')], capture_output=True, text=True, timeout=30)
        assert run.returncode == 0 and run.stdout.strip() == expected, (name, run.stdout, run.stderr)
    print('PASS:', name, flush=True)
    if (tc / 'nscript.exe').exists():
        script = work / 'check.ns'
        script.write_text(source + '\n')
        run = subprocess.run(['dotnet', str(tc / 'nscript.exe'), '--cache-dir', str(work / 'cache'), 'run', str(script)],
                             capture_output=True, text=True, timeout=120)
        diagnostic = run.stdout + run.stderr
        if error:
            assert run.returncode != 0 and error in diagnostic, (name, 'script', diagnostic)
        else:
            assert run.returncode == 0 and run.stdout.strip() == expected, (name, 'script', diagnostic)
        print('PASS:', name, 'as script', flush=True)

# Inferred summaries must survive a real assembly boundary; remove the source
# before compiling the consumer to prevent local-using source discovery.
library = work / 'effects_lib.n'
library.write_text(r'public Pure():int { 42 } '
                   r'public Dirty():void { System.Console.WriteLine(42); } '
                   r'public interface Open { Run():void; } '
                   r'public interface Closed { Run():void \ {}; } '
                   r'public Apply(f:int->int,x:int):int { f(x) } '
                   r'public Make():int->int { x=>x+1 } '
                   r'public MakeDirty():int->int { x=>{System.Console.WriteLine(x); x+1} } '
                   r'public MakeCaptured(f:int->int):int->int { x=>f(x) } '
                   r'public MakeHigher():(int->int)->int { f=>f(41) } '
                   r'public MakeGeneric[T](f:T->T):T->T { x=>f(x) } '
                   r'public MakeDelegate():System.Func[int,int] { x=>x+1 }' + '\n')
compiled = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(library), '-target:library',
                           '-out:' + str(work / 'effects_lib.dll'),
                           '-target-references:' + str(tc / 'references'), '-no-color'],
                          capture_output=True, text=True, timeout=120)
assert compiled.returncode == 0, compiled.stdout + compiled.stderr
library.rename(work / 'effects_lib.source')
for call, expected in [('Pure()', True), ('{ Dirty(); 42 }', False),
                       ('Apply(x=>x+1,41)', True), ('Apply(x=>{ Dirty(); x+1 },41)', False),
                       ('{ def f=Make(); f(41) }', True),
                       ('{ def f=MakeDirty(); f(41) }', False),
                       ('{ _=MakeDirty(); 42 }', True),
                       ('{ def f=MakeCaptured(x=>x+1); f(41) }', True),
                       ('{ def f=MakeCaptured(x=>{Dirty(); x+1}); f(41) }', False),
                       ('{ def f=MakeHigher(); f(x=>x+1) }', True),
                       ('{ def f=MakeHigher(); f(x=>{Dirty(); x+1}) }', False),
                       ('{ def f=MakeGeneric.[int](x=>x+1); f(41) }', True),
                       ('{ def f=MakeGeneric.[int](x=>{Dirty(); x+1}); f(41) }', False),
                       ('{ def f=MakeDelegate(); f.Invoke(41) }', True)]:
    main.write_text('using effects_lib;\n' + r'Answer():int \ {} { ' + call + ' }\nSystem.Console.WriteLine(Answer());\n')
    compiled = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(main), '-r:' + str(work / 'effects_lib.dll'),
                               '-out:' + str(work / 'program.dll'), '-launcher-',
                               '-target-references:' + str(tc / 'references'), '-no-color'],
                              capture_output=True, text=True, timeout=120)
    diagnostic = compiled.stdout + compiled.stderr
    assert (compiled.returncode == 0) == expected, diagnostic
    if expected:
        run = subprocess.run(['dotnet', str(work / 'program.dll')], capture_output=True, text=True, timeout=30)
        assert run.returncode == 0 and run.stdout.strip() == '42', run.stdout + run.stderr
    else:
        assert 'declared effect' in diagnostic, diagnostic
print('PASS: inferred effects consumed from compiled library metadata', flush=True)
for interface, effects, expected in [('Open', 'IO', False), ('Closed', '', True)]:
    main.write_text('using effects_lib;\nProbe(value:' + interface + '):void \\ {' + effects +
                    '} { value.Run(); }\nSystem.Console.WriteLine(42);\n')
    compiled = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(main), '-r:' + str(work / 'effects_lib.dll'),
                               '-out:' + str(work / 'program.dll'), '-launcher-',
                               '-target-references:' + str(tc / 'references'), '-no-color'],
                              capture_output=True, text=True, timeout=120)
    diagnostic = compiled.stdout + compiled.stderr
    assert (compiled.returncode == 0) == expected, diagnostic
    if not expected:
        assert 'declared effect' in diagnostic, diagnostic
print('PASS: abstract interface contracts survive separate compilation', flush=True)

# Unrelated CLR attributes can carry open generic Type arrays. Inspecting an
# effect contract must not convert those unrelated payloads to source types.
csc = None
for line in subprocess.run(['dotnet', '--list-sdks'], capture_output=True, text=True).stdout.splitlines():
    version, root = line.split(' ', 1)
    candidate = pathlib.Path(root.strip('[]')) / version / 'Roslyn' / 'bincore' / 'csc.dll'
    if candidate.exists():
        csc = candidate
if csc:
    foreign = work / 'Foreign.cs'
    foreign.write_text('''using System;
public sealed class TypesAttribute : Attribute { public TypesAttribute(params Type[] types) {} }
public static class Foreign {
  [Types(typeof(System.Collections.Generic.Dictionary<,>), typeof(System.Collections.Generic.List<>))]
  public static int Read() => 42;
  [Nemerle.Internal.EffectContractAttribute("{}")]
  public static Func<int,int> UnspecifiedFactory() => x => x+1;
}
public interface ForeignCallback {
  [Nemerle.Internal.EffectContractAttribute("{callback}")]
  [Nemerle.Internal.EffectParameterAttribute(0, "callback")]
  int Apply(Func<int,int> f, int x);
}
public abstract class ForeignCallbackBase {
  [Nemerle.Internal.EffectContractAttribute("{callback}")]
  [Nemerle.Internal.EffectParameterAttribute(0, "callback")]
  public abstract int Apply(Func<int,int> f, int x);
}
''')
    built = subprocess.run(['dotnet', str(csc), '-nologo', '-target:library', '-out:' + str(work / 'Foreign.dll'),
                            *['-r:' + str(r) for r in sorted((tc / 'references').glob('*.dll'))],
                            '-r:' + str(tc / 'Nemerle.dll'), str(foreign)],
                           capture_output=True, text=True, timeout=120)
    assert built.returncode == 0, built.stdout + built.stderr
    main.write_text(r'Answer():int \ IO { Foreign.Read() } System.Console.WriteLine(Answer());' + '\n')
    compiled = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(main), '-r:' + str(work / 'Foreign.dll'),
                               '-out:' + str(work / 'program.dll'), '-launcher-',
                               '-target-references:' + str(tc / 'references'), '-no-color'],
                              capture_output=True, text=True, timeout=120)
    assert compiled.returncode == 0, compiled.stdout + compiled.stderr
    run = subprocess.run(['dotnet', str(work / 'program.dll')], capture_output=True, text=True, timeout=30)
    assert run.returncode == 0 and run.stdout.strip() == '42', run.stdout + run.stderr
    print('PASS: unrelated CLR attribute payloads are not converted by effect lookup', flush=True)
    for body, accepted in [('_=Foreign.UnspecifiedFactory(); 42', True),
                            ('def f=Foreign.UnspecifiedFactory(); f.Invoke(41)', False)]:
        main.write_text(r'Answer():int \ {} { ' + body + ' } System.Console.WriteLine(Answer());\n')
        compiled = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(main), '-r:' + str(work / 'Foreign.dll'),
                                   '-out:' + str(work / 'program.dll'), '-launcher-',
                                   '-target-references:' + str(tc / 'references'), '-no-color'],
                                  capture_output=True, text=True, timeout=120)
        diagnostic = compiled.stdout + compiled.stderr
        assert (compiled.returncode == 0) == accepted, diagnostic
        if not accepted:
            assert 'declared effect' in diagnostic, diagnostic
    print('PASS: absent returned-callable metadata remains conservative', flush=True)
    for body, expected in [('f.Invoke(x)', True), ('x', True),
                           ('System.Console.WriteLine(x); f.Invoke(x)', False)]:
        main.write_text('class Adapter : ForeignCallback { '
                        'public Apply(f:System.Func[int,int], x:int):int { ' + body + ' } }\n'
                        'System.Console.WriteLine(42);\n')
        compiled = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(main), '-r:' + str(work / 'Foreign.dll'),
                                   '-out:' + str(work / 'program.dll'), '-launcher-',
                                   '-target-references:' + str(tc / 'references'), '-no-color'],
                                  capture_output=True, text=True, timeout=120)
        diagnostic = compiled.stdout + compiled.stderr
        assert (compiled.returncode == 0) == expected, (body, diagnostic)
        if not expected:
            assert 'implementation adds effects forbidden' in diagnostic, diagnostic
    print('PASS: inherited latent effect rows bind to implementation parameters', flush=True)
    for body, expected in [('f.Invoke(x)', True), ('x', True),
                           ('System.Console.WriteLine(x); f.Invoke(x)', False)]:
        main.write_text('class Adapter : ForeignCallbackBase { '
                        'public override Apply(f:System.Func[int,int], x:int):int { ' + body + ' } }\n'
                        'System.Console.WriteLine(42);\n')
        compiled = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(main), '-r:' + str(work / 'Foreign.dll'),
                                   '-out:' + str(work / 'program.dll'), '-launcher-',
                                   '-target-references:' + str(tc / 'references'), '-no-color'],
                                  capture_output=True, text=True, timeout=120)
        diagnostic = compiled.stdout + compiled.stderr
        assert (compiled.returncode == 0) == expected, (body, diagnostic)
        if not expected:
            assert 'implementation adds effects forbidden' in diagnostic, diagnostic
    print('PASS: class overrides preserve inherited latent effect rows across DLLs', flush=True)

# A private dependency of a public mask is resolved in the declaring library.
# The consuming compilation has only the DLL and cannot see the private name.
mask_lib = work / 'effects_masks.n'
mask_lib.write_text(r'''
effect PrivateIO {IO}
public effect PublicIO {PrivateIO + (State & Throw)}
public Log():void \ PublicIO { System.Console.WriteLine(42); }
public interface IMasked { Log():void \ PublicIO; }
public Bump(values:RegionArray[int,r]):void { values[0] += 1; }
''')
compiled = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(mask_lib), '-target:library',
                           '-out:' + str(work / 'effects_masks.dll'),
                           '-target-references:' + str(tc / 'references'), '-no-color'],
                          capture_output=True, text=True, timeout=120)
assert compiled.returncode == 0, compiled.stdout + compiled.stderr
mask_lib.rename(work / 'effects_masks.source')
for effect, accepted in [('PublicIO', True), ('IO', True), ('', False)]:
    main.write_text('using effects_masks;\nRun():void \\ {' + effect + '} {Log();} Run();\n')
    compiled = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(main), '-r:' + str(work / 'effects_masks.dll'),
                               '-out:' + str(work / 'program.dll'), '-launcher-',
                               '-target-references:' + str(tc / 'references'), '-no-color'],
                              capture_output=True, text=True, timeout=120)
    diagnostic = compiled.stdout + compiled.stderr
    assert (compiled.returncode == 0) == accepted, (effect, diagnostic)
    if accepted:
        run = subprocess.run(['dotnet', str(work / 'program.dll')], capture_output=True, text=True, timeout=30)
        assert run.returncode == 0 and run.stdout.strip() == '42', run.stdout + run.stderr
    else:
        assert 'declared effect' in diagnostic, diagnostic
print('PASS: named masks and expanded method contracts survive separate compilation', flush=True)
for effect, accepted in [('IO', True), ('', False)]:
    main.write_text('using effects_masks;\nProbe(value:IMasked):void \\ {' + effect
                    + '} {value.Log();}\nSystem.Console.WriteLine(42);\n')
    compiled = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(main), '-r:' + str(work / 'effects_masks.dll'),
                               '-out:' + str(work / 'program.dll'), '-launcher-',
                               '-target-references:' + str(tc / 'references'), '-no-color'],
                              capture_output=True, text=True, timeout=120)
    diagnostic = compiled.stdout + compiled.stderr
    assert (compiled.returncode == 0) == accepted, (effect, diagnostic)
    if not accepted:
        assert 'declared effect' in diagnostic, diagnostic
print('PASS: abstract mask contracts survive separate compilation', flush=True)

regional_consumer = r'''
using effects_masks;
Answer():int \ {}
{
  region scratch {
    def values = array[41] @ scratch;
    Bump(values);
    values[0]
  }
}
System.Console.WriteLine(Answer());
'''
main.write_text(regional_consumer)
compiled = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(main), '-r:' + str(work / 'effects_masks.dll'),
                           '-out:' + str(work / 'program.dll'), '-launcher-',
                           '-target-references:' + str(tc / 'references'), '-no-color'],
                          capture_output=True, text=True, timeout=120)
assert compiled.returncode == 0, compiled.stdout + compiled.stderr
run = subprocess.run(['dotnet', str(work / 'program.dll')], capture_output=True, text=True, timeout=30)
assert run.returncode == 0 and run.stdout.strip() == '42', run.stdout + run.stderr
print('PASS: a named region discharges a checked helper effect across a DLL', flush=True)
if (tc / 'nscript.exe').exists():
    script = work / 'region_consumer.ns'
    script.write_text('[assembly: DependsOn("effects_masks.dll")]\n' + regional_consumer)
    run = subprocess.run(['dotnet', str(tc / 'nscript.exe'), 'run', str(script), '--no-cache'],
                         capture_output=True, text=True, timeout=120)
    assert run.returncode == 0 and run.stdout.strip() == '42', run.stdout + run.stderr
    print('PASS: a named region discharges a checked helper effect across a DLL as a script', flush=True)
