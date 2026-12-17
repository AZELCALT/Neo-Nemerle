#!/usr/bin/env python3
"""Check automatic storage protection, call boundaries, and exceptional exits."""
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
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-synchronization-'))
print('Synchronization artifacts:', work, flush=True)
shutil.copy2(tc / 'Nemerle.dll', work / 'Nemerle.dll')
shutil.copy2(tc / 'ncc.runtimeconfig.json', work / 'program.runtimeconfig.json')
prelude = ('using Nemerle.Imperative; using System;\n'
           'class Cell {public mutable Value:int;}\n'
           'RunWorkers(work:void->void):void {def workers=array[System.Threading.Thread(work),System.Threading.Thread(work),'
           'System.Threading.Thread(work),System.Threading.Thread(work)]; '
           'foreach(worker in workers) worker.Start(); foreach(worker in workers) worker.Join();}\n'
           'RunMixed(left:void->void,right:void->void):void {'
           'def workers=array[System.Threading.Thread(left),System.Threading.Thread(right),'
           'System.Threading.Thread(left),System.Threading.Thread(right)];'
           'foreach(worker in workers) worker.Start(); foreach(worker in workers) worker.Join();}\n'
           'rule Owner {owned;} rule Writer {exclusive;}\n'
           'delegate Bump(value:ref int):void;\n'
           'delegate Add(value:ref int,amount:int):int; delegate Get(value:out int):bool;\n'
           'class Proof {'
           'public static Owned():int {let values[Owner]:array[int]=array[42]; values[0]}'
           'public static Exclusive(values[Writer]:array[int]):int {values[0]}'
           '[Nemerle.Internal.OwnershipMask] public static Masked(values[Writer]:array[int]):int {values[0]}'
           'public static Nested(shared:array[int]):int {def values=array[shared]; values[0][0]}'
           'public static Local():int {def values=array[41]; values[0]=values[0]+1; values[0]}'
           'public static LocalMethods():int {def values=array[41]; values.SetValue(42,0); values.GetValue(0) :> int}'
           'public static ArrayMethods(values:array[int]):void {values.SetValue((values.GetValue(0) :> int)+1,0);}'
           'public static ArrayShape(values:array[int]):int {values.Length+values.GetLength(0)+values.Rank}'
           'public static Returned():array[int] {def values=array[42]; values[0]=43; values}'
           'public static Passed():int {def values=array[42]; System.GC.KeepAlive(values); values[0]}'
           'public static Aliased():int {def values=array[42]; def alias=values; alias[0]}'
           'public static Reassigned():int {mutable values=array[42]; values=array[43]; values[0]}'
           'public static LocalNested(shared:array[int]):int {def values=array[shared]; values[0][0]}'
           'public static TemporaryLoop():int {mutable total=0; repeat(20000) {def values=array[1]; values[0]=2; total=total+values[0];} total}'
           'public static Guards(name:string):int {'
           'def method=typeof(Proof).GetMethod(name); when(method==null) throw System.Exception("missing method"); '
           'GuardCount(method)} '
           'public static FrozenGuards():int {'
           'def property=typeof(Nemerle.snapshot_runtime.FrozenArray[int]).GetProperty("Item"); '
           'when(property==null) throw System.Exception("missing indexer"); '
           'def method=property.GetGetMethod(); when(method==null) throw System.Exception("missing getter"); GuardCount(method)} '
           'private static GuardCount(method:System.Reflection.MethodInfo):int {mutable count=0; '
           'def body=method.GetMethodBody(); when(body==null) throw System.Exception("missing body"); '
           'foreach(local in body.LocalVariables) '
           'when((local.LocalType.FullName ?? "").Replace("+",".")=="Nemerle.synchronization_runtime.SegmentGuard") count++; count}'
           '}\n')
