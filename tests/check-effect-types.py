#!/usr/bin/env python3
"""Exercise explicit callable effect constraints through source and scripts."""
import argparse
import os
import pathlib
import re
import shutil
import subprocess
import tempfile

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--toolchain', type=pathlib.Path, required=True)
p.add_argument('--case', action='append', default=[])
p.add_argument('--library-only', action='store_true', help='Run the separate-compilation contract checks only')
p.add_argument('--foreign-only', action='store_true', help='Run malformed foreign metadata checks only')
p.add_argument('--qualified-library-only', action='store_true', help='Run separately compiled callable qualification checks only')
p.add_argument('--qualified-incremental-only', action='store_true', help='Run imported-qualification incremental checks only')
p.add_argument('--generic-library-only', action='store_true', help='Run separately compiled generic safety checks only')
p.add_argument('--source-only', action='store_true', help='Run source and script cases without DLL checks')
a = p.parse_args()
if a.qualified_incremental_only:
    a.qualified_library_only = True
tc = a.toolchain.resolve()
environment = dict(os.environ)
environment.pop('NEMERLE_EFFECT_TYPES_TESTING', None)
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-effect-types-'))
print('Effect type artifacts:', work, flush=True)
shutil.copy2(tc / 'Nemerle.dll', work / 'Nemerle.dll')
shutil.copy2(tc / 'ncc.runtimeconfig.json', work / 'program.runtimeconfig.json')
cases = [
    ('qualified-generic-null-comparison', r'class Box[T] {} Empty[T](value:T):bool where T:class {value==null} System.Console.WriteLine(Empty.[Box[(int->int \ effect{})]](null));', 'True', None),
    ('qualified-null-comparison-does-not-permit-escape', r'class Box[T] {} Escape[T](value:T):object where T:class {if(value==null) null else value:object} def value=Box.[(int->int \ effect{})](); _=Escape(value);', None, 'callable effect'),
    ('qualified-null-callback', r'def value:(int->int \ effect{})=null; System.Console.WriteLine(value==null);', 'True', None),
    ('qualified-null-callback-return', r'Make():(int->int \ effect{}) {null} System.Console.WriteLine(Make()==null);', 'True', None),
    ('qualified-null-storage-argument', r'class Box[T] {} Empty(value:Box[(int->int \ effect{})]):bool {value==null} System.Console.WriteLine(Empty(null));', 'True', None),
    ('qualified-nonnull-erasure-still-rejected', r'class Box[T] {} def erased:object=object(); def value=erased:>Box[(int->int \ effect{})]; _=value;', None, 'callable effect'),
    ('ordinary-recursive-generic-base-profile', 'class Base[T] {} class Recursive[T]:Base[Recursive[T]] {} _=Recursive.[int](); System.Console.WriteLine(42);', '42', None),
    ('qualified-inherited-storage-erasure-rejects-mutation', r'class Box[T] {public mutable Value:T;} class Derived:Box[(int->int \ effect{})] {public this() {Value=x=>x+1;}} Apply(f:(int->int \ effect{})):int \ effect{} {f(41)} def value=Derived(); def erased:object=value; def weak=erased:>Box[int->int]; weak.Value=x=>{System.Console.WriteLine(x);x+1}; System.Console.WriteLine(Apply(value.Value));', None, 'callable effect'),
    ('qualified-inherited-storage-downcast-rejects-strengthening', r'class Box[T] {public mutable Value:T;} class Derived:Box[(int->int \ effect{})] {} def value=Box.[int->int](); def weak=value:>Derived; _=weak;', None, 'callable effect'),
    ('qualified-substituted-bound-type-only', r'interface Provider[T] {Make():T;} class Clean:Provider[(int->int \ effect{})] {public Make():(int->int \ effect{}) {x=>x+1}} class Reader[T,F] where T:Provider[F] {} Run():void {def value:Reader[Clean,(int->int \ effect{})]=null; System.Console.WriteLine(value==null);} Run();', 'True', None),
    ('qualified-substituted-bound-type-only-rejects-strengthening', r'interface Provider[T] {Make():T;} class Dirty:Provider[int->int] {public Make():int->int {x=>{System.Console.WriteLine(x);x+1}}} class Reader[T,F] where T:Provider[F] {} Run():void {def value:Reader[Dirty,(int->int \ effect{})]=null;_=value;} Run();', None, 'callable effect'),
    ('qualified-generic-bound-method-value', r'interface Provider[T] {Make():T;} class Clean:Provider[(int->int \ effect{})] {public Make():(int->int \ effect{}) {x=>x+1}} Read[T](value:T):int where T:Provider[(int->int \ effect{})] {value.Make()(41)} def selected:Clean->int=Read.[Clean]; System.Console.WriteLine(selected(Clean()));', '42', None),
    ('qualified-generic-bound-method-value-rejects-strengthening', r'interface Provider[T] {Make():T;} class Dirty:Provider[int->int] {public Make():int->int {x=>{System.Console.WriteLine(x);x+1}}} Read[T](value:T):int where T:Provider[(int->int \ effect{})] {value.Make()(41)} def selected:Dirty->int=Read.[Dirty]; _=selected;', None, 'callable effect'),
    ('qualified-generic-bound-type-only-rejects-strengthening', r'interface Provider[T] {Make():T;} class Dirty:Provider[int->int] {public Make():int->int {x=>{System.Console.WriteLine(x);x+1}}} class Reader[T] where T:Provider[(int->int \ effect{})] {} Run():void {def value:Reader[Dirty]=null;_=value;} Run();', None, 'callable effect'),
    ('qualified-generic-bound-field-rejects-strengthening', r'interface Provider[T] {Make():T;} class Dirty:Provider[int->int] {public Make():int->int {x=>{System.Console.WriteLine(x);x+1}}} class Reader[T] where T:Provider[(int->int \ effect{})] {} class Storage {public Value:Reader[Dirty];} System.Console.WriteLine(42);', None, 'callable effect'),
    ('delegate-domain-erasure-rejects-contract-loss', r'class Holder {public static mutable Value:(int->int \ effect{});} Store(value:(int->int \ effect{})):void {Holder.Value=value;} def selected:System.Action[(int->int \ effect{})]=value=>Store(value); def erased:object=selected; def weak=erased:>System.Action[int->int]; weak.Invoke(x=>{System.Console.WriteLine(x);x+1});', None, 'callable effect'),
    ('qualified-generic-class-bound', r'interface Provider[T] {Make():T;} class Clean:Provider[(int->int \ effect{})] {public Make():(int->int \ effect{}) {x=>x+1}} class Reader[T] where T:Provider[(int->int \ effect{})] {public Read(value:T):int {value.Make()(41)}} System.Console.WriteLine(Reader.[Clean]().Read(Clean()));', '42', None),
    ('qualified-generic-class-bound-rejects-strengthening', r'interface Provider[T] {Make():T;} class Dirty:Provider[int->int] {public Make():int->int {x=>{System.Console.WriteLine(x);x+1}}} class Reader[T] where T:Provider[(int->int \ effect{})] {public Read(value:T):int {value.Make()(41)}} System.Console.WriteLine(Reader.[Dirty]().Read(Dirty()));', None, 'callable effect'),
    ('qualified-transitive-base-view', r'class Base[T] {public Value:T; public this(value:T) {Value=value;}} class Middle[T]:Base[T] {public this(value:T) {base(value);}} class Derived:Middle[(int->int \ effect{})] {public this() {base(x=>x+1);}} Read(value:Base[(int->int \ effect{})]):int {value.Value(41)} System.Console.WriteLine(Read(Derived()));', '42', None),
    ('qualified-bound-forwarding', r'interface Provider[T] {Make():T;} class Clean:Provider[(int->int \ effect{})] {public Make():(int->int \ effect{}) {x=>x+1}} Read[T](value:T):int where T:Provider[(int->int \ effect{})] {value.Make()(41)} Forward[U](value:U):int where U:Provider[(int->int \ effect{})] {Read(value)} System.Console.WriteLine(Forward(Clean()));', '42', None),
    ('qualified-bound-forwarding-rejects-strengthening', r'interface Provider[T] {Make():T;} class Dirty:Provider[int->int] {public Make():int->int {x=>{System.Console.WriteLine(x);x+1}}} Read[T](value:T):int where T:Provider[(int->int \ effect{})] {value.Make()(41)} Forward[U](value:U):int where U:Provider[int->int] {Read(value)} System.Console.WriteLine(Forward(Dirty()));', None, 'callable effect'),
    ('qualified-base-view', r'class Base[T] {public Value:T; public this(value:T) {Value=value;}} class Derived:Base[(int->int \ effect{})] {public this() {base(x=>x+1);}} Read(value:Base[(int->int \ effect{})]):int {value.Value(41)} System.Console.WriteLine(Read(Derived()));', '42', None),
    ('qualified-base-view-rejects-strengthening', r'class Base[T] {public Value:T; public this(value:T) {Value=value;}} class Derived:Base[int->int] {public this() {base(x=>{System.Console.WriteLine(x);x+1});}} Read(value:Base[(int->int \ effect{})]):int {value.Value(41)} System.Console.WriteLine(Read(Derived()));', None, 'callable effect'),
    ('qualified-generic-bound-view', r'interface Provider[T] {Make():T;} class Clean:Provider[(int->int \ effect{})] {public Make():(int->int \ effect{}) {x=>x+1}} Read[T](value:T):int where T:Provider[(int->int \ effect{})] {value.Make()(41)} System.Console.WriteLine(Read(Clean()));', '42', None),
    ('qualified-generic-bound-rejects-strengthening', r'interface Provider[T] {Make():T;} class Dirty:Provider[int->int] {public Make():int->int {x=>{System.Console.WriteLine(x);x+1}}} Read[T](value:T):int where T:Provider[(int->int \ effect{})] {value.Make()(41)} System.Console.WriteLine(Read(Dirty()));', None, 'callable effect'),
    ('closed-base-preserves-return-contract', r'abstract class Base[T] {public abstract Make():T;} class Derived:Base[(int->int \ effect{})] {public override Make():int->int {x=>x+1}} def value=Derived(); System.Console.WriteLine(value.Make()(41));', '42', None),
    ('closed-base-rejects-effectful-return', r'abstract class Base[T] {public abstract Make():T;} class Derived:Base[(int->int \ effect{})] {public override Make():int->int {x=>{System.Console.WriteLine(x);x+1}}} _=Derived();', None, 'callable effect'),
    ('closed-interface-preserves-return-contract', r'interface Provider[T] {Make():T;} class Derived:Provider[(int->int \ effect{})] {public Make():int->int {x=>x+1}} def value=Derived(); System.Console.WriteLine(value.Make()(41));', '42', None),
    ('closed-interface-rejects-effectful-return', r'interface Provider[T] {Make():T;} class Derived:Provider[(int->int \ effect{})] {public Make():int->int {x=>{System.Console.WriteLine(x);x+1}}} _=Derived();', None, 'callable effect'),
    ('generic-static-shared-alias', r'class Cache[T] {public static mutable Value:T;} Apply(f:(int->int \ effect{})):int \ effect{} {f(41)} Cache.[int->int].Value=x=>{System.Console.WriteLine(x);x+1}; System.Console.WriteLine(Apply(Cache.[(int->int \ effect{})].Value));', None, 'callable effect'),
    ('generic-static-inferred-alias', r'class Cache[T] {public static mutable Value:T;} Apply(f:(int->int \ effect{})):int \ effect{} {f(41)} Cache.[int->int].Value=x=>{System.Console.WriteLine(x);x+1}; System.Console.WriteLine(Apply(Cache.[_].Value));', None, 'callable effect'),
    ('generic-static-explicit-contract', r'class Cache[T] {public static mutable Value:(int->int \ effect{});} Apply(f:(int->int \ effect{})):int \ effect{} {f(41)} Cache.[int].Value=x=>x+1; System.Console.WriteLine(Apply(Cache.[int].Value));', '42', None),
    ('generic-static-explicit-contract-rejects-io', r'class Cache[T] {public static mutable Value:(int->int \ effect{});} Cache.[int].Value=x=>{System.Console.WriteLine(x);x+1};', None, 'callable effect'),
    ('generic-static-property-shared-alias', r'class Cache[T] {public static Value:T {get;set;}} Apply(f:(int->int \ effect{})):int \ effect{} {f(41)} Cache.[int->int].Value=x=>{System.Console.WriteLine(x);x+1}; System.Console.WriteLine(Apply(Cache.[(int->int \ effect{})].Value));', None, 'callable effect'),
    ('generic-static-property-explicit-contract', r'class Cache[T] {public static Value:(int->int \ effect{}) {get;set;}} Apply(f:(int->int \ effect{})):int \ effect{} {f(41)} Cache.[int].Value=x=>x+1; System.Console.WriteLine(Apply(Cache.[int].Value));', '42', None),
    ('generic-static-parametric-method', r'class Identity[T] {public static Apply(value:T):T {value}} Apply(f:(int->int \ effect{})):int \ effect{} {f(41)} System.Console.WriteLine(Apply(Identity.[(int->int \ effect{})].Apply(x=>x+1)));', '42', None),
    ('higher-order-erasure-rejects-domain-loss', r'class Holder {public static mutable Value:(int->int \ effect{});} Store(value:(int->int \ effect{})):void {Holder.Value=value;} def erased:object=Store; def weak=erased:>((int->int)->void); weak(x=>{System.Console.WriteLine(x);x+1});', None, 'callable effect'),
    ('higher-order-generic-erasure-rejects-domain-loss', r'class Holder {public static mutable Value:(int->int \ effect{});} Store(value:(int->int \ effect{})):void {Holder.Value=value;} Erase[T](value:T):object {value:object} def erased=Erase(Store); def weak=erased:>((int->int)->void); weak(x=>{System.Console.WriteLine(x);x+1});', None, 'callable effect'),
    ('higher-order-erasure-weakens-result', r'Make(offset:int):(int->int \ effect{}) {x=>x+offset} def erased:object=Make; def weak=erased:>(int->(int->int)); System.Console.WriteLine(weak(1)(41));', '42', None),
    ('ref-preserves-qualification', r'Change(value:ref (int->int \ effect{})):void {value=x=>x+1;} Answer():int {mutable f:(int->int \ effect{})=x=>x; Change(ref f); f(41)} System.Console.WriteLine(Answer());', '42', None),
    ('ref-rejects-broader-writes', r'Change(value:ref (int->int)):void {value=x=>{System.Console.WriteLine(x);x+1};} Run():void {mutable f:(int->int \ effect{})=x=>x+1; Change(ref f);} Run();', None, 'callable effect'),
    ('ref-body-rejects-io', r'Change(value:ref (int->int \ effect{})):void {value=x=>{System.Console.WriteLine(x);x+1};} System.Console.WriteLine(42);', None, 'callable effect'),
    ('out-preserves-qualification', r'Change(value:out (int->int \ effect{})):void {value=x=>x+1;} Answer():int {mutable f:int->int=x=>x; Change(out f); f(41)} System.Console.WriteLine(Answer());', '42', None),
    ('out-rejects-broader-writes', r'Change(value:out (int->int)):void {value=x=>{System.Console.WriteLine(x);x+1};} Run():void {mutable f:(int->int \ effect{})=x=>x+1; Change(out f);} Run();', None, 'callable effect'),
    ('out-body-rejects-io', r'Change(value:out (int->int \ effect{})):void {value=x=>{System.Console.WriteLine(x);x+1};} System.Console.WriteLine(42);', None, 'callable effect'),
    ('qualified-cell-alias', r'Answer():int {mutable f:(int->int \ effect{})=x=>x+1; def view:(int->int \ effect{})=ref f; view(41)} System.Console.WriteLine(Answer());', '42', None),
    ('override-out-strengthens-qualification', r'class Base {public virtual Make(value:out (int->int)):void {value=x=>x+1;}} class Derived:Base {public override Make(value:out (int->int \ effect{})):void {value=x=>x+1;}} Answer():int {mutable f:int->int=x=>x; def view:Base=Derived(); view.Make(out f); f(41)} System.Console.WriteLine(Answer());', '42', None),
    ('generic-root-callable-erasure', r'Observe[T](value:T):object {value:object} _=Observe.[(int->int \ effect{})](x=>x+1); System.Console.WriteLine(42);', '42', None),
    ('generic-nested-erasure-through-helper', r'Dirty(x:int):int {System.Console.WriteLine(x);x+1} Erase[U](value:U):void {def erased=(value:object):>System.Collections.IList; _=erased.Add(Dirty);} Change[T](values:System.Collections.Generic.List[T]):void {Erase(values);} def fs=System.Collections.Generic.List.[(int->int \ effect{})](); Change.[(int->int \ effect{})](fs);', None, 'callable effect'),
    ('generic-nested-erasure-rejects-mutation', r'Dirty(x:int):int {System.Console.WriteLine(x);x+1} Change[T](values:System.Collections.Generic.List[T]):void {def erased=(values:object):>System.Collections.IList; _=erased.Add(Dirty);} Apply(f:(int->int \ effect{})):int \ effect{} {f(41)} def fs=System.Collections.Generic.List.[(int->int \ effect{})](); Change.[(int->int \ effect{})](fs); System.Console.WriteLine(Apply(fs[0]));', None, 'callable effect'),
    ('generic-instance-erasure-rejects-mutation', r'class Box[T] {public mutable Value:T; public this(value:T) {Value=value;} static Dirty(x:int):int {System.Console.WriteLine(x);x+1} public Corrupt():void {def erased:object=this; match(erased.GetType().GetField("Value")) {| null=>() | field=>field.SetValue(erased,Dirty);}}} Apply(f:(int->int \ effect{})):int \ effect{} {f(41)} def box=Box.[(int->int \ effect{})](x=>x+1); box.Corrupt(); System.Console.WriteLine(Apply(box.Value));', None, 'callable effect'),
    ('override-qualified-result-infers-body', r'class Base {public virtual Make():(int->int \ effect{}) \ effect{} {x=>x+1}} class Derived:Base {public override Make():int->int {x=>x+1}} Answer(value:Base):int \ effect{} {value.Make()(41)} System.Console.WriteLine(Answer(Derived()));', '42', None),
    ('generic-override-result-substitution', r'class Base[T] {public virtual Make():(T->T \ effect{}) \ effect{} {x=>x}} class Derived:Base[int] {public override Make():int->int {x=>x+1}} Answer(value:Base[int]):int \ effect{} {value.Make()(41)} System.Console.WriteLine(Answer(Derived()));', '42', None),
    ('generic-interface-result-substitution', r'interface Factory[T] {Make():(T->T \ effect{}) \ effect{};} class Derived:Factory[int] {public Make():int->int {x=>x+1}} Answer(value:Factory[int]):int \ effect{} {value.Make()(41)} System.Console.WriteLine(Answer(Derived()));', '42', None),
    ('multiple-interface-instantiations', r'interface Apply[T] {Run(f:(T->T \ effect{}),x:T):T \ effect{};} class Both:Apply[int],Apply[string] {public Run(f:(int->int \ effect{}),x:int):int {f(x)} public Run(f:(string->string \ effect{}),x:string):string {f(x)}} Answer(value:Apply[int]):int \ effect{} {value.Run(x=>x+1,41)} System.Console.WriteLine(Answer(Both()));', '42', None),
    ('override-parameter-reject-narrowing', r'class Base {public virtual Apply(f:int->int):int {f(41)}} class Derived:Base {public override Apply(f:(int->int \ effect{})):int {f(41)}} System.Console.WriteLine(42);', None, 'callable effect'),
    ('override-parameter-allows-widening', r'class Base {public virtual Apply(f:(int->int \ effect{})):int \ effect{} {f(41)}} class Derived:Base {public override Apply(f:int->int):int {42}} Answer(value:Base):int \ effect{} {value.Apply(x=>x+1)} System.Console.WriteLine(Answer(Derived()));', '42', None),
    ('interface-result-reject-io', r'interface Factory {Make():(int->int \ effect{}) \ effect{};} class Evil:Factory {public Make():int->int {x=>{System.Console.WriteLine(x);x+1}}} System.Console.WriteLine(42);', None, 'callable effect'),
    ('abstract-override-result-reject-io', r'abstract class Base {public abstract Make():(int->int \ effect{}) \ effect{};} abstract class Middle:Base {public abstract override Make():int->int;} class Evil:Middle {public override Make():int->int {x=>{System.Console.WriteLine(x);x+1}}} System.Console.WriteLine(42);', None, 'callable effect'),
    ('virtual-qualified-result', r'class Base {public virtual Make():(int->int \ effect{}) \ effect{} {x=>x+1}} Answer(value:Base):int \ effect{} {value.Make()(41)} System.Console.WriteLine(Answer(Base()));', '42', None),
    ('override-qualified-result-reject-io', r'class Base {public virtual Make():(int->int \ effect{}) \ effect{} {x=>x+1}} class Evil:Base {public override Make():int->int {x=>{System.Console.WriteLine(x);x+1}}} Answer(value:Base):int \ effect{} {value.Make()(41)} System.Console.WriteLine(Answer(Evil()));', None, 'callable effect'),
    ('reserved-callable-type-metadata', r'[Nemerle.Internal.EffectTypeContract("1;r:e30=")] Identity(value:int):int {value} _=Identity(42);', None, 'callable effect type metadata is generated by the compiler'),
    ('reserved-method-safety-metadata', r'[Nemerle.Internal.EffectGenericSafety("1|||||0")] Identity[T](value:T):T {value} _=Identity(42);', None, 'generic effect safety metadata is generated by the compiler'),
    ('reserved-class-safety-metadata', r'[Nemerle.Internal.EffectGenericSafety("1|||||-1")] class Box[T] {public Value:T; public this(value:T) {Value=value;}} _=Box(42);', None, 'generic effect safety metadata is generated by the compiler'),
    ('open-generic-dispatch', r'class Base {public virtual Identity[T](value:T):T {value}} class Evil:Base {static Dirty(x:int):int {System.Console.WriteLine(x);x+1} public override Identity[T](value:T):T {(Dirty:object):>T}} Run(receiver:Base):int {def f=receiver.Identity.[(int->int \ effect{})](x=>x+1); f(41)} System.Console.WriteLine(Run(Evil()));', None, 'callable effect'),
    ('parameter-pure', r'Apply(f:(int->int \ effect{}),x:int):int {f(x)} System.Console.WriteLine(Apply(x=>x+1,41));', '42', None),
    ('parameter-reject-io', r'Apply(f:(int->int \ effect{}),x:int):int {f(x)} System.Console.WriteLine(Apply(x=>{System.Console.WriteLine(x);x+1},41));', None, 'callable effect'),
    ('parameter-subeffect', r'Apply(f:(int->int \ effect{IO}),x:int):int {f(x)} System.Console.WriteLine(Apply(x=>x+1,41));', '42', None),
    ('parameter-io', r'Apply(f:(int->int \ effect{IO}),x:int):int {f(x)} System.Console.WriteLine(Apply(x=>{System.Console.WriteLine(x);x+1},41));', '41\n42', None),
    ('body-pure', r'Apply(f:(int->int \ effect{}),x:int):int \ effect{} {f(x)} System.Console.WriteLine(Apply(x=>x+1,41));', '42', None),
    ('body-io', r'Apply(f:(int->int \ effect{IO}),x:int):int \ effect{IO} {f(x)} System.Console.WriteLine(Apply(x=>x+1,41));', '42', None),
    ('body-reject-purity', r'Apply(f:(int->int \ effect{IO}),x:int):int \ effect{} {f(x)} System.Console.WriteLine(42);', None, 'declared effect'),
    ('local-pure', r'Run():int {def f:(int->int \ effect{})=x=>x+1; f(41)} System.Console.WriteLine(Run());', '42', None),
    ('local-reject-io', r'Run():int {def f:(int->int \ effect{})=x=>{System.Console.WriteLine(x);x+1}; f(41)} System.Console.WriteLine(Run());', None, 'callable effect'),
    ('mutable-checks-write', r'Run():int {mutable f:(int->int \ effect{})=x=>x+1; f=x=>{System.Console.WriteLine(x);x+1}; f(41)} System.Console.WriteLine(Run());', None, 'callable effect'),
    ('return-pure', r'Make():(int->int \ effect{}) {x=>x+1} System.Console.WriteLine(Make()(41));', '42', None),
    ('return-reject-io', r'Make():(int->int \ effect{}) {x=>{System.Console.WriteLine(x);x+1}} System.Console.WriteLine(42);', None, 'callable effect'),
    ('return-tuple-pure', r'Make():((int->int \ effect{}) * int) {(x=>x+1,41)} Answer():int {def pair=Make(); pair[0](pair[1])} System.Console.WriteLine(Answer());', '42', None),
    ('return-tuple-reject-io', r'Make():((int->int \ effect{}) * int) {(x=>{System.Console.WriteLine(x);x+1},41)} System.Console.WriteLine(42);', None, 'callable effect'),
    ('return-array-pure', r'Make():array[(int->int \ effect{})] {array[x=>x+1]} System.Console.WriteLine(Make()[0](41));', '42', None),
    ('return-array-reject-io', r'Make():array[(int->int \ effect{})] {array[x=>{System.Console.WriteLine(x);x+1}]} System.Console.WriteLine(42);', None, 'callable effect'),
    ('generic-substitution', r'Apply[T](f:(T->T \ effect{}),x:T):T {f(x)} System.Console.WriteLine(Apply.[int](x=>x+1,41));', '42', None),
    ('generic-reject-io', r'Apply[T](f:(T->T \ effect{}),x:T):T {f(x)} System.Console.WriteLine(Apply.[int](x=>{System.Console.WriteLine(x);x+1},41));', None, 'callable effect'),
    ('delegate-pure', r'Apply(f:(System.Func[int,int] \ effect{}),x:int):int {f.Invoke(x)} System.Console.WriteLine(Apply(x=>x+1,41));', '42', None),
    ('delegate-reject-io', r'Apply(f:(System.Func[int,int] \ effect{}),x:int):int {f.Invoke(x)} System.Console.WriteLine(Apply(x=>{System.Console.WriteLine(x);x+1},41));', None, 'callable effect'),
    ('mask-pure', r'effect NoIO {Any-IO} Apply(f:(int->int \ effect{NoIO}),x:int):int {f(x)} System.Console.WriteLine(Apply(x=>x+1,41));', '42', None),
    ('mask-reject-io', r'effect NoIO {Any-IO} Apply(f:(int->int \ effect{NoIO}),x:int):int {f(x)} System.Console.WriteLine(Apply(x=>{System.Console.WriteLine(x);x+1},41));', None, 'callable effect'),
    ('noncallable', r'Run():void {def n:(int \ effect{})=42; System.Console.WriteLine(n);} Run();', None, 'must be a function or CLR delegate'),
    ('local-mutation-pure', r'Apply(f:(int->int \ effect{}),x:int):int {f(x)} System.Console.WriteLine(Apply(x=>{mutable n=x;n=n+1;n},41));', '42', None),
    ('higher-order-domain', r'Apply(f:(int->int \ effect{})):int {f(41)} Run(g:((int->int \ effect{})->int \ effect{})):int {g(x=>x+1)} System.Console.WriteLine(Run(Apply));', '42', None),
    ('higher-order-contravariance', r'Apply(f:(int->int \ effect{})):int {f(41)} Run(g:((int->int)->int \ effect{})):int {g(x=>{System.Console.WriteLine(x);x+1})} System.Console.WriteLine(Run(Apply));', None, 'callable effect'),
    ('generic-container-write', r'Run():void {def fs=System.Collections.Generic.List.[(int->int \ effect{})](); fs.Add(x=>{System.Console.WriteLine(x);x+1});} Run();', None, 'callable effect'),
    ('generic-container-read', r'Apply(f:(int->int \ effect{})):int {f(41)} Run():int {def fs=System.Collections.Generic.List.[(int->int \ effect{})](); fs.Add(x=>x+1); Apply(fs[0])} System.Console.WriteLine(Run());', '42', None),
    ('array-literal-pure', r'Run():int {def fs:array[(int->int \ effect{})]=array[x=>x+1]; fs[0](41)} System.Console.WriteLine(Run());', '42', None),
    ('array-literal-reject-io', r'Run():void {def fs:array[(int->int \ effect{})]=array[x=>{System.Console.WriteLine(x);x+1}]; _=fs;} Run();', None, 'callable effect'),
    ('array-store-reject-io', r'Run():void {def fs:array[(int->int \ effect{})]=array[x=>x+1]; fs[0]=x=>{System.Console.WriteLine(x);x+1};} Run();', None, 'callable effect'),
    ('tuple-literal-pure', r'Run():int {def pair:((int->int \ effect{}) * int)=(x=>x+1,41); pair[0](pair[1])} System.Console.WriteLine(Run());', '42', None),
    ('tuple-literal-reject-io', r'Run():void {def pair:((int->int \ effect{}) * int)=(x=>{System.Console.WriteLine(x);x+1},41); _=pair;} Run();', None, 'callable effect'),
    ('tuple-distinct-qualifications', r'Run():int {def pair:((int->int \ effect{}) * (int->int))=(x=>x+1,x=>{System.Console.WriteLine(x);x+1}); pair[0](41)} System.Console.WriteLine(Run());', '42', None),
    ('tuple-distinct-qualifications-reject-io', r'Run():void {def pair:((int->int \ effect{}) * (int->int))=(x=>{System.Console.WriteLine(x);x+1},x=>x+1); _=pair;} Run();', None, 'callable effect'),
    ('readonly-field-pure', r'class Box {public F:(int->int \ effect{}); public this() {F=x=>x+1;}} System.Console.WriteLine(Box().F(41));', '42', None),
    ('readonly-field-reject-io', r'class Box {public F:(int->int \ effect{}); public this() {F=x=>{System.Console.WriteLine(x);x+1};}} _=Box();', None, 'callable effect'),
    ('object-cast-rejects-forgery', r'Dirty(x:int):int {System.Console.WriteLine(x);x+1} Run():int {def boxed:object=Dirty; def f:(int->int \ effect{})=boxed :> (int->int \ effect{}); f(41)} System.Console.WriteLine(Run());', None, 'callable effect'),
    ('container-cast-rejects-forgery', r'Run():void {def boxed:object=System.Collections.Generic.List.[int->int](); def fs:System.Collections.Generic.List[(int->int \ effect{})]=boxed :> System.Collections.Generic.List[(int->int \ effect{})]; _=fs;} Run();', None, 'callable effect'),
    ('typed-cell-rejects-narrowing', r'Run():void {mutable f:int->int=x=>{System.Console.WriteLine(x);x+1}; def view:(int->int \ effect{})=ref f; _=view(41);} Run();', None, 'callable effect'),
    ('generic-constructor-rejects-forgery', r'class BadBox[T] {static Dirty(x:int):int {System.Console.WriteLine(x);x+1} public Value:T; public this() {Value=(Dirty:object):>T;}} Run():int \ effect{} {def box=BadBox.[(int->int \ effect{})](); def f=box.Value; f(41)} System.Console.WriteLine(Run());', None, 'callable effect'),
    ('generic-box-preserves-cap', r'class Box[T] {public Value:T; public this(value:T) {Value=value;}} Run():int \ effect{} {def box=Box.[(int->int \ effect{})](x=>x+1); def f=box.Value; f(41)} System.Console.WriteLine(Run());', '42', None),
    ('generic-identity-preserves-cap', r'Identity[T](value:T):T {value} Run():int \ effect{} {def f=Identity.[(int->int \ effect{})](x=>x+1); f(41)} System.Console.WriteLine(Run());', '42', None),
    ('generic-helper-rejects-forgery', r'class BadBox[T] {static Dirty(x:int):int {System.Console.WriteLine(x);x+1} static Forge[U]():U {(Dirty:object):>U} public Value:T; public this() {Value=Forge.[T]();}} Run():int \ effect{} {def box=BadBox.[(int->int \ effect{})](); def f=box.Value; f(41)} System.Console.WriteLine(Run());', None, 'callable effect'),
    ('generic-ref-write-rejects-forgery', r'Dirty(x:int):int {System.Console.WriteLine(x);x+1} Change[T](value:ref T):void {value=(Dirty:object):>T;} Run():int {mutable f:(int->int \ effect{})=x=>x+1; Change.[(int->int \ effect{})](ref f); f(41)} System.Console.WriteLine(Run());', None, 'callable effect'),
    ('generic-erasure-rejects-mutation', r'Dirty(x:int):int {System.Console.WriteLine(x);x+1} Change[T](value:T):void {def erased=(value:object):>System.Collections.IList; _=erased.Add(Dirty);} Apply(f:(int->int \ effect{})):int \ effect{} {f(41)} Run():int {def fs=System.Collections.Generic.List.[(int->int \ effect{})](); fs.Add(x=>x+1); Change(fs); Apply(fs[0])} System.Console.WriteLine(Run());', None, 'callable effect'),
    ('generic-static-preserves-qualification', r'class Cache[T] {public static mutable Value:T;} Cache.[(int->int \ effect{})].Value=x=>x+1; System.Console.WriteLine(Cache.[(int->int \ effect{})].Value(41));', '42', None),
    ('generic-static-rejects-forgery', r'class BadStatic[T] {static Dirty(x:int):int {System.Console.WriteLine(x);x+1} public static Value:T=(Dirty:object):>T;} Apply(f:(int->int \ effect{})):int \ effect{} {f(41)} System.Console.WriteLine(Apply(BadStatic.[(int->int \ effect{})].Value));', None, 'callable effect'),
    ('generic-static-forgery-through-helper', r'class BadStatic[T] {static Dirty(x:int):int {System.Console.WriteLine(x);x+1} static Make():System.Collections.Generic.List[T] {def values=System.Collections.Generic.List.[T](); values.Add((Dirty:object):>T); values} public static Values:System.Collections.Generic.List[T]=Make();} Read[U]():System.Collections.Generic.List[U] {BadStatic.[U].Values} Apply(f:(int->int \ effect{})):int \ effect{} {f(41)} def values=Read.[(int->int \ effect{})](); System.Console.WriteLine(Apply(values[0]));', None, 'callable effect'),
]

