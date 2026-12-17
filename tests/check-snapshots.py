#!/usr/bin/env python3
"""Check immutable copy expressions, deep array copies, and ownership sources."""
import argparse
import pathlib
import shutil
import subprocess
import tempfile

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--toolchain', type=pathlib.Path, required=True)
parser.add_argument('--case', action='append', default=[])
args = parser.parse_args()
toolchain = args.toolchain.resolve()
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-snapshots-'))
print('Snapshot artifacts:', work, flush=True)
shutil.copy2(toolchain / 'Nemerle.dll', work / 'Nemerle.dll')
shutil.copy2(toolchain / 'ncc.runtimeconfig.json', work / 'program.runtimeconfig.json')
rules = 'using Nemerle.Imperative; rule Owner {owned;} rule Reader {shared;}\n'
cases = [
    ('snapshot-no-public-constructor', 'class Box {public mutable Value:int=42;}def frozen=copy Box();System.Console.WriteLine((frozen:object).GetType().GetConstructors().Length);', '0', None),
    ('generic-inherited-data', 'class Parent[T] {public mutable Value:T;public this(value:T) {Value=value;}}class Child[T]:Parent[T] {public this(value:T) {base(value);}}def source:Child[array[int]]=Child(array[42]);def frozen=copy source;source.Value[0]=43;System.Console.WriteLine(frozen.Value[0]);', '42', None),
    ('closed-generic-inherited-data', 'class Parent[T] {public mutable Value:T;public this(value:T) {Value=value;}}class Child:Parent[array[int]] {public this() {base(array[42]);}}def source=Child();def frozen=copy source;source.Value[0]=43;System.Console.WriteLine(frozen.Value[0]);', '42', None),
    ('generic-inherited-nested-argument', 'class Box[T] {public mutable Value:T;public this(value:T) {Value=value;}}class Parent[T] {public mutable Value:T;public this(value:T) {Value=value;}}class Child[T]:Parent[Box[T]] {public this(value:T) {base(Box(value));}}def source:Child[array[int]]=Child(array[42]);def frozen=copy source;source.Value.Value[0]=43;System.Console.WriteLine(frozen.Value.Value[0]);', '42', None),
    ('generic-inherited-self-cycle', 'class Parent[T] {public mutable Value:T;public mutable Next:Parent[T];public this(value:T) {Value=value;}}class Child[T]:Parent[T] {public this(value:T) {base(value);}}def source:Child[array[int]]=Child(array[42]);source.Next=source;def frozen=copy source;source.Value[0]=43;System.Console.WriteLine(frozen.Next.Value[0]);System.Console.WriteLine(System.Object.ReferenceEquals(frozen,frozen.Next));', '42\nTrue', None),
    ('generic-inherited-recursive-argument', 'class Parent[T] {public mutable Value:T;public this(value:T) {Value=value;}}class Child[T]:Parent[Link[T]] {public this() {base(null);}}class Link[T]:Child[T] {}def source=Child.[int]();def frozen=copy source;System.Console.WriteLine(frozen.Value==null);', 'True', None),
    ('inherited-private-data', 'class Parent {private mutable value:int=42;public Value:int {get {value}}public Change():void {value=44;}}class Child:Parent {public mutable Other:int=43;}def source=Child();def frozen=copy source;source.Change();source.Other=45;System.Console.WriteLine(frozen.Value);System.Console.WriteLine(frozen.Other);', '42\n43', None),
    ('inherited-protected-getter', 'class Parent {protected mutable value:int=42;}class Child:Parent {public Value:int {get {this.value+1}}}def source=Child();def frozen=copy source;System.Console.WriteLine(frozen.Value);', '43', None),
    ('inherited-virtual-getter', 'class Parent {protected mutable value:int=42;public virtual Value:int {get {value}}}class Child:Parent {public override Value:int {get {base.Value+1}}}def source=Child();def frozen=copy source;System.Console.WriteLine(frozen.Value);', '43', None),
    ('inherited-abstract-getter', 'abstract class Parent {protected mutable value:int=42;public abstract Value:int {get;}}class Child:Parent {public override Value:int {get {value+1}}}def source=Child();def frozen=copy source;System.Console.WriteLine(frozen.Value);', '43', None),
    ('generic-inherited-abstract-getter', 'abstract class Parent[T] {protected mutable value:T;public this(value:T) {this.value=value;}public abstract Value:T {get;}}class Child[T]:Parent[T] {public this(value:T) {base(value);}public override Value:T {get {value}}}def source:Child[array[int]]=Child(array[42]);def frozen=copy source;source.Value[0]=43;System.Console.WriteLine(frozen.Value[0]);', '42', None),
    ('inherited-abstract-indexer', 'abstract class Parent {protected mutable values:array[int]=array[42];public abstract Item[index:int]:int {get;}public Change():void {values[0]=43;}}class Child:Parent {public override Item[index:int]:int {get {values[index]}}}def source=Child();def frozen=copy source;source.Change();System.Console.WriteLine(frozen[0]);', '42', None),
    ('inherited-abstract-indexer-overloads', 'abstract class Parent {protected mutable values:array[int]=array[42];public abstract Item[index:int]:int {get;}public abstract Item[name:string]:int {get;}}class Child:Parent {public override Item[index:int]:int {get {values[index]}}public override Item[name:string]:int {get {values[0]+1}}}def frozen=copy Child();System.Console.WriteLine(frozen[0]);System.Console.WriteLine(frozen["x"]);', '42\n43', None),
    ('inherited-shadowed-field', 'class Parent {public mutable Value:int=42;}class Child:Parent {public new mutable Value:int=43;public BaseValue:int {get {base.Value}}}def source=Child();def frozen=copy source;source.Value=44;System.Console.WriteLine(frozen.Value);System.Console.WriteLine(frozen.BaseValue);', '43\n42', None),
    ('inherited-self-cycle', 'class Parent {public mutable Next:Parent;public mutable Value:int=42;}class Child:Parent {public mutable Other:int=43;}def source=Child();source.Next=source;def frozen=copy source;source.Value=44;System.Console.WriteLine(frozen.Next.Value);System.Console.WriteLine(System.Object.ReferenceEquals(frozen,frozen.Next));', '42\nTrue', None),
    ('inherited-derived-backref', 'class Parent {public mutable Next:Child;public mutable Value:int=42;}class Child:Parent {}def source=Child();source.Next=source;def frozen=copy source;source.Value=44;System.Console.WriteLine(frozen.Next.Value);System.Console.WriteLine(System.Object.ReferenceEquals(frozen,frozen.Next));', '42\nTrue', None),
    ('polymorphic-existing-schema', 'class Parent {public mutable Value:int=42;}class Child:Parent {public mutable Extra:int=43;}class Holder {public mutable Item:Parent;}def seed=copy Child();def source=Holder();source.Item=Child();def frozen=copy source;source.Item.Value=44;System.Console.WriteLine(frozen.Item.Value);System.Console.WriteLine(frozen.Item.GetType().DeclaringType==typeof(Child));', '42\nTrue', None),
    ('polymorphic-generic-existing-schema', 'class Parent[T] {public mutable Value:T;public this(value:T) {Value=value;}}class Child[T]:Parent[T] {public this(value:T) {base(value);}}class Holder[T] {public mutable Item:Parent[T];}def seed=copy Child(array[41]);def source:Holder[array[int]]=Holder();source.Item=Child(array[42]);def frozen=copy source;source.Item.Value[0]=44;System.Console.WriteLine(frozen.Item.Value[0]);', '42', None),
    ('polymorphic-unseeded-field', 'class Parent {public mutable Value:int=42;}class Child:Parent {public mutable Other:int=43;}class Holder {public mutable Item:Parent;}def source=Holder();source.Item=Child();def frozen=copy source;source.Item.Value=44;System.Console.WriteLine(frozen.Item.Value);System.Console.WriteLine(frozen.Item.GetType().GetField("Other")?.GetValue(frozen.Item));', '42\n43', None),
    ('polymorphic-unseeded-generic', 'class Parent[T] {public mutable Value:T;public this(value:T) {Value=value;}}class Child[T]:Parent[T] {public this(value:T) {base(value);}}def source:Parent[array[int]]=Child(array[42]);def frozen=copy source;source.Value[0]=43;System.Console.WriteLine(frozen.Value[0]);', '42', None),
    ('polymorphic-unseeded-transitive', 'class Parent {public mutable Value:int=42;}class Middle:Parent {public mutable Other:int=43;}class Child:Middle {public mutable Last:int=44;}def source:Parent=Child();def frozen=copy source;System.Console.WriteLine(frozen.Value);System.Console.WriteLine(frozen.GetType().GetField("Other")?.GetValue(frozen));System.Console.WriteLine(frozen.GetType().GetField("Last")?.GetValue(frozen));', '42\n43\n44', None),
    ('polymorphic-unseeded-native-subtype', 'class Parent {public Value:int=42;}sealed class Child:Parent {public Other:int=43;}def source:Parent=Child();def frozen=copy source;System.Console.WriteLine(frozen.Value);System.Console.WriteLine(frozen.GetType().GetField("Other")?.GetValue(frozen));', '42\n43', None),
    ('polymorphic-unseeded-generic-native-subtype', 'class Parent[T] {public Value:T;public this(value:T) {Value=value;}}sealed class Child[T]:Parent[T] {public this(value:T) {base(value);}}def source:Parent[int]=Child(42);def frozen=copy source;System.Console.WriteLine(frozen.Value);', '42', None),
    ('polymorphic-unseeded-resource', 'class Parent {public mutable Value:int=42;}class Child:Parent,System.IDisposable {public Dispose():void {}}def source:Parent=Child();try {def frozen=copy source;System.Console.WriteLine(frozen.Value);}catch {| _ is System.InvalidCastException => System.Console.WriteLine(1);}', '1', None),
    ('polymorphic-unseeded-opaque', 'class Parent {public mutable Value:int=42;}class Child:Parent {public mutable Other:object=object();}def source:Parent=Child();try {def frozen=copy source;System.Console.WriteLine(frozen.Value);}catch {| _ is System.InvalidCastException => System.Console.WriteLine(1);}', '1', None),
    ('polymorphic-unrelated-generic-layouts', 'class Parent[T] {public mutable Value:T;public this(value:T) {Value=value;}}class Handle:System.IDisposable {public Dispose():void {}}class UnusedHandle:Parent[Handle] {public this() {base(Handle());}}class UnusedOpaque:Parent[object] {public this() {base(object());}}class UnusedPointer:Parent[int] {public mutable Handle:System.IntPtr;public this() {base(0);}}def source=Parent(42);def frozen=copy source;System.Console.WriteLine(frozen.Value);', '42', None),
    ('polymorphic-unseeded-getter', 'class Parent {public mutable Value:int=42;}class Child:Parent {public mutable Other:int=43;public Twice:int {get {Other*2}}}def value=Child();def source:Parent=value;def frozen=copy source;value.Other=44;System.Console.WriteLine(frozen.GetType().GetProperty("Twice")?.GetValue(frozen));', '86', None),
    ('polymorphic-unseeded-inherited-getter', 'class Parent {protected mutable value:int=42;}class Child:Parent {public Value:int {get {value+1}}}def source:Parent=Child();def frozen=copy source;System.Console.WriteLine(frozen.GetType().GetProperty("Value")?.GetValue(frozen));', '43', None),
    ('polymorphic-unseeded-generic-getter', 'class Parent[T] {protected mutable value:T;public this(value:T) {this.value=value;}}class Child[T]:Parent[T] {public this(value:T) {base(value);}public Value:T {get {value}}}def source:Parent[array[int]]=Child(array[42]);def frozen=copy source;def values=frozen.GetType().GetProperty("Value")?.GetValue(frozen) :> Nemerle.snapshot_runtime.FrozenArray[int];System.Console.WriteLine(values[0]);', '42', None),
    ('polymorphic-unseeded-indexer', 'class Parent {public mutable Values:array[int]=array[42];}class Child:Parent {public Item[index:int]:int {get {Values[index]+1}}}def source:Parent=Child();def frozen=copy source;source.Values[0]=44;System.Console.WriteLine(frozen.GetType().GetProperty("Item")?.GetValue(frozen,array[(0:object)]));', '43', None),
    ('polymorphic-unseeded-effectful-getter', 'class Parent {public mutable Value:int=42;}class Child:Parent {public Noisy:int {get {System.Console.WriteLine("bad");42}}}def source:Parent=Child();try {def frozen=copy source;System.Console.WriteLine(frozen.Value);}catch {| _ is System.InvalidCastException => System.Console.WriteLine(1);}', '1', None),
    ('polymorphic-unseeded-mutating-getter', 'class Parent {public mutable Value:int=42;}class Child:Parent {public Mutating:int {get {Value++;Value}}}def source:Parent=Child();try {def frozen=copy source;System.Console.WriteLine(frozen.Value);}catch {| _ is System.InvalidCastException => System.Console.WriteLine(1);}', '1', None),
    ('polymorphic-unseeded-cast-getter', 'class Leaf {public mutable Value:int=42;}class Parent {public mutable Data:Leaf=Leaf();}class Child:Parent {public Casted:Leaf {get {Data:Leaf}}}def source:Parent=Child();try {def frozen=copy source;System.Console.WriteLine(frozen.Data.Value);}catch {| _ is System.InvalidCastException => System.Console.WriteLine(1);}', '1', None),
    ('polymorphic-mixed-native-view-base-first', 'class Parent {public Value:int=42;}sealed class Child:Parent {public Other:int=43;}def value=Child();def source:(Parent*Child)=(value,value);try {def frozen=copy source;System.Console.WriteLine(System.Object.ReferenceEquals(frozen[0],frozen[1]));}catch {| _ is System.InvalidCastException => System.Console.WriteLine(1);}', '1', None),
    ('polymorphic-mixed-native-view-native-first', 'class Parent {public Value:int=42;}sealed class Child:Parent {public Other:int=43;}def value=Child();def source:(Child*Parent)=(value,value);try {def frozen=copy source;System.Console.WriteLine(System.Object.ReferenceEquals(frozen[0],frozen[1]));}catch {| _ is System.InvalidCastException => System.Console.WriteLine(1);}', '1', None),
    ('polymorphic-shared-derived', 'class Parent {public mutable Value:int=42;public mutable Next:Parent;}class Child:Parent {public mutable Extra:int=43;}class Holder {public mutable Base:Parent;public mutable Derived:Child;}def child=Child();child.Next=child;def source=Holder();source.Base=child;source.Derived=child;def frozen=copy source;child.Value=44;System.Console.WriteLine(frozen.Base.Value);System.Console.WriteLine(frozen.Derived.Extra);System.Console.WriteLine(System.Object.ReferenceEquals(frozen.Base,frozen.Derived));System.Console.WriteLine(System.Object.ReferenceEquals(frozen.Base.Next,frozen.Derived));', '42\n43\nTrue\nTrue', None),
    ('object-snapshot-immutable-policy', 'rule Frozen {immutable;}class Box {public mutable Value:int=42;}Run():void {def value=copy Box();let frozen[Frozen]:_=value;System.Console.WriteLine(frozen.Value);}Run();', '42', None),
    ('default-field-array', 'class Holder {public mutable Values:array[int]=array[42];} Run():void {def holder=Holder();def frozen=copy holder.Values;holder.Values[0]=43;System.Console.WriteLine(frozen[0]);}Run();', '42', None),
    ('default-field-readonly', 'class Holder {public mutable Values:array[int]=array[42];} def holder=Holder();def frozen=copy holder.Values;frozen[0]=43;', None, 'read-only'),
    ('default-static-field', 'class Holder {public static mutable Values:array[int]=array[42];public static Run():void {def frozen=copy Values;Values[0]=43;System.Console.WriteLine(frozen[0]);}}Holder.Run();', '42', None),
    ('default-array-element', 'def values=array[array[42]];def frozen=copy values[0];values[0][0]=43;System.Console.WriteLine(frozen[0]);', '42', None),
    ('default-indexer-element', 'def values=System.Collections.Generic.List.[array[int]]();values.Add(array[42]);def frozen=copy values[0];values[0][0]=43;System.Console.WriteLine(frozen[0]);', '42', None),
    ('default-field-selected-once', 'class Holder {public static mutable Calls:int=0;public mutable Values:array[int]=array[42];public static Select(value:Holder):Holder {Calls++;value;}}def holder=Holder();def frozen=copy Holder.Select(holder).Values;holder.Values[0]=43;System.Console.WriteLine(frozen[0]);System.Console.WriteLine(Holder.Calls);', '42\n1', None),
    ('default-index-selected-once', 'class Indices {public static mutable Calls:int=0;public static Next():int {Calls++;0;}}def values=array[array[42]];def frozen=copy values[Indices.Next()];values[0][0]=43;System.Console.WriteLine(frozen[0]);System.Console.WriteLine(Indices.Calls);', '42\n1', None),
    ('default-field-explicit-mutable', 'class Holder {public mutable Values:array[int]=array[42];}def holder=Holder();mutable retained=holder.Values;holder.Values[0]=43;System.Console.WriteLine(retained[0]);', '43', None),
    ('default-readonly-field-binding', 'class Holder {public Values:array[int]=array[42];}def holder=Holder();def retained=holder.Values;holder.Values[0]=43;System.Console.WriteLine(retained[0]);', '43', None),
    ('default-property', 'class Holder {public mutable Values:array[int]=array[42];public static mutable Reads:int=0;public Data:array[int] {get {Reads++;Values}set {Values=value;}}}def holder=Holder();def frozen=copy holder.Data;holder.Values[0]=43;System.Console.WriteLine(frozen[0]);System.Console.WriteLine(Holder.Reads);', '42\n1', None),
    ('default-source-class-element', 'class Payload {public mutable Value:int=42;}Run():void {def values=array[Payload()];def frozen=copy values[0];values[0].Value=43;System.Console.WriteLine(frozen.Value);}Run();', '42', None),
    ('default-source-class-under-lock', 'class Payload {public mutable Value:int=42;}Run():void {def gate=object();def values=array[Payload()];lock(gate) {def frozen=copy values[0];values[0].Value=43;System.Console.WriteLine(frozen.Value);}}Run();', '42', None),
    ('default-opaque-class-under-lock', 'class Payload {public Value:System.Reflection.Assembly;}Run():void {def gate=object();def values=System.Collections.Generic.List.[Payload]();values.Add(Payload());lock(gate) {def frozen=copy values[0];_=frozen;}}Run();', None, 'immutable snapshot representation'),
    ('ordinary-typed-method-group', 'class Helpers {public static Echo(value:int):int {value}public static Echo(value:string):string {value}}Run():void {def selected:int->int=Helpers.Echo;System.Console.WriteLine(selected(42));}Run();', '42', None),
    ('ordinary-file-method-group', 'class Helpers {public static Echo(value:int):int {value}public static Echo(value:string):string {value}}def selected:int->int=Helpers.Echo;System.Console.WriteLine(selected(42));', '42', None),
    ('ordinary-typed-delegate-group', 'delegate Echo(value:int):int;class Helpers {public static Echo(value:int):int {value}public static Echo(value:string):string {value}}Run():void {def selected:Echo=Helpers.Echo;System.Console.WriteLine(selected(42));}Run();', '42', None),
    ('ordinary-generic-method-group', 'class Helpers {public static Identity[T](value:T):T {value}}Run():void {def selected:int->int=Helpers.Identity;System.Console.WriteLine(selected(42));}Run();', '42', None),
    ('ordinary-instance-group-once', 'class Helpers {public static mutable Calls:int=0;public static Select(value:Helpers):Helpers {Calls++;value}public Echo(value:int):int {value}public Echo(value:string):string {value}}Run():void {def owner=Helpers();def selected:int->int=Helpers.Select(owner).Echo;System.Console.WriteLine(selected(42));System.Console.WriteLine(Helpers.Calls);}Run();', '42\n1', None),
    ('ordinary-labeled-block', 'Run():void {def answer=blockRet:{blockRet(42);0};System.Console.WriteLine(answer);}Run();', '42', None),
    ('ordinary-file-labeled-block', 'def answer=blockRet:{42};System.Console.WriteLine(answer);', '42', None),
    ('ordinary-foreach-pattern-binding', 'class Cell {public mutable Value:int=41;}Run():void {def values=array[Cell()];foreach(cell in values) {| current => current.Value=42;}System.Console.WriteLine(values[0].Value);}Run();', '42', None),
    ('ordinary-foreach-binding-readonly', 'class Cell {}Run():void {def values=array[Cell()];foreach(cell in values) {| _ => cell=Cell();}}Run();', None, 'read-only'),
    ('ordinary-using-reference-binding', 'class Resource:System.IDisposable {public static mutable Drops:int=0;public Dispose():void {Drops++;}}class Holder {public mutable Value:Resource=Resource();}Run():void {def holder=Holder();using(resource=holder.Value) {_=resource;}System.Console.WriteLine(Resource.Drops);}Run();', '1', None),
    ('default-local-array', 'Run():void {mutable source=array[42]; def frozen=copy source; source[0]=43; System.Console.WriteLine(frozen[0]);} Run();', '42', None),
    ('default-file-array', 'mutable source=array[42]; def frozen=copy source; source[0]=43; System.Console.WriteLine(frozen[0]);', '42', None),
    ('default-owned-array', 'Run():void {let source[Owner]:array[int]=array[42]; def frozen=copy source; source[0]=43; System.Console.WriteLine(frozen[0]);} Run();', '42', None),
    ('default-borrowed-array', 'Run():void {let source[Owner]:array[int]=array[42]; {let view[Reader]:array[int]=source; def frozen=copy view; System.Console.WriteLine(frozen[0]);}} Run();', '42', None),
    ('default-readonly', 'Run():void {mutable source=array[42]; def frozen=copy source; frozen[0]=43;} Run();', None, 'read-only'),
    ('default-union', 'Run(flag:bool):void {mutable source=array[42]; if(flag) source="abc"; def frozen=copy source; match(frozen) {| values is Nemerle.snapshot_runtime.FrozenArray[int] => System.Console.WriteLine(values[0]); | text is string => System.Console.WriteLine(text.Length);}} Run(false); Run(true);', '42\n3', None),
    ('default-content', 'Run(flag:bool):void {mutable source=array[42]; if(flag) source="abc"; def frozen:content=copy source; match(frozen) {| values is Nemerle.snapshot_runtime.FrozenArray[int] => System.Console.WriteLine(values[0]); | text is string => System.Console.WriteLine(text.Length);}} Run(false); Run(true);', '42\n3', None),
    ('default-content-file', 'mutable source=41; when(System.Environment.GetCommandLineArgs().Length>0) source="abc"; def frozen:content=copy source; System.Console.WriteLine(frozen.Type.Name);', 'String', None),
    ('explicit-union', 'Run(flag:bool):void {mutable source=array[42]; if(flag) source="abc"; def frozen=copy source; match(frozen) {| values is Nemerle.snapshot_runtime.FrozenArray[int] => System.Console.WriteLine(values[0]); | text is string => System.Console.WriteLine(text.Length);}} Run(false); Run(true);', '42\n3', None),
    ('default-old-reference', 'Run():void {mutable source=array[42]; mutable previous=source; source=array[43]; previous[0]=44; System.Console.WriteLine(source[0]); System.Console.WriteLine(previous[0]);} Run();', '43\n44', None),
    ('tuple-scalar', 'def source=(41,42); def frozen=copy source; System.Console.WriteLine(frozen[1]);', '42', None),
    ('tuple-array', 'def source=(array[42],41); def frozen=copy source; source[0][0]=43; System.Console.WriteLine(frozen[0][0]); System.Console.WriteLine(frozen[1]);', '42\n41', None),
    ('tuple-class', 'def source=(array[42],41,42,43); def frozen=copy source; source[0][0]=43; System.Console.WriteLine(frozen[0][0]); System.Console.WriteLine(frozen[3]);', '42\n43', None),
    ('tuple-cycle', 'class Node {public mutable Round:array[int]*Node*int*int;} def node=Node(); def source=(array[42],node,1,2); node.Round=source; def frozen=copy source; source[0][0]=43; System.Console.WriteLine(frozen[0][0]); System.Console.WriteLine(System.Object.ReferenceEquals(frozen,frozen[1].Round));', '42\nTrue', None),
    ('tuple-sharing', 'def tuple=(array[42],1,2,3); def source=array[tuple,tuple]; def frozen=copy source; tuple[0][0]=43; System.Console.WriteLine(frozen[0][0][0]); System.Console.WriteLine(System.Object.ReferenceEquals(frozen[0],frozen[1]));', '42\nTrue', None),
    ('tuple-write', 'def source=(array[42],41); def frozen=copy source; frozen[0][0]=43;', None, 'read-only'),
    ('default-file-typed', 'mutable source=array[42]; def frozen:Nemerle.snapshot_runtime.FrozenArray[int]=copy source; source[0]=43; System.Console.WriteLine(frozen[0]);', '42', None),
    ('default-typed', 'Run():void {mutable source=array[42]; def frozen:Nemerle.snapshot_runtime.FrozenArray[int]=copy source; source[0]=43; System.Console.WriteLine(frozen[0]);} Run();', '42', None),
    ('default-tuple-pattern', 'Run():void {mutable source=(array[42],41); def (frozen,value)=copy source; source[0][0]=43; System.Console.WriteLine(frozen[0]); System.Console.WriteLine(value);} Run();', '42\n41', None),
    ('scalar', 'mutable value=42; def frozen=copy value; value=43; System.Console.WriteLine(frozen);', '42', None),
    ('vector', 'def source=array[42]; def frozen=copy source; source[0]=43; System.Console.WriteLine(frozen[0]); System.Console.WriteLine(frozen.Length);', '42\n1', None),
    ('nested-sharing', 'def inner=array[42]; def source=array[inner,inner]; def frozen=copy source; inner[0]=43; System.Console.WriteLine(frozen[0][0]); System.Console.WriteLine(System.Object.ReferenceEquals(frozen[0],frozen[1]));', '42\nTrue', None),
    ('native-reference-sharing', 'sealed class Data {public Value:int=42;}def value=Data();def source=array[value,value];def frozen=copy source;System.Console.WriteLine(System.Object.ReferenceEquals(value,frozen[0]));System.Console.WriteLine(System.Object.ReferenceEquals(frozen[0],frozen[1]));', 'True\nTrue', None),
    ('owned-source', 'Run():void {let source[Owner]:array[int]=array[42]; def frozen=copy source; source[0]=43; System.Console.WriteLine(frozen[0]);} Run();', '42', None),
    ('borrowed-source', 'Run():void {let source[Owner]:array[int]=array[42]; {let view[Reader]:array[int]=source; def frozen=copy view; System.Console.WriteLine(frozen[0]);}} Run();', '42', None),
    ('recopy', 'def source=array[42]; def frozen=copy source; def again=copy frozen; System.Console.WriteLine(again[0]);', '42', None),
    ('null-subarray', 'def source=array[(null:array[int]),array[42]]; def frozen=copy source; System.Console.WriteLine(frozen[0]==null); System.Console.WriteLine(frozen[1][0]);', 'True\n42', None),
    ('write', 'def frozen=copy array[42]; frozen[0]=43;', None, 'read-only'),
    ('nested-write', 'def frozen=copy array[array[42]]; frozen[0][0]=43;', None, 'read-only'),
    ('reference-only', '[Nemerle.Internal.ReferenceOnly] class Handle {} def frozen=copy Handle();', None, 'reference-only'),
    ('struct-fields', 'struct Box {public mutable Value:array[int]; public this(value:array[int]) {Value=value;}} def source=Box(array[42]); def frozen=copy source; source.Value[0]=43; System.Console.WriteLine(frozen.Value[0]);', '42', None),
    ('generic-struct', 'struct Box[T] {public mutable Value:T; public this(value:T) {Value=value;}} def source:Box[array[int]]=Box(array[42]); def frozen=copy source; source.Value[0]=43; System.Console.WriteLine(frozen.Value[0]);', '42', None),
    ('struct-resource', 'struct Handle:System.IDisposable {public Dispose():void {}} def frozen=copy Handle();', None, 'reference-only'),
    ('object-fields', 'class Box {public mutable Value:int=42;} def source=Box(); def frozen=copy source; source.Value=43; System.Console.WriteLine(frozen.Value);', '42', None),
    ('object-cycle', 'class Node {public mutable Value:int=42; public mutable Next:Node;} def source=Node(); source.Next=source; def frozen=copy source; source.Value=43; System.Console.WriteLine(frozen.Next.Value); System.Console.WriteLine(System.Object.ReferenceEquals(frozen,frozen.Next));', '42\nTrue', None),
    ('object-array-sharing', 'class Node {public mutable Value:int=42; public mutable Children:array[Node];} def source=Node(); source.Children=array[source,source]; def frozen=copy source; source.Value=43; System.Console.WriteLine(frozen.Children[0].Value); System.Console.WriteLine(System.Object.ReferenceEquals(frozen,frozen.Children[1]));', '42\nTrue', None),
    ('object-write', 'class Box {public mutable Value:int=42;} def frozen=copy Box(); frozen.Value=43;', None, 'read-only'),
    ('opaque-resource', 'class Handle:System.IDisposable {public Dispose():void {}} def frozen=copy Handle();', None, 'reference-only'),
    ('unsupported-object', 'class Box {public mutable Value:object;} def frozen=copy Box();', None, 'immutable snapshot representation'),
    ('empty-inference', 'def frozen:Nemerle.snapshot_runtime.FrozenArray[int]=copy array[]; System.Console.WriteLine(frozen.Length);', '0', None),
    ('evaluate-once', 'class Source {public static mutable Calls:int=0; public static Values():array[int] {Calls++; array[42]}} def frozen=copy Source.Values(); System.Console.WriteLine(frozen[0]); System.Console.WriteLine(Source.Calls);', '42\n1', None),
    ('copy-state', r'Freeze(values:array[int]):Nemerle.snapshot_runtime.FrozenArray[int] \ State {copy values} System.Console.WriteLine(Freeze(array[42])[0]);', '42', None),
    ('copy-pure-rejected', r'Freeze(values:array[int]):Nemerle.snapshot_runtime.FrozenArray[int] \ {} {copy values}', None, 'State'),
    ('snapshot-read-pure', r'Read(values:Nemerle.snapshot_runtime.FrozenArray[int]):int \ {} {values[0]} System.Console.WriteLine(Read(copy array[42]));', '42', None),
    ('recopy-pure', r'Keep(value:Nemerle.snapshot_runtime.FrozenArray[int]):Nemerle.snapshot_runtime.FrozenArray[int] \ {} {copy value} def original=copy array[42]; System.Console.WriteLine(System.Object.ReferenceEquals(original,Keep(original)));', 'True', None),
    ('scalar-copy-pure', r'Freeze(value:int):int \ {} {copy value} System.Console.WriteLine(Freeze(42));', '42', None),
    ('object-no-type-callback', 'class Box {public mutable Value:int=42; public new GetType():System.Type {throw System.Exception("unexpected source callback");}} def frozen=copy Box(); System.Console.WriteLine(frozen.Value);', '42', None),
    ('object-constructor-once', 'class Box {public static mutable Calls:int=0; public mutable Value:int; public this() {Calls++; Value=42;}} def source=Box(); def frozen=copy source; System.Console.WriteLine(frozen.Value); System.Console.WriteLine(Box.Calls);', '42\n1', None),
    ('object-null', 'class Box {public mutable Value:int;} def source:Box=null; def frozen=copy source; System.Console.WriteLine(frozen==null);', 'True', None),
    ('object-recopy', 'class Box {public mutable Value:int=42;} def frozen=copy Box(); def again=copy frozen; System.Console.WriteLine(System.Object.ReferenceEquals(frozen,again));', 'True', None),
    ('object-effectful-getter', 'class Box {public static mutable Counter:int=0; public Value:int {get {Counter++; Counter}}} def frozen=copy Box();', None, 'State'),
    ('object-subclass-no-slicing', 'class Box {public mutable Value:int=42;} class Child:Box {public mutable Other:int=43;} def source:Box=Child(); def frozen=copy source; System.Console.WriteLine(frozen.Value);System.Console.WriteLine(frozen.GetType().GetField("Other")?.GetValue(frozen));', '42\n43', None),
    ('generic-object', 'class Box[T] {public mutable Value:T; public this(value:T) {Value=value;}} def source:Box[array[int]]=Box(array[42]); def frozen=copy source; source.Value[0]=43; System.Console.WriteLine(frozen.Value[0]);', '42', None),
    ('generic-cycle', 'class Node[T] {public mutable Value:T; public mutable Next:Node[T]; public this(value:T) {Value=value;}} def source:Node[array[int]]=Node(array[42]); source.Next=source; def frozen=copy source; source.Value[0]=43; System.Console.WriteLine(frozen.Next.Value[0]); System.Console.WriteLine(System.Object.ReferenceEquals(frozen,frozen.Next));', '42\nTrue', None),
    ('generic-two-shapes', 'class Box[T] {public mutable Value:T; public this(value:T) {Value=value;}} def first:Box[int]=Box(42); def second:Box[array[int]]=Box(array[43]); def one=copy first; def two=copy second; System.Console.WriteLine(one.Value); System.Console.WriteLine(two.Value[0]);', '42\n43', None),
    ('generic-property', 'class Box[T] {value:T; public this(value:T) {this.value=value;} public Value:T {get {value}}} def source:Box[array[int]]=Box(array[42]); def frozen=copy source; System.Console.WriteLine(frozen.Value[0]);', '42', None),
    ('generic-constraint', 'class Box[T] where T:class {public mutable Value:T; public this(value:T) {Value=value;}} def source:Box[array[int]]=Box(array[42]); def frozen=copy source; System.Console.WriteLine(frozen.Value[0]);', '42', None),
    ('generic-name-collision', 'class Box[_N_SnapshotParameter_0] {public mutable Value:_N_SnapshotParameter_0; public this(value:_N_SnapshotParameter_0) {Value=value;}} def source:Box[int]=Box(42); def frozen=copy source; System.Console.WriteLine(frozen.Value);', '42', None),
    ('generic-mutual-cycle', 'class First[T] {public mutable Value:T; public mutable Next:Second[T]; public this(value:T) {Value=value;}} class Second[T] {public mutable Previous:First[T];} def source:First[array[int]]=First(array[42]); def second:Second[array[int]]=Second(); source.Next=second; second.Previous=source; def frozen=copy source; System.Console.WriteLine(frozen.Next.Previous.Value[0]); System.Console.WriteLine(System.Object.ReferenceEquals(frozen,frozen.Next.Previous));', '42\nTrue', None),
    ('generic-owned-source', 'class Box[T] {public mutable Value:T; public this(value:T) {Value=value;}} Run():void {let source[Owner]:Box[array[int]]=Box(array[42]); def frozen=copy source; source.Value[0]=43; System.Console.WriteLine(frozen.Value[0]);} Run();', '42', None),
    ('object-indexer', 'class Box {values:array[int]; public this(values:array[int]) {this.values=values;} public Item[index:int]:int {get {values[index]} set {values[index]=value;}}} def source=Box(array[42]); def frozen=copy source; source[0]=43; System.Console.WriteLine(frozen[0]);', '42', None),
    ('object-indexer-write', 'class Box {values:array[int]; public this(values:array[int]) {this.values=values;} public Item[index:int]:int {get {values[index]} set {values[index]=value;}}} def frozen=copy Box(array[42]); frozen[0]=43;', None, 'read-only'),
    ('object-property', 'class Box {mutable value:int=42; public Value:int {get {value} set {this.value=value;}}} def source=Box(); def frozen=copy source; source.Value=43; System.Console.WriteLine(frozen.Value);', '42', None),
    ('copy-function', 'copy(value:int):int {value+1} System.Console.WriteLine(copy(41)); System.Console.WriteLine(copy (41));', '42\n42', None),
    ('copy-variable', 'def copy=41; System.Console.WriteLine(copy - 1);', '40', None),
    ('copy-indexer', 'def copy=array[42]; System.Console.WriteLine(copy [0]);', '42', None),
]
for name, source, expected, diagnostic in cases:
    if args.case and name not in args.case:
        continue
    path = work / 'main.n'
    path.write_text(rules + source + '\n')
    compiled = subprocess.run(['dotnet', str(toolchain / 'ncc.exe'), str(path),
                               '-out:' + str(work / 'program.dll'), '-launcher-',
                               '-target-references:' + str(toolchain / 'references'), '-no-color'],
                              capture_output=True, text=True, timeout=120)
    output = compiled.stdout + compiled.stderr
    assert 'internal compiler error' not in output.lower(), (name, output)
    if diagnostic:
        assert compiled.returncode != 0 and diagnostic in output, (name, output)
    else:
        assert compiled.returncode == 0, (name, output)
        run = subprocess.run(['dotnet', str(work / 'program.dll')], capture_output=True, text=True, timeout=30)
        assert run.returncode == 0 and run.stdout.strip() == expected, (name, run.stdout, run.stderr)
    print('PASS:', name, flush=True)
    script = work / 'check.ns'
    script.write_text(rules + source + '\n')
    run = subprocess.run(['dotnet', str(toolchain / 'nscript.exe'), '--cache-dir', str(work / 'cache'), 'run', str(script)],
                         capture_output=True, text=True, timeout=120)
    output = run.stdout + run.stderr
    assert 'internal compiler error' not in output.lower(), (name, 'script', output)
    if diagnostic:
        assert run.returncode != 0 and diagnostic in output, (name, 'script', output)
    else:
        assert run.returncode == 0 and run.stdout.strip() == expected, (name, 'script', output)
    print('PASS:', name, 'as script', flush=True)