cases = [
    ('instance', 'def cell=Cell(); def Work():void {repeat(1000) cell.Value=cell.Value+1;} RunWorkers(Work); System.Console.WriteLine(cell.Value);', '4000'),
    ('begins-while-one-runs', 'def cell=Cell(); mutable go=true; def Work():void {repeat(200000) cell.Value=cell.Value+1;} mutable threads:list[System.Threading.Thread]=[]; repeat(4) {def thread=System.Threading.Thread(Work); thread.Start(); threads=thread::threads; repeat(20000) cell.Value=cell.Value+1;} foreach(thread in threads) thread.Join(); _=go; System.Console.WriteLine(cell.Value);', '880000'),
    ('static', 'RunWorkers(Counter.Work); System.Console.WriteLine(Counter.Value);', '4000'),
    ('captured-cell', 'mutable value:int=0; def view=ref value; def Work():void {repeat(1000) view=view+1;} RunWorkers(Work); System.Console.WriteLine(value);', '4000'),
    ('array', 'def values=array[0]; def alias=values; def Work():void {repeat(1000) alias[0]=values[0]+1;} RunWorkers(Work); System.Console.WriteLine(values[0]);', '4000'),
    ('array-methods-mixed', 'def values=array[0]; def Left():void {repeat(1000) {Proof.ArrayMethods(values); _=System.Threading.Thread.Yield();}} def Right():void {repeat(1000) {values[0]=values[0]+1; _=System.Threading.Thread.Yield();}} RunMixed(Left,Right); System.Console.WriteLine(values[0]); System.Console.WriteLine(Proof.Guards("ArrayMethods"));', '4000\n1'),
    ('array-shape-proof', 'System.Console.WriteLine(Proof.ArrayShape(array[42])); System.Console.WriteLine(Proof.Guards("ArrayShape"));', '3\n0'),
    ('span-receiver', 'def data=array[1,2,3,4]; def view=System.Span.[int](data); view[0]=10; System.Console.WriteLine(data[0]); System.Console.WriteLine(SumSpan(view.Slice(1,2)));', '10\n5'),
    ('readonly-span-receiver', 'def words="hello world".:AsSpan(); System.Console.WriteLine(words.Slice(words.:IndexOf(\' \')+1).ToString());', 'world'),
    ('readonly-span-struct-field', 'def data=array[Meter()]; data[0].Value=42; def view=System.ReadOnlySpan.[Meter](data); System.Console.WriteLine(view[0].Value); def item=view[0]; System.Console.WriteLine(item.Value);', '42\n42'),
    ('span-store-before-rhs', 'def data=array[0]; def view=System.Span.[int](data); try {view[2]=Operands.Amount();} catch {| _ is System.IndexOutOfRangeException => ();} System.Console.WriteLine(Operands.Calls); view[0]=Calculate(); System.Console.WriteLine(data[0]);', '0\n42'),
    ('span-ref-argument', 'def data=array[41]; def view=System.Span.[int](data); Increment(ref view[Operands.Index()]); System.Console.WriteLine(data[0]); System.Console.WriteLine(Operands.Calls);', '42\n1'),
    ('static-ref-return-argument', 'def data=array[41]; def view=System.Span.[int](data); _=System.Runtime.InteropServices.MemoryMarshal.GetReference(view); Increment(ref System.Runtime.InteropServices.MemoryMarshal.GetReference(view)); System.Console.WriteLine(data[0]);', '42'),
    ('call-boundary', 'def cell=Cell(); cell.Value=1; System.Console.WriteLine(Observe(cell)); cell.Value=42; System.Console.WriteLine(cell.Value);', 'False\n42'),
    ('exception-release', 'def cell=Cell(); try {Fail(cell);} catch {| _ is System.Exception => ();} def worker=System.Threading.Thread(()=>{def held=System.Threading.Monitor.TryEnter(cell,2000); when(held) System.Threading.Monitor.Exit(cell); System.Console.WriteLine(held);}); worker.Start(); worker.Join();', 'True'),
    ('receiver-once', 'def cell=Cell(); Holder.Get(cell).Value=Calculate(); System.Console.WriteLine(Holder.Calls); System.Console.WriteLine(cell.Value);', '1\n42'),
    ('null-field', 'try {def value=(null:Cell).Value; System.Console.WriteLine(value);} catch {| _ is System.NullReferenceException => System.Console.WriteLine(42);}', '42'),
    ('awaited-call-receiver', 'def gate=System.Threading.Tasks.TaskCompletionSource.[int]();'
     'def first=AsyncCallReceiver();first.Value=1;def second=AsyncCallReceiver();second.Value=100;'
     'def choice=AsyncCallChoice();choice.Current=first;def pending=AwaitedReceiver(gate.Task,choice);'
     'choice.Current=second;gate.SetResult(41);System.Console.WriteLine(pending.GetAwaiter().GetResult());', '42'),
    ('awaited-call-argument', 'def gate=System.Threading.Tasks.TaskCompletionSource.[int]();'
     'def input=Cell();input.Value=1;def pending=AwaitedArgument(gate.Task,input);'
     'input.Value=100;gate.SetResult(41);System.Console.WriteLine(pending.GetAwaiter().GetResult());', '42'),
    ('awaited-tuple-value', 'def gate=System.Threading.Tasks.TaskCompletionSource.[int]();'
     'def input=Cell();input.Value=1;def pending=AwaitedTuple(gate.Task,input);'
     'input.Value=100;gate.SetResult(41);System.Console.WriteLine(pending.GetAwaiter().GetResult());', '1\n41'),
    ('awaited-script-this', 'System.Console.WriteLine(NestedAsyncCallbacks(1).GetAwaiter().GetResult());', '6'),
    ('awaited-captured-loop', 'def gate=System.Threading.Tasks.TaskCompletionSource.[int]();'
     'def pending=CapturedLoop(10,gate.Task);gate.SetResult(1);'
     'System.Console.WriteLine(pending.GetAwaiter().GetResult());', '55'),
    ('awaited-field-selection', 'def gate=System.Threading.Tasks.TaskCompletionSource.[int]();'
     'def first=Cell();def second=Cell();def choice=AwaitedPicker();choice.Current=first;'
     'def pending=AwaitedField(gate.Task,choice,first,second);choice.Current=second;gate.SetResult(42);'
     'System.Console.WriteLine(pending.GetAwaiter().GetResult());', '42\n0'),
    ('awaited-array-selection', 'def gate=System.Threading.Tasks.TaskCompletionSource.[int]();'
     'def pending=AwaitedArray(gate.Task);gate.SetResult(42);'
     'System.Console.WriteLine(pending.GetAwaiter().GetResult());', '42\n0\n1'),
    ('generic-array-interface', 'mutable values:System.Collections.Generic.IEnumerable[int]=array[20,22];'
     'mutable total=0;foreach(value in values) total+=value;System.Console.WriteLine(total);', '42'),
    ('generic-array-iterator', 'def Values():System.Collections.Generic.IEnumerable[int] {'
     'mutable values:System.Collections.Generic.IEnumerable[int]=array[20,22];foreach(value in values) yield value;}'
     'mutable total=0;foreach(value in Values()) total+=value;System.Console.WriteLine(total);', '42'),
    ('null-array', 'try {def value=(null:array[int])[0]; System.Console.WriteLine(value);} catch {| _ is System.NullReferenceException => System.Console.WriteLine(42);}', '42'),
    ('bounds', 'try {def value=array[1][2]; System.Console.WriteLine(value);} catch {| _ is System.IndexOutOfRangeException => System.Console.WriteLine(42);}', '42'),
    ('exception-filter-call', 'def cell=Cell(); cell.Value=41; try {throw System.Exception();} catch {| _ when Calculate()==42 => cell.Value=42;} System.Console.WriteLine(cell.Value);', '42'),
    ('exception-filter-throws', 'def cell=Cell(); cell.Value=41; try {throw System.Exception();} catch {| _ when Calculate()/0==42 => cell.Value=1; | _ => cell.Value=42;} System.Console.WriteLine(cell.Value);', '42'),
    ('exclusive-proof', 'System.Console.WriteLine(Proof.Owned()); System.Console.WriteLine(Proof.Guards("Owned")); System.Console.WriteLine(Proof.Guards("Exclusive")); System.Console.WriteLine(Proof.Guards("Masked")); System.Console.WriteLine(Proof.Guards("Nested"));', '42\n0\n0\n1\n1'),
    ('iterator-inline-loop', 'def cell=Cell(); cell.Value=42; def iterator=Values(cell).GetEnumerator(); while(iterator.MoveNext()) System.Console.WriteLine(iterator.Current); iterator.Dispose();', '42\n42\n42'),
    ('async-segments', 'def cell=Cell(); AwaitWrite(cell).GetAwaiter().GetResult(); System.Console.WriteLine(cell.Value);', '42'),
    ('managed-reference', 'def cell=Cell(); def Work():void {repeat(1000) Increment(ref cell.Value);} RunWorkers(Work); System.Console.WriteLine(cell.Value);', '4000'),
    ('managed-reference-array', 'def values=array[0]; def Work():void {repeat(1000) Increment(ref values[0]);} RunWorkers(Work); System.Console.WriteLine(values[0]);', '4000'),
    ('managed-reference-forward', 'def cell=Cell(); def Work():void {repeat(1000) Forward(ref cell.Value);} RunWorkers(Work); System.Console.WriteLine(cell.Value);', '4000'),
    ('managed-reference-mixed', 'def cell=Cell(); Increment(ref cell.Value); cell.Value=0; def Left():void {repeat(1000) {Increment(ref cell.Value); _=System.Threading.Thread.Yield();}} def Right():void {repeat(1000) {cell.Value=cell.Value+1; _=System.Threading.Thread.Yield();}} RunMixed(Left,Right); System.Console.WriteLine(cell.Value);', '4000'),
    ('virtual-reference-mixed', 'def cell=Cell(); def worker:Incrementer=DerivedIncrementer(); def Left():void {repeat(1000) {worker.Run(ref cell.Value); _=System.Threading.Thread.Yield();}} def Right():void {repeat(1000) {cell.Value=cell.Value+1; _=System.Threading.Thread.Yield();}} RunMixed(Left,Right); System.Console.WriteLine(cell.Value);', '4000'),
    ('interface-reference-mixed', 'def cell=Cell(); def worker:IIncrementer=DerivedIncrementer(); def Left():void {repeat(1000) {worker.Run(ref cell.Value); _=System.Threading.Thread.Yield();}} def Right():void {repeat(1000) {cell.Value=cell.Value+1; _=System.Threading.Thread.Yield();}} RunMixed(Left,Right); System.Console.WriteLine(cell.Value);', '4000'),
    ('base-reference-mixed', 'def cell=Cell(); def worker=DerivedIncrementer(); def Left():void {repeat(1000) {worker.BaseRun(ref cell.Value); _=System.Threading.Thread.Yield();}} def Right():void {repeat(1000) {cell.Value=cell.Value+1; _=System.Threading.Thread.Yield();}} RunMixed(Left,Right); System.Console.WriteLine(cell.Value);', '4000'),
    ('generic-reference-mixed', 'def cell=Cell(); def Left():void {repeat(1000) {GenericForward(ref cell.Value,"tag"); _=System.Threading.Thread.Yield();}} def Right():void {repeat(1000) {cell.Value=cell.Value+1; _=System.Threading.Thread.Yield();}} RunMixed(Left,Right); System.Console.WriteLine(cell.Value);', '4000'),
    ('generic-virtual-reference-mixed', 'def cell=Cell(); def worker:Incrementer=DerivedIncrementer(); def Left():void {repeat(1000) {worker.GenericRun(ref cell.Value,"tag"); _=System.Threading.Thread.Yield();}} def Right():void {repeat(1000) {cell.Value=cell.Value+1; _=System.Threading.Thread.Yield();}} RunMixed(Left,Right); System.Console.WriteLine(cell.Value);', '4000'),
    ('generic-interface-reference-mixed', 'def cell=Cell(); def worker:IIncrementer=DerivedIncrementer(); def Left():void {repeat(1000) {worker.GenericRun(ref cell.Value,"tag"); _=System.Threading.Thread.Yield();}} def Right():void {repeat(1000) {cell.Value=cell.Value+1; _=System.Threading.Thread.Yield();}} RunMixed(Left,Right); System.Console.WriteLine(cell.Value);', '4000'),
    ('static-reference-mixed', 'def Left():void {repeat(1000) {Increment(ref Counter.Value); _=System.Threading.Thread.Yield();}} RunMixed(Left,Counter.Work); System.Console.WriteLine(Counter.Value);', '4000'),
    ('captured-reference-mixed', 'mutable value=0; def alias=ref value; def Left():void {repeat(1000) {Increment(ref alias); _=System.Threading.Thread.Yield();}} def Right():void {repeat(1000) {alias=alias+1; _=System.Threading.Thread.Yield();}} RunMixed(Left,Right); System.Console.WriteLine(value);', '4000'),
    ('delegate-reference-mixed', 'def cell=Cell(); def callback=Bump(Increment); def Left():void {repeat(1000) {callback(ref cell.Value); _=System.Threading.Thread.Yield();}} def Right():void {repeat(1000) {cell.Value=cell.Value+1; _=System.Threading.Thread.Yield();}} RunMixed(Left,Right); System.Console.WriteLine(cell.Value);', '4000'),
    ('multicast-reference-mixed', 'def cell=Cell(); def callback=System.Delegate.Combine(Bump(Increment),Bump(Increment)) :> Bump; def Left():void {repeat(1000) {callback(ref cell.Value); _=System.Threading.Thread.Yield();}} def Right():void {repeat(1000) {cell.Value=cell.Value+1; _=System.Threading.Thread.Yield();}} RunMixed(Left,Right); System.Console.WriteLine(cell.Value);', '6000'),
    ('multicast-operands-once', 'def values=array[0]; def callback=System.Delegate.Combine(Add(AddValue),Add(AddValue)) :> Add; def result=callback(ref values[Operands.Index()],Operands.Amount()); System.Console.WriteLine(result); System.Console.WriteLine(values[0]); System.Console.WriteLine(Operands.Calls);', '10\n10\n2'),
    ('multicast-out', 'def callback=System.Delegate.Combine(Get(FirstOut),Get(LastOut)) :> Get; mutable value:int; def result=callback(out value); System.Console.WriteLine(result); System.Console.WriteLine(value);', 'True\n42'),
    ('multicast-throws', 'def cell=Cell(); def callback=System.Delegate.Combine(Bump(IncrementThenThrow),Bump(Increment)) :> Bump; try {callback(ref cell.Value);} catch {| _ is System.Exception => ();} System.Console.WriteLine(cell.Value); Increment(ref cell.Value); System.Console.WriteLine(cell.Value);', '1\n2'),
    ('multicast-filter', 'def callback=System.Delegate.Combine(Get(FirstOut),Get(LastOut)) :> Get; mutable value:int; try {throw System.Exception();} catch {| _ when callback(out value) => System.Console.WriteLine(value);}', '42'),
    ('null-delegate-operands', 'def callback:Bump=null; def values=array[0]; try {callback(ref values[Operands.Index()]);} catch {| _ is System.NullReferenceException => ();} System.Console.WriteLine(Operands.Calls);', '1'),
    ('managed-reference-filter', 'def cell=Cell(); try {throw System.Exception();} catch {| _ when IncrementFilter(ref cell.Value) => ();} System.Console.WriteLine(cell.Value);', '1'),
    ('managed-out', 'def cell=Cell(); SetOut(out cell.Value); System.Console.WriteLine(cell.Value);', '42'),
    ('struct-receiver', 'def cell=MeterCell(); def Work():void {repeat(1000) cell.State.Increment();} RunWorkers(Work); System.Console.WriteLine(cell.State.Value);', '4000'),
    ('struct-receiver-mixed', 'def cell=MeterCell(); def Left():void {repeat(1000) {cell.State.Increment(); _=System.Threading.Thread.Yield();}} def Right():void {repeat(1000) {cell.State.Value=cell.State.Value+1; _=System.Threading.Thread.Yield();}} RunMixed(Left,Right); System.Console.WriteLine(cell.State.Value);', '4000'),
    ('struct-array-receiver-mixed', 'def states=array[Meter()]; def Left():void {repeat(1000) {states[0].Increment(); _=System.Threading.Thread.Yield();}} def Right():void {repeat(1000) {states[0].Value=states[0].Value+1; _=System.Threading.Thread.Yield();}} RunMixed(Left,Right); System.Console.WriteLine(states[0].Value);', '4000'),
    ('constrained-struct-reference-mixed', 'def cell=MeterCell(); def Left():void {repeat(1000) {Constrained(ref cell.State); _=System.Threading.Thread.Yield();}} def Right():void {repeat(1000) {cell.State.Value=cell.State.Value+1; _=System.Threading.Thread.Yield();}} RunMixed(Left,Right); System.Console.WriteLine(cell.State.Value);', '4000'),
    ('constructor-reference', 'def cell=Cell(); def Work():void {repeat(1000) _=Constructed(ref cell.Value);} RunWorkers(Work); System.Console.WriteLine(cell.Value);', '4000'),
    ('generic-constructor-reference', 'def cell=Cell(); def Work():void {repeat(1000) {def item:GenericConstructed[string]=GenericConstructed(ref cell.Value,"x"); _=item;}} RunWorkers(Work); System.Console.WriteLine(cell.Value);', '4000'),
    ('null-indirect-receiver', 'def cell=Cell(); try {(null:UninitializedTarget).Increment(ref cell.Value);} catch {| _ is System.NullReferenceException => System.Console.WriteLine(42);}', '42'),
    ('initializer-failure', 'def cell=Cell(); try {BrokenTarget.Increment(ref cell.Value);} catch {| _ is System.TypeInitializationException => ();} Increment(ref cell.Value); System.Console.WriteLine(cell.Value);', '1'),
    ('immutable-proof', 'def frozen=copy array[42]; System.Console.WriteLine(frozen[0]); System.Console.WriteLine(Proof.FrozenGuards());', '42\n0'),
    ('locality-proof', 'System.Console.WriteLine(Proof.Local()); System.Console.WriteLine(Proof.Guards("Local")); System.Console.WriteLine(Proof.Guards("Returned")); System.Console.WriteLine(Proof.Guards("Passed")); System.Console.WriteLine(Proof.Guards("Aliased")); System.Console.WriteLine(Proof.Guards("Reassigned")); System.Console.WriteLine(Proof.Guards("LocalNested")); System.Console.WriteLine(Proof.TemporaryLoop()); System.Console.WriteLine(Proof.Guards("TemporaryLoop")); System.Console.WriteLine(Proof.LocalMethods()); System.Console.WriteLine(Proof.Guards("LocalMethods"));', '42\n0\n1\n1\n1\n1\n1\n40000\n0\n42\n0'),
]
helpers = ('class Counter {public static mutable Value:int=0; public static Work():void {repeat(1000) Value=Value+1;}}\n'
           'class Holder {public static mutable Calls:int=0; public static Get(value:Cell):Cell {Calls++; value}}\n'
           'Observe(value:Cell):bool {System.Threading.Monitor.IsEntered(value)}\n'
           'Calculate():int {42}\n'
           'Values(cell:Cell):System.Collections.Generic.IEnumerable[int] {repeat(3) yield cell.Value;}\n'
           'async AwaitWrite(cell:Cell):System.Threading.Tasks.Task {cell.Value=41; await System.Threading.Tasks.Task.Yield(); cell.Value=42;}\n'
           'Increment(value:ref int):void {value=value+1;}\n'
           'Forward(value:ref int):void {Increment(ref value);}\n'
           'GenericForward[T](value:ref int,marker:T):void {_=marker; Increment(ref value);}\n'
           'AddValue(value:ref int,amount:int):int {value=value+amount; value}\n'
           'FirstOut(value:out int):bool {value=1; false}\n'
           'LastOut(value:out int):bool {value=42; true}\n'
           'IncrementThenThrow(value:ref int):void {value=value+1; throw System.Exception();}\n'
           'class Operands {public static mutable Calls:int=0; public static Index():int {Calls++; 0} public static Amount():int {Calls++; 5}}\n'
           'IncrementFilter(value:ref int):bool {value=value+1; true}\n'
           'SetOut(value:out int):void {value=42;}\n'
           'interface IValueIncrement {Increment():void;}\n'
           'struct Meter:IValueIncrement {public mutable Value:int; public Increment():void {Value=Value+1;}}\n'
           'Constrained[T](value:ref T):void where T:IValueIncrement {value.Increment();}\n'
           'SumSpan(values:System.Span[int]):int {mutable total=0; foreach(value in values) total+=value; total}\n'
           'class MeterCell {public mutable State:Meter;}\n'
           'class Constructed {public this(value:ref int) {value=value+1;}}\n'
           'class GenericConstructed[T] {public this(value:ref int,item:T) {value=value+1; _=item;}}\n'
           'class UninitializedTarget {static this() {System.Console.WriteLine("unexpected initialization");} public Increment(value:ref int):void {value=value+1;}}\n'
           'class BrokenTarget {static this() {throw System.Exception();} public static Increment(value:ref int):void {value=value+1;}}\n'
           'interface IIncrementer {Run(value:ref int):void; GenericRun[T](value:ref int,marker:T):void;}\n'
           'class Incrementer:IIncrementer {public virtual Run(value:ref int):void {value=value+1;} public virtual GenericRun[T](value:ref int,marker:T):void {_=marker; value=value+1;}}\n'
           'class DerivedIncrementer:Incrementer {public override Run(value:ref int):void {value=value+1;} public BaseRun(value:ref int):void {base.Run(ref value);} public override GenericRun[T](value:ref int,marker:T):void {_=marker; value=value+1;}}\n'
           'Fail(value:Cell):void {value.Value=1; throw System.Exception();}\n')