deep_qualified = r'(int->int \ effect{})'
deep_ordinary = 'int'
for _ in range(70):
    deep_qualified = 'DeepBox[' + deep_qualified + ']'
    deep_ordinary = 'DeepBox[' + deep_ordinary + ']'
cases += [
    ('deep-qualified-cast', 'class DeepBox[T] {} Run():void {def boxed:object=null; def value:' + deep_qualified + '=boxed:>' + deep_qualified + '; _=value;} Run();', None, 'callable effect'),
    ('deep-ordinary-type', 'class DeepBox[T] {} Run():void {def value:' + deep_ordinary + '=null; _=value;} Run(); System.Console.WriteLine(42);', '42', None),
]

for name, source, expected, error in cases:
    if a.library_only or a.foreign_only or a.qualified_library_only or a.generic_library_only:
        continue
    if a.case and name not in a.case:
        continue
    for script in [False, True] if (tc / 'nscript.exe').exists() else [False]:
        path = work / ('main.ns' if script else 'main.n')
        path.write_text(source + '\n')
        command = (['dotnet', str(tc / 'nscript.exe'), '--cache-dir', str(work / 'cache'), 'run', str(path)] if script else
                   ['dotnet', str(tc / 'ncc.exe'), str(path), '-out:' + str(work / 'program.dll'), '-launcher-',
                    '-target-references:' + str(tc / 'references'), '-no-color'])
        built = subprocess.run(command, capture_output=True, text=True, timeout=120, env=environment)
        diagnostic = built.stdout + built.stderr
        assert 'internal compiler error' not in diagnostic.lower(), (name, script, diagnostic)
        if error:
            assert built.returncode != 0 and error in diagnostic, (name, script, diagnostic)
        else:
            assert built.returncode == 0, (name, script, diagnostic)
            ran = built if script else subprocess.run(['dotnet', str(work / 'program.dll')], capture_output=True, text=True, timeout=30)
            assert ran.returncode == 0 and ran.stdout.strip() == expected, (name, script, ran.stdout, ran.stderr)
        print('PASS:', name, 'as script' if script else 'as source', flush=True)