library = work / 'snapshot_lib.n'
library.write_text('public class Box {public mutable Value:int=42; public mutable Next:Box;}\n'
                   'public class GenericBox[T] {public mutable Value:T; public mutable Next:GenericBox[T]; public this(value:T) {Value=value;}}\n'
                   'public class GenericChild[T]:GenericBox[T] {public this(value:T) {base(value);}}\n'
                   'public abstract class AbstractParent[T] {protected mutable data:T;public this(value:T) {data=value;}public abstract Value:T {get;}}\n'
                   'public class AbstractChild[T]:AbstractParent[T] {public this(value:T) {base(value);}public override Value:T {get {data}}}\n'
                   'public Values():Nemerle.snapshot_runtime.FrozenArray[int] {copy array[42]}\n'
                   'public FreezeObject() {def value=Box(); value.Next=value; copy value}\n'
                   'public FreezeGeneric() {def value:GenericBox[array[int]]=GenericBox(array[42]); value.Next=value; copy value}\n'
                   'public FreezeInherited() {def value:GenericChild[array[int]]=GenericChild(array[42]); value.Next=value; copy value}\n'
                   'public FreezeAbstract() {def value:AbstractChild[array[int]]=AbstractChild(array[42]);copy value}\n')
compiled = subprocess.run(['dotnet', str(toolchain / 'ncc.exe'), str(library), '-target:library',
                           '-out:' + str(work / 'snapshot_lib.dll'),
                           '-target-references:' + str(toolchain / 'references'), '-no-color'],
                          capture_output=True, text=True, timeout=120)