case_helpers = {
    'awaited-call-receiver': 'class AsyncCallReceiver {public mutable Value:int;public Add(n:int):int {Value+n}}'
        'class AsyncCallChoice {public mutable Current:AsyncCallReceiver;}'
        'async AwaitedReceiver(gate:System.Threading.Tasks.Task[int],choice:AsyncCallChoice):System.Threading.Tasks.Task[int] {'
        'choice.Current.Add(await gate)}',
    'awaited-call-argument': 'Combine(first:int,second:int):int {first+second}'
        'async AwaitedArgument(gate:System.Threading.Tasks.Task[int],input:Cell):System.Threading.Tasks.Task[int] {'
        'Combine(input.Value,await gate)}',
    'awaited-tuple-value': 'async AwaitedTuple(gate:System.Threading.Tasks.Task[int],input:Cell):System.Threading.Tasks.Task[string] {'
        'def pair=(input.Value,await gate);pair[0].ToString()+"\\n"+pair[1].ToString()}',
    'awaited-script-this': 'async SlowDouble(n:int):System.Threading.Tasks.Task[int] {'
        'await System.Threading.Tasks.Task.Delay(1);n*2}'
        'async NestedAsyncCallbacks(n:int):System.Threading.Tasks.Task[int] {'
        'def total=await System.Threading.Tasks.Task.WhenAll('
        'System.Threading.Tasks.Task.Run(async ()=>await SlowDouble(n)),SlowDouble(2));'
        'total[0]+total[1]}',
    'awaited-captured-loop': 'async CapturedLoop(n:int,gate:System.Threading.Tasks.Task[int]):System.Threading.Tasks.Task[int] {'
        'mutable total=0;for(mutable i=1;i<=n;i++) {'
        'def read=()=>i;def value=await gate;total+=read()*value;}total}',
    'awaited-field-selection': 'class AwaitedPicker {public mutable Current:Cell;}'
        'async AwaitedField(gate:System.Threading.Tasks.Task[int],choice:AwaitedPicker,first:Cell,second:Cell):System.Threading.Tasks.Task[string] {'
        'choice.Current.Value=await gate;first.Value.ToString()+"\\n"+second.Value.ToString()}',
    'awaited-array-selection': 'async AwaitedArray(gate:System.Threading.Tasks.Task[int]):System.Threading.Tasks.Task[string] {'
        'mutable values=array[0,0];values[Operands.Index()]=await gate;'
        'values[0].ToString()+"\\n"+values[1].ToString()+"\\n"+Operands.Calls.ToString()}',
}
for name, body, expected in cases:
    if a.case and name not in a.case:
        continue
    source = prelude + helpers + case_helpers.get(name, '') + 'Run():void {' + body + '} Run();\n'
    path = work / 'main.n'
    path.write_text(source)
    compiled = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(path), '-out:' + str(work / 'program.dll'),
                               '-launcher-', '-target-references:' + str(tc / 'references'), '-no-color'],
                              capture_output=True, text=True, timeout=120)
    assert compiled.returncode == 0, (name, compiled.stdout + compiled.stderr)
    run = subprocess.run(['dotnet', str(work / 'program.dll')], capture_output=True, text=True, timeout=30)
    assert run.returncode == 0 and run.stdout.strip() == expected, (name, run.stdout, run.stderr)
    print('PASS:', name, flush=True)
    script = work / 'check.ns'
    script.write_text(source)
    run = subprocess.run(['dotnet', str(tc / 'nscript.exe'), '--cache-dir', str(work / 'cache'), 'run', str(script)],
                         capture_output=True, text=True, timeout=120)
    assert run.returncode == 0 and run.stdout.strip() == expected, (name, 'script', run.stdout, run.stderr)
    print('PASS:', name, 'as script', flush=True)