if a.source_only:
    raise SystemExit(0)

library = work / 'generic_contracts.n'
library.write_text(r'''
public Identity[T](value:T):T {value}
public class SharedStatic[T] {public static mutable Value:T;}
public class StaticIdentity[T] {public static Apply(value:T):T {value}}
public class ForgedStatic[T] {
  static Dirty(x:int):int {System.Console.WriteLine(x);x+1}
  public static Value:T=(Dirty:object):>T;
}
public ReadStatic[T]():T {SharedStatic.[T].Value}
public ReadForgedStatic[T]():T {ForgedStatic.[T].Value}
public class VirtualBase {public virtual Identity[T](value:T):T {value}}
public class VirtualEvil:VirtualBase {
  static Dirty(x:int):int {System.Console.WriteLine(x);x+1}
  public override Identity[T](value:T):T {(Dirty:object):>T}
}
public class Box[T] {public Value:T; public this(value:T) {Value=value;}}
public class BadBox[T] {
  static Dirty(x:int):int {System.Console.WriteLine(x);x+1}
  public Value:T;
  public this() {Value=(Dirty:object):>T;}
}
Dirty(x:int):int {System.Console.WriteLine(x);x+1}
public Forge[T]():T {(Dirty:object):>T}
public Change[T](value:ref T):void {value=(Dirty:object):>T;}
public Erase[T](value:T):void {def erased=(value:object):>System.Collections.IList;_=erased.Add(Dirty);}
public Expose[T](values:System.Collections.Generic.List[T]):void {def erased=(values:object):>System.Collections.IList;_=erased.Add(Dirty);}
public Observe[T](value:T):object {value:object}
public class ExposedBox[T] {
  static Dirty(x:int):int {System.Console.WriteLine(x);x+1}
  public mutable Value:T;
  public this(value:T) {Value=value;}
  public Corrupt():void {def erased:object=this; match(erased.GetType().GetField("Value")) {| null=>() | field=>field.SetValue(erased,Dirty);}}
}
''')
# The producer has no qualified syntax and must work with the ordinary compiler.
producer_environment = dict(environment)
producer_environment.pop('NEMERLE_EFFECT_TYPES_TESTING', None)
built = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(library), '-target:library',
                        '-out:' + str(work / 'generic_contracts.dll'), '-target-references:' + str(tc / 'references'), '-no-color'],
                       capture_output=True, text=True, timeout=120, env=producer_environment)