assert compiled.returncode == 0, compiled.stdout + compiled.stderr
library.rename(work / 'snapshot_lib.source')
source = work / 'main.n'
source.write_text('using snapshot_lib; def values=Values(); System.Console.WriteLine(values[0]);\n'
                  'def original=Box(); original.Next=original; def frozen=copy original; original.Value=43;\n'
                  'System.Console.WriteLine(frozen.Value); System.Console.WriteLine(System.Object.ReferenceEquals(frozen,frozen.Next));\n'
                  'def again=copy FreezeObject(); System.Console.WriteLine(again.Next.Value);\n'
                  'def raw:GenericBox[array[int]]=GenericBox(array[42]); raw.Next=raw; def frozenGeneric=copy raw; raw.Value[0]=43;\n'
                  'System.Console.WriteLine(frozenGeneric.Next.Value[0]); System.Console.WriteLine(System.Object.ReferenceEquals(frozenGeneric,frozenGeneric.Next));\n'
                  'def ready=FreezeGeneric(); System.Console.WriteLine(ready.Next.Value[0]);\n'
                  'def inherited:GenericChild[array[int]]=GenericChild(array[42]); inherited.Next=inherited;\n'
                  'def frozenInherited=copy inherited; inherited.Value[0]=43;\n'
                  'System.Console.WriteLine(frozenInherited.Next.Value[0]);\n'
                  'System.Console.WriteLine(System.Object.ReferenceEquals(frozenInherited,frozenInherited.Next));\n'
                  'def inheritedReady=copy FreezeInherited(); System.Console.WriteLine(inheritedReady.Value[0]);\n'
                  'class ExternalChild[T]:GenericBox[T] {public this(value:T) {base(value);}}\n'
                  'def external:ExternalChild[array[int]]=ExternalChild(array[42]); external.Next=external;\n'
                  'def externalFrozen=copy external; external.Value[0]=43;\n'
                  'System.Console.WriteLine(externalFrozen.Next.Value[0]);\n'
                  'System.Console.WriteLine(System.Object.ReferenceEquals(externalFrozen,externalFrozen.Next));\n'
                  'class ExternalAbstractChild[T]:AbstractParent[T] {public this(value:T) {base(value);}public override Value:T {get {data}}}\n'
                  'def abstractSource:ExternalAbstractChild[array[int]]=ExternalAbstractChild(array[42]);\n'
                  'def abstractFrozen=copy abstractSource; abstractSource.Value[0]=43;\n'
                  'System.Console.WriteLine(abstractFrozen.Value[0]);\n')