for name, body in [
    ('readonly-span-ref-rejected', 'def data=array[41]; def view=System.ReadOnlySpan.[int](data); Increment(ref view[0]);'),
    ('readonly-span-store-rejected', 'def data=array[41]; def view=System.ReadOnlySpan.[int](data); view[0]=42;'),
    ('value-call-ref-rejected', 'Increment(ref Calculate());'),
    ('value-overload-ref-rejected', 'Increment(ref System.Math.Abs(-1));'),
]:
    if a.case and name not in a.case:
        continue
    source = prelude + helpers + case_helpers.get(name, '') + 'Run():void {' + body + '} Run();\n'
    for suffix in ('.n', '.ns'):
        path = work / ('rejected' + suffix)
        path.write_text(source)
        command = (['dotnet', str(tc / 'ncc.exe'), str(path), '-launcher-',
                    '-out:' + str(work / 'rejected.dll'),
                    '-target-references:' + str(tc / 'references'), '-no-color'] if suffix == '.n'
                   else ['dotnet', str(tc / 'nscript.exe'), 'run', str(path), '--no-cache'])
        rejected = subprocess.run(command, capture_output=True, text=True, timeout=120)
        output = rejected.stdout + rejected.stderr
        assert rejected.returncode != 0 and 'read-only' in output, (name, suffix, output)
        print('PASS:', name, suffix, flush=True)