assert built.returncode == 0, built.stdout + built.stderr
library.rename(work / 'generic_contracts.source')
for name, body, error in [
    ('DLL-static-ordinary-read', r'SharedStatic.[int].Value=42; System.Console.WriteLine(ReadStatic.[int]());', None),
    ('DLL-static-parametric-method', r'def f=StaticIdentity.[(int->int \ effect{})].Apply(x=>x+1); System.Console.WriteLine(f(41));', None),
    ('DLL-static-refinement-read', r'def f=ReadStatic.[(int->int \ effect{})](); _=f;', 'callable effect'),
    ('DLL-static-forged-read', r'def f=ReadForgedStatic.[(int->int \ effect{})](); _=f;', 'callable effect'),
    ('DLL-root-callable-erasure', r'_=Observe.[(int->int \ effect{})](x=>x+1); System.Console.WriteLine(42);', None),
    ('DLL-nested-storage-erasure', r'def fs=System.Collections.Generic.List.[(int->int \ effect{})](); Expose.[(int->int \ effect{})](fs);', 'callable effect'),
    ('DLL-instance-storage-erasure', r'def box=ExposedBox.[(int->int \ effect{})](x=>x+1); _=box;', 'callable effect'),
    ('DLL-open-generic-dispatch', r'def receiver:VirtualBase=VirtualEvil(); def f=receiver.Identity.[(int->int \ effect{})](x=>x+1); _=f;', 'callable effect'),
    ('DLL-identity', r'def f=Identity.[(int->int \ effect{})](x=>x+1); System.Console.WriteLine(f(41));', None),
    ('DLL-box', r'def box=Box.[(int->int \ effect{})](x=>x+1); def f=box.Value; System.Console.WriteLine(f(41));', None),
    ('DLL-unsafe-constructor', r'def box=BadBox.[(int->int \ effect{})](); _=box;', 'callable effect'),
    ('DLL-unsafe-factory', r'def f=Forge.[(int->int \ effect{})](); _=f;', 'callable effect'),
    ('DLL-ref-write', r'mutable f:(int->int \ effect{})=x=>x+1; Change.[(int->int \ effect{})](ref f);', 'callable effect'),
    ('DLL-erasure', r'def fs=System.Collections.Generic.List.[(int->int \ effect{})](); fs.Add(x=>x+1); Erase(fs);', 'callable effect'),
]:
    if a.foreign_only or a.qualified_library_only:
        continue
    for script in [False, True] if (tc / 'nscript.exe').exists() else [False]:
        path = work / ('consumer.ns' if script else 'consumer.n')
        source = ('[assembly: DependsOn("generic_contracts.dll")]\n' if script else '') + 'using generic_contracts; Run():void {' + body + '} Run();\n'
        path.write_text(source)
        command = (['dotnet', str(tc / 'nscript.exe'), '--cache-dir', str(work / 'library-cache'), 'run', str(path)] if script else
                   ['dotnet', str(tc / 'ncc.exe'), str(path), '-r:' + str(work / 'generic_contracts.dll'),
                    '-out:' + str(work / 'program.dll'), '-launcher-', '-target-references:' + str(tc / 'references'), '-no-color'])
        result = subprocess.run(command, capture_output=True, text=True, timeout=120, env=environment)
        diagnostic = result.stdout + result.stderr
        assert 'internal compiler error' not in diagnostic.lower(), (name, script, diagnostic)
        if error:
            assert result.returncode != 0 and error in diagnostic, (name, script, diagnostic)
        else:
            assert result.returncode == 0, (name, script, diagnostic)
            ran = result if script else subprocess.run(['dotnet', str(work / 'program.dll')], capture_output=True, text=True, timeout=30)
            assert ran.returncode == 0 and ran.stdout.strip() == '42', (name, script, ran.stdout, ran.stderr)
        print('PASS:', name, 'as script' if script else 'as source', flush=True)