compiled = subprocess.run(['dotnet', str(toolchain / 'ncc.exe'), str(source), '-r:' + str(work / 'snapshot_lib.dll'),
                           '-out:' + str(work / 'program.dll'), '-launcher-',
                           '-target-references:' + str(toolchain / 'references'), '-no-color'],
                          capture_output=True, text=True, timeout=120)
assert compiled.returncode == 0, compiled.stdout + compiled.stderr
run = subprocess.run(['dotnet', str(work / 'program.dll')], capture_output=True, text=True, timeout=30)
assert run.returncode == 0 and run.stdout.strip() == '42\n42\nTrue\n42\n42\nTrue\n42\n42\nTrue\n42\n42\nTrue\n42', run.stdout + run.stderr
print('PASS: immutable snapshot types survive separate compilation', flush=True)

csc = None
for line in subprocess.run(['dotnet', '--list-sdks'], capture_output=True, text=True).stdout.splitlines():
    version, root = line.split(' ', 1)
    candidate = pathlib.Path(root.strip('[]')) / version / 'Roslyn' / 'bincore' / 'csc.dll'
    if candidate.exists():
        csc = candidate
assert csc, 'a C# compiler is required to check immutable snapshot interoperability'
for statement, accepted in [('System.Console.WriteLine(values[0]);', True), ('values[0] = 43;', False)]:
    source = work / 'Consumer.cs'
    source.write_text('public static class Consumer { public static void Main() { '
                      'var values = snapshot_lib.Values(); ' + statement + ' } }\n')
    compiled = subprocess.run(['dotnet', str(csc), '-nologo', '-target:exe', '-out:' + str(work / 'Consumer.dll'),
                               *['-r:' + str(reference) for reference in sorted((toolchain / 'references').glob('*.dll'))],
                               '-r:' + str(toolchain / 'Nemerle.dll'), '-r:' + str(work / 'snapshot_lib.dll'), str(source)],
                              capture_output=True, text=True, timeout=120)
    diagnostic = compiled.stdout + compiled.stderr
    assert (compiled.returncode == 0) == accepted, diagnostic
    if accepted:
        shutil.copy2(toolchain / 'ncc.runtimeconfig.json', work / 'Consumer.runtimeconfig.json')
        run = subprocess.run(['dotnet', str(work / 'Consumer.dll')], capture_output=True, text=True, timeout=30)
        assert run.returncode == 0 and run.stdout.strip() == '42', run.stdout + run.stderr
    else:
        assert 'read only' in diagnostic, diagnostic