if not a.case or 'parallel-compilation' in a.case:
    # Generated macro-context helpers are shared by parallel typers. Repeated
    # macro-heavy compiles caught a static-owner/array lock-order inversion
    # only after the compiler, macros and runtime had all been self-hosted.
    path = work / 'parallel.n'
    methods = ''.join('public static F%d():int {mutable value=0; repeat(2) value++; value}' % i
                      for i in range(32))
    path.write_text('using Nemerle.Imperative; class ParallelProbe {' + methods +
                    '} System.Console.WriteLine(ParallelProbe.F0());\n')
    for iteration in range(4):
        compiled = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(path),
                                   '-out:' + str(work / 'program.dll'), '-parallel+', '-launcher-',
                                   '-target-references:' + str(tc / 'references'), '-no-color'],
                                  capture_output=True, text=True, timeout=45)
        assert compiled.returncode == 0, ('parallel macro contexts', iteration, compiled.stdout, compiled.stderr)
        run = subprocess.run(['dotnet', str(work / 'program.dll')], capture_output=True, text=True, timeout=30)
        assert run.returncode == 0 and run.stdout.strip() == '2', (iteration, run.stdout, run.stderr)
    print('PASS: repeated parallel macro-heavy compilation', flush=True)

if not a.case or 'clr-ref-return-order' in a.case:
    csc = None
    for line in subprocess.run(['dotnet', '--list-sdks'], capture_output=True, text=True).stdout.splitlines():
        version, root = line.split(' ', 1)
        candidate = pathlib.Path(root.strip('[]')) / version / 'Roslyn' / 'bincore' / 'csc.dll'
        if candidate.exists():
            csc = candidate
    assert csc, 'a C# compiler is required for ref-return checks'
    fixture = work / 'RefProbe.cs'
    fixture.write_text('using System; public struct RefMeter {public int Value; public void Increment(){Value++;}} '
                       'public static class RefProbe {public static RefMeter Meter; public static int Value=41; '
                       'public static string Text="before"; public static ref string TextRef(){return ref Text;} '
                       'public static int Calls; public static ref RefMeter Next(){Calls++; return ref Meter;} '
                       'public static ref int NextInt(){Console.WriteLine("next"); return ref Value;} '
                       'public static int Amount(){Console.WriteLine("amount"); return 1;}}\n')
    compiled = subprocess.run(['dotnet', str(csc), '-nologo', '-target:library',
                               '-out:' + str(work / 'RefProbe.dll'),
                               *['-r:' + str(ref) for ref in sorted((tc / 'references').glob('*.dll'))], str(fixture)],
                              capture_output=True, text=True, timeout=120)
    assert compiled.returncode == 0, compiled.stdout + compiled.stderr
    fixture.rename(work / 'RefProbe.source')
    source = prelude + helpers + ('Run():void {def cell=Cell(); cell.Value=1; '
                                  'RefProbe.Next().Increment(); System.Console.WriteLine(RefProbe.Calls); '
                                  'System.Console.WriteLine(RefProbe.Meter.Value); '
                                  '_=AddValue(ref RefProbe.NextInt(),RefProbe.Amount()); '
                                  'System.Console.WriteLine(RefProbe.Value); '
                                  'RefProbe.TextRef()="after"; System.Console.WriteLine(RefProbe.Text);} Run();\n')
    path = work / 'ref_order.n'
    path.write_text(source)
    compiled = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(path), '-r:' + str(work / 'RefProbe.dll'),
                               '-out:' + str(work / 'program.dll'), '-launcher-',
                               '-target-references:' + str(tc / 'references'), '-no-color'],
                              capture_output=True, text=True, timeout=120)
    assert compiled.returncode == 0, compiled.stdout + compiled.stderr
    run = subprocess.run(['dotnet', str(work / 'program.dll')], capture_output=True, text=True, timeout=30)
    expected = '1\n1\nnext\namount\n42\nafter'
    assert run.returncode == 0 and run.stdout.strip() == expected, (run.stdout, run.stderr)
    print('PASS: CLR ref-return receivers and arguments evaluate once in source order', flush=True)
    script = work / 'ref_order.ns'
    script.write_text('[assembly: DependsOn("RefProbe.dll")]\n' + source)
    run = subprocess.run(['dotnet', str(tc / 'nscript.exe'), 'run', str(script), '--no-cache'],
                         capture_output=True, text=True, timeout=120)
    assert run.returncode == 0 and run.stdout.strip() == expected, (run.stdout, run.stderr)
    print('PASS: CLR ref-return evaluation order and reference stores as script', flush=True)