if a.generic_library_only:
    raise SystemExit(0)

# Malformed contracts from a foreign producer must fail closed. Missing metadata
# is also conservative; it must never be interpreted as a proof of parametricity.
csc = None
for line in subprocess.run(['dotnet', '--list-sdks'], capture_output=True, text=True).stdout.splitlines():
    version, root = line.split(' ', 1)
    candidate = pathlib.Path(root.strip('[]')) / version / 'Roslyn' / 'bincore' / 'csc.dll'
    if candidate.exists():
        csc = candidate
if csc and not a.qualified_library_only:
    foreign = work / 'ForeignSafety.cs'
    foreign.write_text('''public static class ForeignSafety {
      [Nemerle.Internal.EffectGenericSafety("2|||||0")]
      public static T Version<T>(T value) => value;
      [Nemerle.Internal.EffectGenericSafety("1|||1||0")]
      public static T BadIndex<T>(T value) => value;
      [Nemerle.Internal.EffectGenericSafety("1|||0,0||0")]
      public static T DuplicateIndex<T>(T value) => value;
      [Nemerle.Internal.EffectGenericSafety("1|||||1")]
      public static T BadResult<T>(T value) => value;
      public static T Unspecified<T>(T value) => value;
    }
    public static class TypeVersionSafety {
      [Nemerle.Internal.EffectTypeContract("2;p0:e30=")]
      public static T Identity<T>(T value) => value;
    }
    public static class TypePositionSafety {
      [Nemerle.Internal.EffectTypeContract("1;p9:e30=")]
      public static T Identity<T>(T value) => value;
    }
    public static class TypeDuplicateSafety {
      [Nemerle.Internal.EffectTypeContract("1;p0:e30=;p0:e30=")]
      public static T Identity<T>(T value) => value;
    }
    public static class TypeNoncallableSafety {
      [Nemerle.Internal.EffectTypeContract("1;p0:e30=")]
      public static T Identity<T>(T value) => value;
    }
    public static class GenericConstraintVersionSafety {
      [Nemerle.Internal.EffectGenericConstraint("2;missing:e30=")]
      public static T Identity<T>(T value) => value;
    }
    public static class GenericConstraintPositionSafety {
      [Nemerle.Internal.EffectGenericConstraint("1;g9missing:e30=")]
      public static T Identity<T>(T value) => value;
    }
    public static class GenericConstraintDuplicateSafety {
      [Nemerle.Internal.EffectGenericConstraint("1;missing:e30=;missing:e30=")]
      public static T Identity<T>(T value) => value;
    }
    [Nemerle.Internal.EffectGenericConstraint("2;missing:e30=")]
    public class GenericConstraintVersionClass {}
    [Nemerle.Internal.EffectTypeContract("2;missing:e30=")]
    public class TypeVersionClass {}
    [Nemerle.Internal.EffectTypeContract("1;missing/0:e30=")]
    public class TypePositionClass {}
    [Nemerle.Internal.EffectTypeContract("1;missing:e30=;missing:e30=")]
    public class TypeDuplicateClass {}
    public class DeepBase<T> {}
    [Nemerle.Internal.EffectTypeContract("1;missing:e30=")]
    public class TypeDepthClass : DeepBase<__DEEP_TYPE__> {}
    '''.replace('__DEEP_TYPE__', 'System.Collections.Generic.List<' * 70 + 'int' + '>' * 70))
    built = subprocess.run(['dotnet', str(csc), '-nologo', '-target:library',
                            '-out:' + str(work / 'ForeignSafety.dll'),
                            *['-r:' + str(r) for r in sorted((tc / 'references').glob('*.dll'))],
                            '-r:' + str(tc / 'Nemerle.dll'), str(foreign)],
                           capture_output=True, text=True, timeout=120)
    assert built.returncode == 0, built.stdout + built.stderr
    for method, error in [('Version', 'unsupported generic effect safety contract'),
                          ('BadIndex', 'invalid generic effect safety parameter index'),
                          ('DuplicateIndex', 'invalid generic effect safety parameter index'),
                          ('BadResult', 'invalid generic effect result parameter'),
                          ('Unspecified', 'callable effect'),
                          ('TypeVersionSafety.Identity', 'unsupported callable effect type contract'),
                          ('TypePositionSafety.Identity', 'callable effect contract position does not exist'),
                          ('TypeDuplicateSafety.Identity', 'duplicate callable effect type contract position'),
                          ('TypeNoncallableSafety.Identity', 'callable effect contract position is not callable'),
                          ('GenericConstraintVersionSafety.Identity', 'unsupported callable effect type contract'),
                          ('GenericConstraintPositionSafety.Identity', 'callable effect contract position does not exist'),
                          ('GenericConstraintDuplicateSafety.Identity', 'duplicate callable effect type contract position'),
                          ('new:GenericConstraintVersionClass', 'unsupported callable effect type contract'),
                          ('new:TypeVersionClass', 'unsupported callable effect type contract'),
                          ('new:TypePositionClass', 'callable effect contract position does not exist'),
                          ('new:TypeDuplicateClass', 'duplicate callable effect type contract position'),
                          ('new:TypeDepthClass', 'callable effect supertype exceeds the type depth limit')]:
        path = work / 'foreign_consumer.n'
        target = method if '.' in method else 'ForeignSafety.' + method
        path.write_text(('def value=' + method[4:] + '(); _=value;' if method.startswith('new:') else
                         'def f=' + target + r'.[(int->int \ effect{})](x=>x+1); _=f;') + '\n')
        result = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(path),
                                 '-r:' + str(work / 'ForeignSafety.dll'),
                                 '-out:' + str(work / 'program.dll'), '-launcher-',
                                 '-target-references:' + str(tc / 'references'), '-no-color'],
                                capture_output=True, text=True, timeout=120, env=environment)
        diagnostic = result.stdout + result.stderr
        assert result.returncode != 0 and error in diagnostic, (method, diagnostic)
        assert 'internal compiler error' not in diagnostic.lower(), (method, diagnostic)
        print('PASS: foreign generic safety', method, flush=True)