print('PASS: C# reads snapshots and rejects element writes', flush=True)

for statement, accepted in [('System.Console.WriteLine(value.Next.Value);', True), ('value.Value = 43;', False)]:
    source = work / 'ObjectConsumer.cs'
    source.write_text('public static class Consumer { public static void Main() { '
                      'var value = snapshot_lib.FreezeObject(); ' + statement + ' } }\n')
    compiled = subprocess.run(['dotnet', str(csc), '-nologo', '-target:exe', '-out:' + str(work / 'Consumer.dll'),
                               *['-r:' + str(reference) for reference in sorted((toolchain / 'references').glob('*.dll'))],
                               '-r:' + str(toolchain / 'Nemerle.dll'), '-r:' + str(work / 'snapshot_lib.dll'), str(source)],
                              capture_output=True, text=True, timeout=120)
    diagnostic = compiled.stdout + compiled.stderr
    assert (compiled.returncode == 0) == accepted, diagnostic
    if accepted:
        run = subprocess.run(['dotnet', str(work / 'Consumer.dll')], capture_output=True, text=True, timeout=30)
        assert run.returncode == 0 and run.stdout.strip() == '42', run.stdout + run.stderr
    else:
        assert 'readonly' in diagnostic.lower(), diagnostic
print('PASS: C# reads cyclic object snapshots and rejects field writes', flush=True)