if not a.case or 'lock-order' in a.case:
    source = pathlib.Path(__file__).with_name('lock_order.n')
    built = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(source), '-out:' + str(work / 'lock-order.exe'),
                            '-target-references:' + str(tc / 'references'), '-no-color'], capture_output=True, text=True, timeout=180)
    assert built.returncode == 0, built.stdout + built.stderr
    shutil.copy2(tc / 'ncc.runtimeconfig.json', work / 'lock-order.runtimeconfig.json')
    names = ['two known', 'move and sum', 'sum while moving', 'chain', 'ring', 'arrays', 'static', 'static total', 'caught']
    wanted = sorted([name + ': exact' for name in names] + ['half-done moves seen: 0', 'taken outside a plan: 0'])
    for _ in range(5):
        run = subprocess.run(['dotnet', str(work / 'lock-order.exe')], capture_output=True, text=True, timeout=300)
        assert run.returncode == 0 and sorted(run.stdout.split('\n')[:-1]) == wanted, (run.stdout, run.stderr)
    print('PASS: threads using the same objects in opposite orders finish, with exact totals', flush=True)

if not a.case or 'clr-ref-return-multicast' in a.case:
    # These CLR masks use the same public handoff/guard protocol as emitted
    # Nemerle methods. Inspect the selected array monitor deterministically;
    # a single-target control distinguishes handoff loss from fixture errors.
    version, root = subprocess.check_output(['dotnet', '--list-sdks'], text=True).splitlines()[-1].split(' ', 1)
    csc = pathlib.Path(root.strip('[]')) / version / 'Roslyn/bincore/csc.dll'
    fixture = work / 'RefCallbacks.cs'
    fixture.write_text('''using System; using System.Reflection; using System.Threading;
using Segment=Nemerle.synchronization_runtime.SynchronizationSegment;
public delegate ref int RefGetter(ref int value);
public delegate ref readonly int ReadGetter(ref int value);
public static class RefCallbacks {
 public static object Root; public static string Seen=""; public static int Calls, AmountCalls;
 public static Segment Enter(MethodBase method) {
  var segment=new Segment(); segment.Attach(method); segment.TouchIndirect();
  Seen+=Monitor.IsEntered(Root)?"1":"0"; return segment;
 }
 public static ref int First(ref int value) {using(var segment=Enter(MethodBase.GetCurrentMethod())) {return ref value;}}
 public static ref int Last(ref int value) {using(var segment=Enter(MethodBase.GetCurrentMethod())) {return ref value;}}
 public static ref int NullFirst(ref int value) {
  using(var segment=Enter(MethodBase.GetCurrentMethod())) {return ref System.Runtime.CompilerServices.Unsafe.NullRef<int>();}
 }
 public static ref int ThrowFirst(ref int value) {
  using(var segment=Enter(MethodBase.GetCurrentMethod())) {throw new InvalidOperationException("stop");}
 }
 public static ref readonly int ReadFirst(ref int value) {
  using(var segment=Enter(MethodBase.GetCurrentMethod())) {return ref System.Runtime.CompilerServices.Unsafe.NullRef<int>();}
 }
 public static ref readonly int ReadLast(ref int value) {
  using(var segment=Enter(MethodBase.GetCurrentMethod())) {return ref value;}
 }
 public static ReadGetter MakeReadonly() {return (ReadGetter)Delegate.Combine(new ReadGetter(ReadFirst),new ReadGetter(ReadLast));}
 public sealed class Instance {
  public ref int Read(ref int value) {using(var segment=Enter(MethodBase.GetCurrentMethod())) {return ref value;}}
 }
 public static RefGetter Make(int mode) {
  RefGetter first=First, last=Last;
  if(mode==0) return first;
  if(mode==2) first=NullFirst;
  if(mode==3) first=ThrowFirst;
  if(mode==4) return (RefGetter)Delegate.Combine(first,first,last);
  if(mode==5) {first=new Instance().Read; last=new Instance().Read;}
  return (RefGetter)Delegate.Combine(first,last);
 }
}''')
    compiled = subprocess.run(['dotnet', str(csc), '-nologo', '-target:library',
                               '-out:' + str(work / 'RefCallbacks.dll'), '-r:' + str(work / 'Nemerle.dll'),
                               *['-r:' + str(ref) for ref in sorted((tc / 'references').glob('*.dll'))], str(fixture)],
                              capture_output=True, text=True, timeout=120)
    assert compiled.returncode == 0, compiled.stdout + compiled.stderr
    fixture.rename(work / 'RefCallbacks.source')
    source = ('using Nemerle.Imperative;'
              'RefIndex():int {RefCallbacks.Calls++;0}'
              'RefAmount():int {RefCallbacks.AmountCalls++;1}'
              'RefAdd(value:ref int,amount:int):void {value=value+amount;}'
              'Run(mode:int):void {mutable values=array[41];RefCallbacks.Root=values;RefCallbacks.Seen="";'
              'RefCallbacks.Calls=0;RefCallbacks.AmountCalls=0;mutable callback=RefCallbacks.Make(mode);'
              'try {RefAdd(ref callback(ref values[RefIndex()]),RefAmount());}'
              'catch {| _ is System.InvalidOperationException => values[0]=42;}'
              'System.Console.WriteLine(values[0]);System.Console.WriteLine(RefCallbacks.Seen);'
              'System.Console.WriteLine(RefCallbacks.Calls);System.Console.WriteLine(RefCallbacks.AmountCalls);}'
              'ReadRun(mode:int):void {mutable values=array[41];RefCallbacks.Root=values;RefCallbacks.Seen="";'
              'RefCallbacks.Calls=0;mutable callback=RefCallbacks.Make(mode);mutable value=0;'
              'try {value=callback(ref values[RefIndex()]);}catch {| _ is System.InvalidOperationException => value=41;}'
              'System.Console.WriteLine(value);System.Console.WriteLine(RefCallbacks.Seen);System.Console.WriteLine(RefCallbacks.Calls);}'
              'ReadonlyRun():void {mutable values=array[41];RefCallbacks.Root=values;RefCallbacks.Seen="";'
              'RefCallbacks.Calls=0;mutable callback=RefCallbacks.MakeReadonly();mutable value=callback(ref values[RefIndex()]);'
              'System.Console.WriteLine(value);System.Console.WriteLine(RefCallbacks.Seen);System.Console.WriteLine(RefCallbacks.Calls);}'
              'Run(0);Run(1);Run(2);Run(3);Run(4);Run(5);'
              'ReadRun(0);ReadRun(1);ReadRun(2);ReadRun(3);ReadRun(4);ReadRun(5);ReadonlyRun();')
    expected = '\n'.join('42\n' + seen + '\n1\n' + ('0' if mode == 3 else '1')
                         for mode, seen in enumerate(['1', '11', '11', '1', '111', '11']))
    expected += '\n' + '\n'.join('41\n' + seen + '\n1' for seen in ['1', '11', '11', '1', '111', '11'])
    expected += '\n41\n11\n1'
    path = work / 'ref_multicast.n'
    path.write_text(source)
    compiled = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(path), '-r:' + str(work / 'RefCallbacks.dll'),
                               '-out:' + str(work / 'program.dll'), '-launcher-',
                               '-target-references:' + str(tc / 'references'), '-no-color'],
                              capture_output=True, text=True, timeout=120)
    assert compiled.returncode == 0, compiled.stdout + compiled.stderr
    run = subprocess.run(['dotnet', str(work / 'program.dll')], capture_output=True, text=True, timeout=30)
    assert run.returncode == 0 and run.stdout.strip() == expected, (run.returncode, run.stdout, run.stderr)
    print('PASS: ref-return multicast roots reach each target; only the last address is used; operands and throws preserve CLR order', flush=True)
    script = work / 'ref_multicast.ns'
    script.write_text('[assembly: DependsOn("RefCallbacks.dll")]\n' + source)
    run = subprocess.run(['dotnet', str(tc / 'nscript.exe'), 'run', str(script), '--no-cache'],
                         capture_output=True, text=True, timeout=120)
    assert run.returncode == 0 and run.stdout.strip() == expected, (run.returncode, run.stdout, run.stderr)
    print('PASS: ref-return multicast handoffs and selected addresses as script', flush=True)
    rejected = 'mutable value=41;mutable callback=RefCallbacks.MakeReadonly();callback(ref value)=42;'
    path.write_text(rejected)
    compiled = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(path), '-r:' + str(work / 'RefCallbacks.dll'),
                               '-out:' + str(work / 'readonly_rejected.dll'), '-launcher-',
                               '-target-references:' + str(tc / 'references'), '-no-color'],
                              capture_output=True, text=True, timeout=120)
    assert compiled.returncode != 0 and 'needed a writable location' in compiled.stdout + compiled.stderr, compiled.stdout + compiled.stderr
    script.write_text('[assembly: DependsOn("RefCallbacks.dll")]\n' + rejected)
    run = subprocess.run(['dotnet', str(tc / 'nscript.exe'), 'run', str(script), '--no-cache'],
                         capture_output=True, text=True, timeout=120)
    assert run.returncode != 0 and 'needed a writable location' in run.stdout + run.stderr, run.stdout + run.stderr
    print('PASS: source and script still reject writes through readonly callback returns', flush=True)