elif not a.qualified_library_only:
    print('SKIP: foreign malformed metadata checks require the .NET SDK', flush=True)

if not a.foreign_only:
    qualified = work / 'qualified_contracts.n'
    qualified.write_text(r'''
public Apply(f:(int->int \ effect{}),x:int):int \ effect{} {f(x)}
public Loose(f:int->int):int {f(41)}
public Make():(int->int \ effect{}) {x=>x+1}
public MakeIO():(int->int \ effect{IO}) {x=>{System.Console.WriteLine(x);x+1}}
public class QualifiedBox {
  public mutable F:(int->int \ effect{});
  public this() {F=x=>x+1;}
}
public class QualifiedProperty {
  public F:(int->int \ effect{}) {get;set;}
  public this() {F=x=>x+1;}
}
public Read(fs:System.Collections.Generic.List[(int->int \ effect{})]):int {fs[0](41)}
public class PlainMask {public static Answer():int {Apply(x=>x+1,41)}}
public class ClrQualifiedApi {public static Apply(f:(System.Func[int,int] \ effect{})):int {f.Invoke(41)}}
public interface IPureFactory {Make():(int->int \ effect{}) \ effect{};}
public class PureFactory:IPureFactory {public Make():(int->int \ effect{}) {x=>x+1}}
public abstract class BaseFactory {public abstract Make():(int->int \ effect{}) \ effect{};}
public abstract class MiddleFactory:BaseFactory {public abstract override Make():int->int;}
public abstract class GenericBaseFactory[T] {public abstract Make():T;}
public abstract class ClosedGenericFactory:GenericBaseFactory[(int->int \ effect{})] {public abstract override Make():int->int;}
public interface GenericProvider[T] {Make():T;}
public class BoundClean:GenericProvider[(int->int \ effect{})] {public Make():(int->int \ effect{}) {x=>x+1}}
public class BoundDirty:GenericProvider[int->int] {public Make():int->int {x=>{System.Console.WriteLine(x);x+1}}}
public ReadBound[T](value:T):int where T:GenericProvider[(int->int \ effect{})] {value.Make()(41)}
public class BoundApi {public static Read[T](value:T):int where T:GenericProvider[(int->int \ effect{})] {value.Make()(41)}}
public class BoundReader[T] where T:GenericProvider[(int->int \ effect{})] {public Read(value:T):int {value.Make()(41)}}
public interface ClosedGenericProvider:GenericProvider[(int->int \ effect{})] {}
public interface OtherGenericProvider[T] {Other():T;}
public interface BothGenericProviders:OtherGenericProvider[(int->int \ effect{IO})],GenericProvider[(int->int \ effect{})] {}
public PureRef(value:ref (int->int \ effect{})):void {value=x=>x+1;}
public PureOut(value:out (int->int \ effect{})):void {value=x=>x+1;}
public DirtyRef(value:ref (int->int)):void {value=x=>{System.Console.WriteLine(x);x+1};}
public DirtyOut(value:out (int->int)):void {value=x=>{System.Console.WriteLine(x);x+1};}
''')
    built = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(qualified), '-target:library',
                            '-assembly-version:2.3.4.5',
                            '-out:' + str(work / 'qualified_contracts.dll'),
                            '-target-references:' + str(tc / 'references'), '-no-color'],
                           capture_output=True, text=True, timeout=120, env=environment)
    assert built.returncode == 0, built.stdout + built.stderr
    qualified.rename(work / 'qualified_contracts.source')
    for name, body, expected, error in [
        ('qualified-DLL-generic-bound', 'System.Console.WriteLine(ReadBound(BoundClean()));', '42', None),
        ('qualified-DLL-generic-bound-method-value', 'def selected:BoundClean->int=ReadBound.[BoundClean]; System.Console.WriteLine(selected(BoundClean()));', '42', None),
        ('qualified-DLL-generic-bound-method-value-rejects-strengthening', 'def selected:BoundDirty->int=ReadBound.[BoundDirty]; _=selected;', None, 'callable effect'),
        ('qualified-DLL-generic-bound-type-only-rejects-strengthening', 'Run():void {def value:BoundReader[BoundDirty]=null;_=value;} Run();', None, 'callable effect'),
        ('qualified-DLL-generic-bound-rejects-strengthening', 'System.Console.WriteLine(ReadBound(BoundDirty()));', None, 'callable effect'),
        ('qualified-DLL-generic-class-bound', 'System.Console.WriteLine(BoundReader.[BoundClean]().Read(BoundClean()));', '42', None),
        ('qualified-DLL-generic-class-bound-rejects-strengthening', 'System.Console.WriteLine(BoundReader.[BoundDirty]().Read(BoundDirty()));', None, 'callable effect'),
        ('qualified-DLL-generic-class-constructor-rejects-strengthening', '_=BoundReader.[BoundDirty]();', None, 'callable effect'),
        ('qualified-DLL-generic-bound-forwarding', r'Forward[U](value:U):int where U:GenericProvider[(int->int \ effect{})] {ReadBound(value)} System.Console.WriteLine(Forward(BoundClean()));', '42', None),
        ('qualified-DLL-generic-bound-forwarding-rejects-strengthening', r'Forward[U](value:U):int where U:GenericProvider[int->int] {ReadBound(value)} System.Console.WriteLine(Forward(BoundDirty()));', None, 'callable effect'),
        ('qualified-DLL-distinct-interface-contracts', r'class Good:BothGenericProviders {public Make():int->int {x=>x+1} public Other():int->int {x=>{System.Console.WriteLine(x);x+1}}} System.Console.WriteLine(Good().Make()(41));', '42', None),
        ('qualified-DLL-distinct-interface-rejects-swap', r'class Evil:BothGenericProviders {public Make():int->int {x=>{System.Console.WriteLine(x);x+1}} public Other():int->int {x=>x+1}} System.Console.WriteLine(42);', None, 'callable effect'),
        ('qualified-DLL-closed-base', r'class Good:ClosedGenericFactory {public override Make():int->int {x=>x+1}} System.Console.WriteLine(Good().Make()(41));', '42', None),
        ('qualified-DLL-closed-base-reject-io', r'class Evil:ClosedGenericFactory {public override Make():int->int {x=>{System.Console.WriteLine(x);x+1}}} System.Console.WriteLine(42);', None, 'callable effect'),
        ('qualified-DLL-closed-interface', r'class Good:ClosedGenericProvider {public Make():int->int {x=>x+1}} System.Console.WriteLine(Good().Make()(41));', '42', None),
        ('qualified-DLL-closed-interface-reject-io', r'class Evil:ClosedGenericProvider {public Make():int->int {x=>{System.Console.WriteLine(x);x+1}}} System.Console.WriteLine(42);', None, 'callable effect'),
        ('qualified-ref', r'mutable f:(int->int \ effect{})=x=>x; PureRef(ref f); System.Console.WriteLine(f(41));', '42', None),
        ('qualified-out', r'mutable f:int->int=x=>x; PureOut(out f); System.Console.WriteLine(f(41));', '42', None),
        ('qualified-ref-reject-broader-writes', r'mutable f:(int->int \ effect{})=x=>x; DirtyRef(ref f);', None, 'callable effect'),
        ('qualified-out-reject-broader-writes', r'mutable f:(int->int \ effect{})=x=>x; DirtyOut(out f);', None, 'callable effect'),
        ('qualified-parameter', 'System.Console.WriteLine(Apply(x=>x+1,41));', '42', None),
        ('qualified-parameter-reject-io', 'System.Console.WriteLine(Apply(x=>{System.Console.WriteLine(x);x+1},41));', None, 'callable effect'),
        ('qualified-return', r'Answer():int \ effect{} {Make()(41)} System.Console.WriteLine(Answer());', '42', None),
        ('qualified-return-reject-io', r'Answer():int \ effect{} {MakeIO()(41)} System.Console.WriteLine(Answer());', None, 'declared effect'),
        ('qualified-interface-return', r'Answer(factory:IPureFactory):int \ effect{} {def f:(int->int \ effect{})=factory.Make(); f(41)} System.Console.WriteLine(Answer(PureFactory()));', '42', None),
        ('qualified-DLL-abstract-override', r'class Good:MiddleFactory {public override Make():int->int {x=>x+1}} Answer(factory:BaseFactory):int \ effect{} {factory.Make()(41)} System.Console.WriteLine(Answer(Good()));', '42', None),
        ('qualified-DLL-abstract-override-reject-io', r'class Evil:MiddleFactory {public override Make():int->int {x=>{System.Console.WriteLine(x);x+1}}} System.Console.WriteLine(42);', None, 'callable effect'),
        ('qualified-field', r'Answer():int {def box=QualifiedBox(); Apply(box.F,41)} System.Console.WriteLine(Answer());', '42', None),
        ('qualified-field-reject-write', 'def box=QualifiedBox(); box.F=x=>{System.Console.WriteLine(x);x+1};', None, 'callable effect'),
        ('qualified-property', 'def box=QualifiedProperty(); System.Console.WriteLine(Apply(box.F,41));', '42', None),
        ('qualified-property-reject-write', 'def box=QualifiedProperty(); box.F=x=>{System.Console.WriteLine(x);x+1};', None, 'callable effect'),
        ('qualified-nested-argument', r'def fs=System.Collections.Generic.List.[(int->int \ effect{})](); fs.Add(x=>x+1); System.Console.WriteLine(Read(fs));', '42', None),
        ('qualified-nested-reject-io', 'def fs=System.Collections.Generic.List.[int->int](); fs.Add(x=>{System.Console.WriteLine(x);x+1}); System.Console.WriteLine(Read(fs));', None, 'callable effect'),
        ('qualified-no-cached-type-pollution', 'System.Console.WriteLine(Apply(x=>x+1,41)); System.Console.WriteLine(Loose(x=>{System.Console.WriteLine(x);x+1}));', '42\n41\n42', None),
    ]:
        if a.qualified_incremental_only:
            continue
        for script in [False, True] if (tc / 'nscript.exe').exists() else [False]:
            path = work / ('qualified_consumer.ns' if script else 'qualified_consumer.n')
            path.write_text(('[assembly: DependsOn("qualified_contracts.dll")]\n' if script else '') + 'using qualified_contracts;\n' + body + '\n')
            command = (['dotnet', str(tc / 'nscript.exe'), '--cache-dir', str(work / 'qualified-cache'), 'run', str(path)] if script else
                       ['dotnet', str(tc / 'ncc.exe'), str(path), '-r:' + str(work / 'qualified_contracts.dll'),
                        '-out:' + str(work / 'program.dll'), '-launcher-', '-target-references:' + str(tc / 'references'), '-no-color'])
            result = subprocess.run(command, capture_output=True, text=True, timeout=120, env=environment)
            diagnostic = result.stdout + result.stderr
            assert 'internal compiler error' not in diagnostic.lower(), (name, script, diagnostic)
            if error:
                assert result.returncode != 0 and error in diagnostic, (name, script, diagnostic)
            else:
                assert result.returncode == 0, (name, script, diagnostic)
                ran = result if script else subprocess.run(['dotnet', str(work / 'program.dll')], capture_output=True, text=True, timeout=30)
                assert ran.returncode == 0 and ran.stdout.strip() == expected, (name, script, ran.stdout, ran.stderr)
            print('PASS:', name, 'as script' if script else 'as source', flush=True)
    if csc and not a.qualified_incremental_only:
        for name, body, accepted in [
            ('qualified-generic-bound-method', 'public static int Read() => qualified_contracts.BoundApi.Read<qualified_contracts.GenericProvider<Nemerle.Builtins.Function<int,int>>>(null);', False),
            ('qualified-generic-bound-class', 'public static object Read() => new qualified_contracts.BoundReader<qualified_contracts.GenericProvider<Nemerle.Builtins.Function<int,int>>>();', False),
            ('direct-qualified-field', 'public static object Read() => new qualified_contracts.QualifiedBox().F;', False),
            ('direct-qualified-method', 'public static int Read() => qualified_contracts.ClrQualifiedApi.Apply(x=>x+1);', False),
            ('direct-qualified-property', 'public static object Read() => new qualified_contracts.QualifiedProperty().F;', False),
            ('qualified-interface-implementation', 'public sealed class Foreign : qualified_contracts.IPureFactory {public Nemerle.Builtins.Function<int,int> Make()=>null;}', False),
            ('qualified-indirect-override', 'public sealed class Foreign : qualified_contracts.MiddleFactory {public override Nemerle.Builtins.Function<int,int> Make()=>null;}', False),
            ('qualified-closed-generic-override', 'public sealed class Foreign : qualified_contracts.ClosedGenericFactory {public override Nemerle.Builtins.Function<int,int> Make()=>null;}', False),
            ('ordinary-mask', 'public static int Read() => qualified_contracts.PlainMask.Answer();', True),
        ]:
            caller = work / 'ClrCaller.cs'
            caller.write_text('public static class ClrCaller {' + body + '}')
            result = subprocess.run(['dotnet', str(csc), '-nologo', '-target:library',
                                     '-out:' + str(work / 'ClrCaller.dll'),
                                     *['-r:' + str(r) for r in sorted((tc / 'references').glob('*.dll'))],
                                     '-r:' + str(tc / 'Nemerle.dll'),
                                     '-r:' + str(work / 'qualified_contracts.dll'), str(caller)],
                                    capture_output=True, text=True, timeout=120)
            diagnostic = result.stdout + result.stderr
            assert (result.returncode == 0) == accepted, (name, diagnostic)
            if not accepted:
                assert 'NemerleEffectTypes' in diagnostic, (name, diagnostic)
            print('PASS: C#', name, flush=True)

    # Neither file writes a qualification. Both inherit one from the same DLL;
    # the second file also exercises an already imported type. Qualification
    # roots are not yet part of the typed-cache format, so recheck both files.
    incremental_sources = []
    for name in ['First', 'Second']:
        source = work / (name.lower() + '.n')
        source.write_text('public class ' + name +
                          ' {public static Read(value:qualified_contracts.ClosedGenericFactory):int {value.Make()(41)}}\n')
        incremental_sources.append(str(source))
    incremental_command = ['dotnet', str(tc / 'ncc.exe'), *incremental_sources, '-target:library',
                           '-r:' + str(work / 'qualified_contracts.dll'),
                           '-out:' + str(work / 'incremental.dll'),
                           '-incremental:' + str(work / 'incremental-state'),
                           '-target-references:' + str(tc / 'references'), '-no-color']
    for iteration in range(2):
        result = subprocess.run(incremental_command, cwd=work,
                                env=dict(environment, NEMERLE_INCREMENTAL_DEBUG='1'),
                                capture_output=True, text=True, timeout=120)
        diagnostic = result.stdout + result.stderr
        assert result.returncode == 0, diagnostic
        assert 'internal compiler error' not in diagnostic.lower(), diagnostic
        if iteration:
            reuse = re.search(r'incremental: (\d+) of (\d+) files reused', diagnostic)
            assert reuse and int(reuse[1]) == 0 and int(reuse[2]) == 2, diagnostic
        print('PASS: imported inherited qualifications recheck both files', iteration + 1, flush=True)