for factory, statement, accepted in [
        ('FreezeGeneric', 'System.Console.WriteLine(value.Next.Value[0]);', True),
        ('FreezeGeneric', 'value.Value[0] = 43;', False),
        ('FreezeAbstract', 'System.Console.WriteLine(value.Value[0]);', True),
        ('FreezeAbstract', 'value.Value[0] = 43;', False)]:
    source = work / 'GenericConsumer.cs'
    source.write_text('public static class Consumer { public static void Main() { '
                      'var value = snapshot_lib.' + factory + '(); ' + statement + ' } }\n')
    compiled = subprocess.run(['dotnet', str(csc), '-nologo', '-target:exe', '-out:' + str(work / 'Consumer.dll'),
                               *['-r:' + str(reference) for reference in sorted((toolchain / 'references').glob('*.dll'))],
                               '-r:' + str(toolchain / 'Nemerle.dll'), '-r:' + str(work / 'snapshot_lib.dll'), str(source)],
                              capture_output=True, text=True, timeout=120)
    diagnostic = compiled.stdout + compiled.stderr
    assert (compiled.returncode == 0) == accepted, diagnostic
    if accepted:
        run = subprocess.run(['dotnet', str(work / 'Consumer.dll')], capture_output=True, text=True, timeout=30)
        assert run.returncode == 0 and run.stdout.strip() == '42', run.stdout + run.stderr
    else:
        assert 'read only' in diagnostic.lower(), diagnostic