if not a.case or 'clr-interop' in a.case:
    library = work / 'sync_library.n'
    library.write_text('using Nemerle.Imperative;\n'
                       'public class Cell {public mutable Value:int;}\n'
                       'public Make():Cell {Cell()}\n'
                       'public Raw(value:ref int):void {value=value+1;}\n'
                       'public ByCell(cell:Cell):void {Raw(ref cell.Value);}\n'
                       'public Direct(cell:Cell):void {cell.Value=cell.Value+1;}\n')
    compiled = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(library), '-target:library',
                               '-out:' + str(work / 'sync_library.dll'),
                               '-target-references:' + str(tc / 'references'), '-no-color'],
                              capture_output=True, text=True, timeout=120)
    assert compiled.returncode == 0, compiled.stdout + compiled.stderr
    library.rename(work / 'sync_library.source')
    native = work / 'native.n'
    native.write_text('using Nemerle.Imperative; using sync_library; '
                      'def cell=Make(); def Left():void {repeat(1000) {Raw(ref cell.Value); _=System.Threading.Thread.Yield();}} '
                      'def Right():void {repeat(1000) {Direct(cell); _=System.Threading.Thread.Yield();}} '
                      'def workers=array[System.Threading.Thread(Left),System.Threading.Thread(Right),'
                      'System.Threading.Thread(Left),System.Threading.Thread(Right)]; '
                      'foreach(worker in workers) worker.Start(); foreach(worker in workers) worker.Join(); '
                      'System.Console.WriteLine(cell.Value);\n')
    compiled = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(native),
                               '-r:' + str(work / 'sync_library.dll'), '-out:' + str(work / 'program.dll'),
                               '-launcher-', '-target-references:' + str(tc / 'references'), '-no-color'],
                              capture_output=True, text=True, timeout=120)
    assert compiled.returncode == 0, compiled.stdout + compiled.stderr
    run = subprocess.run(['dotnet', str(work / 'program.dll')], capture_output=True, text=True, timeout=30)
    assert run.returncode == 0 and run.stdout.strip() == '4000', (run.stdout, run.stderr)
    print('PASS: ref roots and ordinary field updates coordinate across DLLs', flush=True)

    csc = None
    for line in subprocess.run(['dotnet', '--list-sdks'], capture_output=True, text=True).stdout.splitlines():
        version, root = line.split(' ', 1)
        candidate = pathlib.Path(root.strip('[]')) / version / 'Roslyn' / 'bincore' / 'csc.dll'
        if candidate.exists():
            csc = candidate
    assert csc, 'a C# compiler is required for synchronization boundary checks'
    consumer = work / 'Consumer.cs'
    consumer.write_text('using System; using System.Threading; '
                        'public static class Consumer { public static void Main() {'
                        'var cell=sync_library.Make(); '
                        'Action left=()=>{for(int i=0;i<1000;i++){sync_library.ByCell(cell); Thread.Yield();}}; '
                        'Action right=()=>{for(int i=0;i<1000;i++){sync_library.Direct(cell); Thread.Yield();}}; '
                        'var workers=new[]{new Thread(()=>left()),new Thread(()=>right()),new Thread(()=>left()),new Thread(()=>right())}; '
                        'foreach(var worker in workers)worker.Start(); foreach(var worker in workers)worker.Join(); '
                        'Console.WriteLine(cell.Value); '
                        'int value=0; Action raw=()=>{for(int i=0;i<1000;i++)sync_library.Raw(ref value);}; '
                        'workers=new[]{new Thread(()=>raw()),new Thread(()=>raw()),new Thread(()=>raw()),new Thread(()=>raw())}; '
                        'foreach(var worker in workers)worker.Start(); foreach(var worker in workers)worker.Join(); '
                        'Console.WriteLine(value); }}\n')
    compiled = subprocess.run(['dotnet', str(csc), '-nologo', '-target:exe',
                               '-out:' + str(work / 'Consumer.dll'),
                               *['-r:' + str(ref) for ref in sorted((tc / 'references').glob('*.dll'))],
                               '-r:' + str(work / 'Nemerle.dll'), '-r:' + str(work / 'sync_library.dll'), str(consumer)],
                              capture_output=True, text=True, timeout=120)
    assert compiled.returncode == 0, compiled.stdout + compiled.stderr
    shutil.copy2(tc / 'ncc.runtimeconfig.json', work / 'Consumer.runtimeconfig.json')
    run = subprocess.run(['dotnet', str(work / 'Consumer.dll')], capture_output=True, text=True, timeout=30)
    assert run.returncode == 0 and run.stdout.strip() == '4000\n4000', (run.stdout, run.stderr)
    assert not (work / 'Nemerle.Compiler.dll').exists()
    print('PASS: C# calls ordinary masks and raw ref ABI with runtime-only deployment', flush=True)