print('PASS: C# reads generic/abstract snapshots and rejects nested writes', flush=True)

for statement, accepted in [('System.Console.WriteLine(value.Next.Value[0]);', True), ('value.Value[0] = 43;', False)]:
    source = work / 'InheritedConsumer.cs'
    source.write_text('public static class Consumer { public static void Main() { '
                      'var value = snapshot_lib.FreezeInherited(); ' + statement + ' } }\n')
    compiled = subprocess.run(['dotnet', str(csc), '-nologo', '-target:exe', '-out:' + str(work / 'Consumer.dll'),
                               *['-r:' + str(reference) for reference in sorted((toolchain / 'references').glob('*.dll'))],
                               '-r:' + str(toolchain / 'Nemerle.dll'), '-r:' + str(work / 'snapshot_lib.dll'), str(source)],
                              capture_output=True, text=True, timeout=120)
    diagnostic = compiled.stdout + compiled.stderr
    assert (compiled.returncode == 0) == accepted, diagnostic
    if accepted:
        run = subprocess.run(['dotnet', str(work / 'Consumer.dll')], capture_output=True, text=True, timeout=30)
        assert run.returncode == 0 and run.stdout.strip() == '42', run.stdout + run.stderr
    else:
        assert 'read only' in diagnostic.lower(), diagnostic
print('PASS: C# reads inherited generic snapshots and rejects nested writes', flush=True)

# Generated companion types must be present even when unchanged method bodies
# qualify for IL reuse. Repeating a build also exercises schema cache isolation.
source = work / 'incremental.n'
command = ['dotnet', str(toolchain / 'ncc.exe'), str(source),
           '-out:' + str(work / 'program.dll'), '-launcher-', '-parallel+',
           '-target-references:' + str(toolchain / 'references'),
           '-incremental:' + str(work / 'snapshot-state'), '-no-color']
for value in [42, 42, 43]:
    source.write_text('class Box[T] {public mutable Value:T; public this(value:T) {Value=value;}}\n'
                      'class Parent[T] {public mutable Value:T; public this(value:T) {Value=value;}}\n'
                      'class Child[T]:Parent[Box[T]] {public this(value:T) {base(Box(value));}}\n'
                      'def original:Child[array[int]]=Child(array[' + str(value) + ']);\n'
                      'def frozen=copy original; System.Console.WriteLine(frozen.Value.Value[0]);\n')
    compiled = subprocess.run(command, capture_output=True, text=True, timeout=120)
    assert compiled.returncode == 0, compiled.stdout + compiled.stderr
    run = subprocess.run(['dotnet', str(work / 'program.dll')], capture_output=True, text=True, timeout=30)
    assert run.returncode == 0 and run.stdout.strip() == str(value), run.stdout + run.stderr
print('PASS: generated snapshots survive repeated and edited parallel incremental builds', flush=True)

# No method's IL names the derived companion: runtime subtype lookup discovers
# it. An unchanged cached body must still cause that companion to be emitted.
for value in [42, 42, 43]:
    source.write_text('class Parent {public mutable Value:int;}\n'
                      'class Child:Parent {public this(value:int) {Value=value;}}\n'
                      'def original:Parent=Child(' + str(value) + ');\n'
                      'def frozen=copy original; System.Console.WriteLine(frozen.Value);\n')
    compiled = subprocess.run(command, capture_output=True, text=True, timeout=120)
    assert compiled.returncode == 0, compiled.stdout + compiled.stderr
    run = subprocess.run(['dotnet', str(work / 'program.dll')], capture_output=True, text=True, timeout=30)
    assert run.returncode == 0 and run.stdout.strip() == str(value), run.stdout + run.stderr
print('PASS: discovered subtype snapshots survive repeated and edited parallel incremental builds', flush=True)

# A snapshot first discovered inside lock expands a macro while a worker is
# typing. Shared schema generation must retry on the compiling thread rather
# than converting the compiler's retry signal into a user macro error.
source = work / 'schemas.n'
parts = []
for index in range(8):
    parts.append(f'public class Payload{index} {{public mutable Value:int=42;}}\n'
                 f'public class Reader{index} {{public static Read(value:Payload{index}):int '
                 '{def gate=object();def values=array[value];'
                 'lock(gate) {def frozen=copy values[0];frozen.Value}}}\n')
source.write_text(''.join(parts))
consumer = work / 'schema_consumer.n'
consumer.write_text('using schemas;System.Console.WriteLine(' +
                    '+'.join(f'Reader{i}.Read(Payload{i}())' for i in range(8)) + ');\n')
for mode in ('-parallel+', '-parallel-', '-parallel+'):
    compiled = subprocess.run(['dotnet', str(toolchain / 'ncc.exe'), str(source),
                               '-out:' + str(work / 'schemas.dll'), '-target:library', mode,
                               '-target-references:' + str(toolchain / 'references'), '-no-color'],
                              capture_output=True, text=True, timeout=120)
    assert compiled.returncode == 0, compiled.stdout + compiled.stderr
    compiled = subprocess.run(['dotnet', str(toolchain / 'ncc.exe'), str(consumer),
                               '-out:' + str(work / 'program.dll'), '-launcher-',
                               '-r:' + str(work / 'schemas.dll'),
                               '-target-references:' + str(toolchain / 'references'), '-no-color'],
                              capture_output=True, text=True, timeout=120)
    assert compiled.returncode == 0, compiled.stdout + compiled.stderr
    run = subprocess.run(['dotnet', str(work / 'program.dll')], capture_output=True, text=True, timeout=30)
    assert run.returncode == 0 and run.stdout.strip() == '336', run.stdout + run.stderr
print('PASS: macro-local snapshot schemas retry safely in parallel and serial compilations', flush=True)
