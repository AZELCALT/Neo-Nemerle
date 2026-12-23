#!/usr/bin/env python3
"""Regions: `State(r)' is an effect of its own, so a helper may do other work and its caller's region ends only that.
Region storage is anything bound `@ region' (arrays of any element, objects of any class), tagged with its region: it
goes only to the region's places, and its class's code counts as its effects."""
import argparse
import pathlib
import shutil
import subprocess
import tempfile

p = argparse.ArgumentParser()
p.add_argument('--toolchain', type=pathlib.Path, required=True)
p.add_argument('--case', action='append', default=[], help='run only the named cases')
a = p.parse_args()
tc = a.toolchain.resolve()
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-region-effects-'))
print('Region effect checks:', work, flush=True)
shutil.copy(tc / 'Nemerle.dll', work)

PRE = '''W(x:object):void { System.Console.WriteLine(x) }
'''
# (name, source, what it prints with `|' between the lines, or `!' and a part of an error)
CASES = [
    ('helper-calls-helper','Bump(a:RegionArray[int,r]):void \\ State(r) { a[0]+=1; } Twice(a:RegionArray[int,r]):void { Bump(a); Bump(a); } Answer():int \\ {} { region s { def a=array[40] @ s; Twice(a); a[0] } } W(Answer());','42'),
    ('helper-io','Log(a:RegionArray[int,r]):void { a[0]+=1; System.Console.WriteLine(a[0]); } Answer():int \\ IO { region s { def a=array[41] @ s; Log(a); a[0] } } W(Answer());','42|42'),
    ('written-state-r','Fill(a:RegionArray[int,r],v:int):void \\ State(r) { a[0]=v; } Answer():int \\ {} { region s { def a=array(1) @ s; Fill(a,42); a[0] } } W(Answer());','42'),
    ('written-state-r-io','Fill(a:RegionArray[int,r],v:int):void \\ {State(r), IO} { a[0]=v; System.Console.WriteLine(v); } Answer():int \\ IO { region s { def a=array(1) @ s; Fill(a,42); a[0] } } W(Answer());','42|42'),
    ('written-other-name','Fill(a:RegionArray[int,q],v:int):void \\ State(q) { a[0]=v; } Answer():int \\ {} { region s { def a=array(1) @ s; Fill(a,42); a[0] } } W(Answer());','42'),
    ('outer-state-kept','mutable count=0; Fill(a:RegionArray[int,r]):void { a[0]=1; count+=1; } Answer():int \\ {} { region s { def a=array(1) @ s; Fill(a); a[0] } } W(Answer());','!declared effect formula {} does not match inferred {State}'),
    ('outer-state-written','mutable count=0; Fill(a:RegionArray[int,r]):void { a[0]=41; count+=1; } Answer():int \\ State { region s { def a=array(1) @ s; Fill(a); a[0]+count } } W(Answer());','42'),
    ('plain-state-is-not-region','Fill(a:RegionArray[int,r]):void \\ State { a[0]=1; } W(1);','!does not match inferred {State(r)}'),
    ('pure-helper-writes','Fill(a:RegionArray[int,r]):void \\ {} { a[0]=1; } W(1);','!does not match inferred {State(r)}'),
    ('both-written','mutable count=0; Fill(a:RegionArray[int,r]):void \\ {State, State(r)} { a[0]=41; count+=1; } Answer():int \\ State { region s { def a=array(1) @ s; Fill(a); a[0]+count } } W(Answer());','42'),
    ('unknown-callee-suspends','Twice(n:int):int { n*2 } Fill(a:RegionArray[int,r]):void { a[0]=Twice(21); } Answer():int \\ {} { region s { def a=array(1) @ s; Fill(a); a[0] } } W(Answer());','!does not match inferred {State}'),
    ('written-callee','Twice(n:int):int \\ {} { n*2 } Fill(a:RegionArray[int,r]):void { a[0]=Twice(21); } Answer():int \\ {} { region s { def a=array(1) @ s; Fill(a); a[0] } } W(Answer());','42'),
    ('math-callee','Fill(a:RegionArray[int,r]):void { a[0]=System.Math.Max(42,1); } Answer():int \\ {} { region s { def a=array(1) @ s; Fill(a); a[0] } } W(Answer());','42'),
    ('callback-suspends','Fill(a:RegionArray[int,r], f:int->int):void { a[0]=f(41); } Answer():int \\ {} { region s { def a=array(1) @ s; Fill(a, x=>x+1); a[0] } } W(Answer());','!does not match'),
    ('helper-saves','mutable saved:array[int]=null; Fill(a:RegionArray[int,r]):void { saved=a; } W(1);','!a region helper requires'),
    ('helper-prints-array','Fill(a:RegionArray[int,r]):void { System.Console.WriteLine(a); } W(1);','!a region helper requires'),
    ('helper-closure','Fill(a:RegionArray[int,r]):void { def f=()=>a[0]; _=f(); } W(1);','!a region helper requires'),
    ('local-region-io','Answer():int \\ IO { region s { def a=array[41] @ s; a[0]+=1; System.Console.WriteLine(a[0]); a[0] } } W(Answer());','42|42'),
    ('local-region-closure-call','Answer(f:int->int):int \\ {} { region s { def a=array[41] @ s; a[0]=f(a[0]); a[0] } } W(1);','!does not match'),
    ('alloc-helper-io','Make(n:int):RegionArray[int,r] { def a=array(n) @ r; System.Console.WriteLine(n); a } Answer():int \\ IO { region s { def a=Make(3) @ s; a[0]=42; a[0] } } W(Answer());','3|42'),
    ('helper-local-region','Bump(a:RegionArray[int,r]):void { a[0]+=1; } Use(a:RegionArray[int,r]):void { region t { def b=array[1] @ t; Bump(b); a[0]+=b[0]; } } Answer():int \\ {} { region s { def a=array[40] @ s; Use(a); Bump(a); a[0] } } W(Answer());','43'),
    ('helper-other-params','Fill(a:RegionArray[int,r], xs:list[int], name:string):void { foreach(x in xs) a[0]+=x; _=name; } Answer(xs:list[int]):int \\ {} { region s { def a=array(1) @ s; Fill(a,xs,"n"); a[0] } } W(Answer([40,2]));','42'),
    ('helper-perform','effect Ask { def ask():int; } Fill(a:RegionArray[int,r]):void { a[0]=perform Ask.ask(); } Answer():int \\ Ask { region s { def a=array(1) @ s; Fill(a); a[0] } } W(1);','!does not match inferred'),
    ('helper-length','Sum(a:RegionArray[int,r]):int \\ State(r) { mutable t=0; for(mutable i=0;i<a.Length;i++) t+=a[i]; t } Answer():int \\ {} { region s { def a=array[40,2] @ s; Sum(a) } } W(Answer());','42'),
    ('message-renders','Fill(a:RegionArray[int,r]):void \\ IO { a[0]=1; } W(1);','!does not match inferred {State(r)}'),
    ('outside-region-call','Bump(a:RegionArray[int,r]):void { a[0]+=1; } Bump(array[1]);','!same named region'),
    ('strings','Answer():string \\ {} { region s { def a=array["a","b"] @ s; a[0]=a[1]; a[0] } } W(Answer());','b'),
    ('objects','class P { public mutable N:int; } Answer(p:P):int \\ {} { region s { def a=array[p,p] @ s; a[1]=null; if(a[1]==null) 1 else 0 } } W(Answer(P()));','1'),
    ('object-field-write-is-state','class P { public mutable N:int; } Answer(p:P):int \\ {} { region s { def a=array[p] @ s; a[0].N=42; a[0].N } } W(1);','!does not match inferred {State}'),
    ('structs','[Record] struct Pt { public mutable X:int; public mutable Y:int; } Answer():int \\ {} { region s { def a : array[Pt]=array(2) @ s; a[0].X=40; a[1].Y=2; a[0].X+a[1].Y } } W(Answer());','42'),
    ('nested-structs','[Record] struct In { public mutable V:int; } [Record] struct Out { public mutable I:In; } Answer():int \\ {} { region s { def a : array[Out]=array(1) @ s; a[0].I.V=42; a[0].I.V } } W(Answer());','42'),
    ('anonymous-structs','[Record] struct Pt { public mutable X:int; } Answer():int \\ {} { region { def a=array(1) : array[Pt]; a[0].X=42; a[0].X } } W(Answer());','42'),
    ('struct-method-region','struct Pt { public mutable X:int; public Bump():void { X++ } } Answer():int \\ {} { region s { def a : array[Pt]=array(1) @ s; a[0].Bump(); a[0].X } } W(Answer());','1'),
    ('two-dimensional','Answer():int \\ {} { region s { def a : array.[2][int]=array(2,2) @ s; a[1,1]=42; a[1,1] } } W(Answer());','42'),
    ('jagged','Answer():int \\ {} { region s { def b=array[1] @ s; def a=array[b] @ s; a[0][0] } } W(Answer());','1'),
    ('alloc-in-while','Answer():int \\ {} { region s { mutable t=0; mutable i=0; while(i<3) { def b=array[i] @ s; b[0]+=1; t+=b[0]; i++ } t } } W(Answer());','6'),
    ('alloc-in-for','Answer():int \\ {} { region s { mutable t=0; for(mutable i=0;i<4;i++) { def b=array(i+1) @ s; b[i]=i; t+=b[i]; } t } } W(Answer());','6'),
    ('alloc-in-local-function','Answer():int \\ {} { region s { def make(n) { def b=array[n] @ s; b[0]+1 } make(20)+make(20) } } W(Answer());','42'),
    ('alloc-in-recursion','Answer():int \\ {} { region s { def go(n:int):int { if(n==0) 0 else { def b=array[n] @ s; b[0]+go(n-1) } } go(8)+6 } } W(Answer());','42'),
    ('alloc-in-lambda','Answer():int { region s { def f=fun(n:int) { def b=array[n] @ s; b[0] }; f(42) } } W(1);','!closure cannot allocate'),
    ('loop-array-kept','Answer():int \\ {} { region s { mutable keep:array[int]=null; for(mutable i=0;i<2;i++) { def b=array[i+41] @ s; keep=b; } keep[0] } } W(Answer());','42'),
('loop-array-escapes','Answer():int { mutable keep:array[int]=null; region s { for(mutable i=0;i<2;i++) { def b=array[i] @ s; keep=b; } } keep[0] } W(1);','!cannot escape its region'),
    ('loop-helper','Make(n:int):RegionArray[int,r] { def a=array(n) @ r; a } Answer():int \\ {} { region s { mutable t=0; for(mutable i=1;i<=3;i++) { def b=Make(i) @ s; b[0]=i; t+=b[0]; } t } } W(Answer());','6'),
    ('helper-strings','Join(a:RegionArray[string,r]):string \\ State(r) { a[1] } Answer():string \\ {} { region s { def a=array["4","2"] @ s; Join(a) } } W(Answer());','2'),
    ('helper-structs','[Record] struct Pt { public mutable X:int; } Bump(a:RegionArray[Pt,r]):void \\ State(r) { a[0].X+=1; } Answer():int \\ {} { region s { def a : array[Pt]=array(1) @ s; a[0].X=41; Bump(a); a[0].X } } W(Answer());','42'),
    ('helper-alloc-strings','Make(n:int):RegionArray[string,r] { def a=array(n) @ r; a[0]="x"; a } Answer():string \\ {} { region s { def a=Make(2) @ s; a[0] } } W(Answer());','x'),
    ('helper-loop-alloc','Sum(n:int):int \\ {} { region s { mutable t=0; for(mutable i=0;i<n;i++) { def b=array[i] @ s; t+=b[0]; } t } } W(Sum(10));','45'),
    ('helper-alloc-in-loop','Fill(a:RegionArray[int,r]):void { for(mutable i=0;i<2;i++) { def b=array[i] @ r; a[i]=b[0]+20+i; } } Answer():int \\ {} { region s { def a=array(2) @ s; Fill(a); a[0]+a[1] } } W(Answer());','42'),
    ('generic-element','Count[T](a:RegionArray[T,r]):int \\ {} { a.Length } Answer():int \\ {} { region s { def a=array["x"] @ s; Count(a)+41 } } W(Answer());','42'),
    ('scalar-unchanged','Answer():int \\ {} { region s { def a=array[41] @ s; a[0]+=1; a[0] } } W(Answer());','42'),
    ('object','class Counter { public mutable N:int; public Bump():void { N++ } } Answer():int \\ {} { region s { def c=Counter() @ s; c.N=41; c.Bump(); c.N } } W(Answer());','42'),
    ('object-escape-return','class Counter { public mutable N:int; public Bump():void { N++ } } Make():Counter { region s { def c=Counter() @ s; c } } W(1);','!cannot escape its region'),
    ('object-escape-field','class Counter { public mutable N:int; public Bump():void { N++ } } mutable keep:Counter=null; Run():void { region s { def c=Counter() @ s; keep=c; } } W(1);','!cannot escape its region'),
    ('object-escape-call','class Counter { public mutable N:int; public Bump():void { N++ } } Use(c:Counter):void { _=c } Run():void { region s { def c=Counter() @ s; Use(c); } } W(1);','!cannot escape its region'),
    ('object-escape-closure','class Counter { public mutable N:int; public Bump():void { N++ } } Run():void->int { region s { def c=Counter() @ s; fun() { c.N } } } W(1);','!cannot escape its region'),
    ('object-outer-mutable','class Counter { public mutable N:int; public Bump():void { N++ } } Run():void { mutable keep:Counter=null; region s { def c=Counter() @ s; keep=c; } _=keep; } W(1);','!cannot escape its region'),
    ('clr-list','Answer():int \\ IO { region s { def xs=System.Collections.Generic.List.[int]() @ s; xs.Add(40); xs.Add(2); xs[0]+xs[1] } } W(Answer());','42'),
    ('clr-list-escape','Make():System.Collections.Generic.List[int] { region s { def xs=System.Collections.Generic.List.[int]() @ s; xs } } W(1);','!cannot escape its region'),
    ('clr-stays-io','Answer():int \\ {} { region s { def xs=System.Collections.Generic.List.[int]() @ s; xs.Add(42); xs.Count } } W(1);','!inferred {IO}'),
    ('alias-def','class Counter { public mutable N:int; public Bump():void { N++ } } Answer():int \\ {} { region s { def c=Counter() @ s; def d=c; d.N=42; c.N } } W(Answer());','42'),
    ('alias-escape','class Counter { public mutable N:int; public Bump():void { N++ } } Make():Counter { region s { def c=Counter() @ s; def d=c; d } } W(1);','!cannot escape its region'),
    ('alias-mutable','Answer():int \\ {} { region s { def a=array[1] @ s; def b=array[41] @ s; mutable cur=a; cur=b; cur[0]+=1; b[0] } } W(Answer());','42'),
    ('nested-arrays','Answer():int \\ {} { region s { def b=array[41] @ s; def a=array[b] @ s; a[0][0]+=1; b[0] } } W(Answer());','42'),
    ('nested-read-escape','Make():array[int] { region s { def b=array[1] @ s; def a=array[b] @ s; a[0] } } W(1);','!cannot escape its region'),
    ('nested-store','Answer():int \\ {} { region s { def b=array[42] @ s; def a : array[array[int]]=array(1) @ s; a[0]=b; def c=a[0]; c[0] } } W(Answer());','42'),
    ('nested-scalar-read-ok','Answer():int \\ {} { region s { def b=array[42] @ s; def a=array[b] @ s; def x=a[0][0]; x } } W(Answer());','42'),
    ('outside-object-in-array','class Counter { public mutable N:int; public Bump():void { N++ } } Answer(p:Counter):Counter { region s { def a=array[p] @ s; a[0] } } W(Answer(Counter()).N);','0'),
    ('object-in-object','class Box { public mutable Item:array[int]; } Answer():int \\ State { region s { def b=Box() @ s; def a=array[42] @ s; b.Item=a; b.Item[0] } } W(Answer());','42'),
    ('object-in-object-escape','class Box { public mutable Item:array[int]; } Make():array[int] { region s { def b=Box() @ s; def a=array[42] @ s; b.Item=a; b.Item } } W(1);','!cannot escape its region'),
    ('helper-gets-nested','Bump(a:RegionArray[int,r]):void { a[0]+=1; } Answer():int \\ {} { region s { def b=array[41] @ s; def a=array[b] @ s; Bump(a[0]); b[0] } } W(Answer());','42'),
    ('ctor-arg-escape','class Holder { public X:array[int]; public this(x:array[int]) { X=x } } Run():void { region s { def a=array[1] @ s; def h=Holder(a) @ s; _=h; } } W(1);','!cannot escape its region'),
    ('struct-not-object','[Record] struct Pt { public mutable X:int; } Answer():int { region s { def p=Pt(1) @ s; p.X } } W(1);','!fresh array or object'),
    ('two-regions','Copy(from:RegionArray[int,q], into:RegionArray[int,r]):void \\ {State(q), State(r)} { into[0]=from[0]; } Answer():int \\ {} { region outer { def a=array[42] @ outer; region inner { def b=array(1) @ inner; Copy(a,b); b[0] } } } W(Answer());','42'),
    ('two-regions-same','Copy(from:RegionArray[int,q], into:RegionArray[int,r]):void \\ {State(q), State(r)} { into[0]=from[0]; } Answer():int \\ {} { region s { def a=array[42] @ s; def b=array(1) @ s; Copy(a,b); b[0] } } W(Answer());','42'),
    ('two-regions-inferred','Copy(from:RegionArray[int,q], into:RegionArray[int,r]):void { into[0]=from[0]; } Answer():int \\ {} { region o { def a=array[42] @ o; region i { def b=array(1) @ i; Copy(a,b); b[0] } } } W(Answer());','42'),
    ('two-regions-written-one','Copy(from:RegionArray[int,q], into:RegionArray[int,r]):void \\ State(r) { into[0]=from[0]; } W(1);','!does not match inferred {State(q), State(r)}'),
    ('only-writes-into','Fill(from:RegionArray[int,q], into:RegionArray[int,r]):void \\ State(r) { into[0]=1; _=from; } W(1);','!'),
    ('reads-only-from','Size(from:RegionArray[int,q], into:RegionArray[int,r]):int \\ {} { from.Length+into.Length } Answer():int \\ {} { region o { def a=array[1] @ o; region i { def b=array(1) @ i; Size(a,b) } } } W(Answer());','2'),
    ('two-regions-outer-suspends','Copy(from:RegionArray[int,q], into:RegionArray[int,r]):void \\ {State(q), State(r)} { into[0]=from[0]; } Answer(f:int->int):int \\ {} { region outer { def a=array[42] @ outer; _=f(1); region inner { def b=array(1) @ inner; Copy(a,b); b[0] } } } W(1);','!does not match'),
    ('two-regions-outside','Copy(from:RegionArray[int,q], into:RegionArray[int,r]):void \\ {State(q), State(r)} { into[0]=from[0]; } Run():void { region inner { def b=array(1) @ inner; Copy(array[1],b); } } W(1);','!same named region'),
    ('same-region-twice-mixed','Update(a:RegionArray[int,r],b:RegionArray[int,r]):void { a[0]+=b[0]; } Run():void { region outer {def a=array[41] @ outer; region inner {def b=array[1] @ inner; Update(a,b);}}} Run(); W(1);','!same named region'),
    ('helper-calls-two','Copy(from:RegionArray[int,q], into:RegionArray[int,r]):void \\ {State(q), State(r)} { into[0]=from[0]; } Twice(from:RegionArray[int,q], into:RegionArray[int,r]):void \\ {State(q), State(r)} { Copy(from,into); into[0]+=from[0]; } Answer():int \\ {} { region o { def a=array[21] @ o; region i { def b=array(1) @ i; Twice(a,b); b[0] } } } W(Answer());','42'),
    ('helper-swaps','Copy(from:RegionArray[int,q], into:RegionArray[int,r]):void \\ {State(q), State(r)} { into[0]=from[0]; } Back(x:RegionArray[int,q], y:RegionArray[int,r]):void \\ {State(q), State(r)} { Copy(y,x); } Answer():int \\ {} { region o { def a=array(1) @ o; region i { def b=array[42] @ i; Back(a,b); a[0] } } } W(Answer());','42'),
    ('helper-swap-written-wrong','Copy(from:RegionArray[int,q], into:RegionArray[int,r]):void \\ {State(q), State(r)} { into[0]=from[0]; } Back(x:RegionArray[int,q], y:RegionArray[int,r]):void \\ State(q) { Copy(y,x); } W(1);','!does not match inferred {State(q), State(r)}'),
    ('alloc-in-second','Make(from:RegionArray[int,q], n:int):RegionArray[int,r] { def b=array(n) @ r; b[0]=from[0]; b } Answer():int \\ {} { region o { def a=array[42] @ o; region i { def b=Make(a,1) @ i; b[0] } } } W(Answer());','42'),
    ('alloc-in-wrong-region','Make(from:RegionArray[int,q], n:int):RegionArray[int,r] { def b=array(n) @ q; b[0]=from[0]; b } W(1);','!a region helper requires'),
    ('alloc-returns-param','Make(from:RegionArray[int,q], n:int):RegionArray[int,r] { _=n; from } W(1);','!a region helper requires'),
    ('local-helper-region','Copy(from:RegionArray[int,q], into:RegionArray[int,r]):void \\ {State(q), State(r)} { into[0]=from[0]; } Use(x:RegionArray[int,q]):int \\ State(q) { region t { def y=array(1) @ t; Copy(x,y); y[0] } } Answer():int \\ {} { region s { def a=array[42] @ s; Use(a) } } W(Answer());','42'),
    ('five-regions','F(a:RegionArray[int,p],b:RegionArray[int,q],c:RegionArray[int,r],d:RegionArray[int,t],e:RegionArray[int,u]):void \\ {State(p), State(q), State(r), State(t), State(u)} { a[0]=1; b[0]=1; c[0]=1; d[0]=1; e[0]=38; } Answer():int \\ {} { region s { def a=array(1) @ s; def b=array(1) @ s; def c=array(1) @ s; def d=array(1) @ s; def e=array(1) @ s; F(a,b,c,d,e); a[0]+b[0]+c[0]+d[0]+e[0] } } W(Answer());','42'),
    ('five-regions-undeclared','F(a:RegionArray[int,p],b:RegionArray[int,q],c:RegionArray[int,r],d:RegionArray[int,t],e:RegionArray[int,u]):void \\ {State(p), State(q), State(r), State(t)} { a[0]=1; b[0]=1; c[0]=1; d[0]=1; e[0]=38; } W(1);','!does not match inferred'),
    ('too-many-regions','F(a0:RegionArray[int,x0],a1:RegionArray[int,x1],a2:RegionArray[int,x2],a3:RegionArray[int,x3],a4:RegionArray[int,x4],a5:RegionArray[int,x5],a6:RegionArray[int,x6],a7:RegionArray[int,x7],a8:RegionArray[int,x8],a9:RegionArray[int,x9],a10:RegionArray[int,x10],a11:RegionArray[int,x11],a12:RegionArray[int,x12],a13:RegionArray[int,x13],a14:RegionArray[int,x14],a15:RegionArray[int,x15],a16:RegionArray[int,x16],a17:RegionArray[int,x17],a18:RegionArray[int,x18],a19:RegionArray[int,x19],a20:RegionArray[int,x20],a21:RegionArray[int,x21],a22:RegionArray[int,x22],a23:RegionArray[int,x23],a24:RegionArray[int,x24],a25:RegionArray[int,x25],a26:RegionArray[int,x26],a27:RegionArray[int,x27],a28:RegionArray[int,x28],a29:RegionArray[int,x29],a30:RegionArray[int,x30],a31:RegionArray[int,x31],a32:RegionArray[int,x32]):void \\ State(x0) { a0[0]=1; } W(1);','!at most 32 regions'),
    ('own-object','class Counter { mutable n:int; public this() { n=0; } public Add():void { n++; } public Get():int { n } } Answer():int \\ {} { region s { def c=Counter() @ s; c.Add(); c.Add(); c.Get() } } W(Answer());','2'),
    ('own-object-field','class Box { public mutable v:int; } Answer():int \\ {} { region s { def b=Box() @ s; b.v=41; b.v+=1; b.v } } W(Answer());','42'),
    ('own-calls-own','class C2 { mutable n:int; public Add():void { n++; } public Twice():void { Add(); Add(); } public Get():int { n } } Answer():int \\ {} { region s { def c=C2() @ s; c.Twice(); c.Get() } } W(Answer());','2'),
    ('own-recursive','class R { mutable n:int; public Down(k:int):void { when(k>0) { n++; Down(k-1); } } public Get():int { n } } Answer():int \\ {} { region s { def c=R() @ s; c.Down(5); c.Get() } } W(Answer());','5'),
    ('own-without-region','class Counter { mutable n:int; public this() { n=0; } public Add():void { n++; } public Get():int { n } } Answer():int \\ {} { def c=Counter(); c.Add(); c.Get() } W(1);','!does not match'),
    ('touches-global','mutable g:int=0; class G { mutable n:int; public Add():void { n++; g++; } public Get():int { n } } Answer():int \\ {} { region s { def c=G() @ s; c.Add(); c.Get() } } W(Answer());','!does not match'),
    ('touches-other','class O { public mutable v:int; } class T { mutable n:int; public Poke(o:O):void { o.v++; n++; } public Get():int { n } } Answer(o:O):int \\ {} { region s { def c=T() @ s; c.Poke(o); c.Get() } } W(1);','!does not match'),
    ('prints','class P { mutable n:int; public Add():void { n++; System.Console.WriteLine(n); } public Get():int { n } } Answer():int \\ IO { region s { def c=P() @ s; c.Add(); c.Get() } } W(Answer());','1|1'),
    ('ctor-leaks-this','mutable last:object=null; class L { mutable n:int; public this() { last=this; } public Add():void { n++; } public Get():int { n } } Answer():int \\ {} { region s { def c=L() @ s; c.Add(); c.Get() } } W(Answer());','!does not match'),
    ('method-leaks-this','class M { mutable n:int; public Add():void { n++; } public Self():M { this } public Get():int { n } } Answer():int \\ {} { region s { def c=M() @ s; c.Add(); c.Get() } } W(Answer());','1'),
    ('virtual-not-proven','class V { protected mutable n:int; public virtual Add():void { n++; } public Get():int { n } } Answer():int \\ {} { region s { def c=V() @ s; c.Add(); c.Get() } } W(Answer());','!does not match'),
    ('sealed-override','class B0 { public virtual Add():void { } } sealed class S0 : B0 { mutable n:int; public override Add():void { n++; } public Get():int { n } } Answer():int \\ {} { region s { def c=S0() @ s; c.Add(); c.Get() } } W(Answer());','1'),
    # (an override in a sealed class runs that body; `base.M()' runs the base body; an open virtual call is unknown)
    ('base-method','class B1 { protected mutable n:int; public virtual Add():void { n++; } } sealed class S1 : B1 { public override Add():void { base.Add(); n++; } public Get():int { n } } Answer():int \\ {} { region s { def c=S1() @ s; c.Add(); c.Get() } } W(Answer());','2'),
    # (element objects: the region's when every one put in is fresh and every one read is only called or its fields used)
    ('element-objects','class Counter { mutable n:int; public this() { n=0; } public Add():void { n++; } public Get():int { n } } Answer():int \\ {} { region s { def all=array[Counter(), Counter()] @ s; all[0].Add(); all[1].Add(); all[0].Get() + all[1].Get() } } W(Answer());','2'),
    ('element-object-stored-fresh','class Counter { mutable n:int; public this() { n=0; } public Add():void { n++; } public Get():int { n } } Answer():int \\ {} { region s { def all : array[Counter]=array(2) @ s; all[0]=Counter(); all[0].Add(); all[0].Get() } } W(Answer());','1'),
    ('element-object-from-outside','class Counter { mutable n:int; public this() { n=0; } public Add():void { n++; } public Get():int { n } } Answer(p:Counter):int \\ {} { region s { def all : array[Counter]=array(2) @ s; all[0]=p; all[0].Add(); 1 } } W(Answer(Counter()));','!does not match inferred {State}'),
    ('element-object-initialized-outside','class Counter { mutable n:int; public this() { n=0; } public Add():void { n++; } public Get():int { n } } Answer(p:Counter):int \\ {} { region s { def all=array[p] @ s; all[0].Add(); 1 } } W(Answer(Counter()));','!does not match inferred {State}'),
    ('element-object-leaks','class Counter { mutable n:int; public this() { n=0; } public Add():void { n++; } public Get():int { n } } mutable keep:Counter=null; Answer():int \\ {} { region s { def all=array[Counter()] @ s; keep=all[0]; all[0].Add(); 1 } } W(Answer());','!does not match inferred {State}'),
    ('element-object-named','class Counter { mutable n:int; public this() { n=0; } public Add():void { n++; } public Get():int { n } } Answer():int \\ {} { region s { def all=array[Counter()] @ s; def c=all[0]; c.Add(); c.Get() } } W(Answer());','!does not match inferred {State}'),
    ('open-virtual','class B2 { protected mutable n:int; public virtual Add():void { n++; } public Get():int { n } } Answer():int \\ {} { region s { def c=B2() @ s; c.Add(); c.Get() } } W(Answer());','!does not match'),
    ('closure-in-method','class F { mutable n:int; public Add():void { def f=()=>n++; f(); } public Get():int { n } } Answer():int \\ {} { region s { def c=F() @ s; c.Add(); c.Get() } } W(Answer());','!does not match'),
    ('local-fun-in-method','class F2 { mutable n:int; public Add():void { def f() { n++; } f(); } public Get():int { n } } Answer():int \\ {} { region s { def c=F2() @ s; c.Add(); c.Get() } } W(Answer());','1'),
    ('own-in-helper','class Counter { mutable n:int; public this() { n=0; } public Add():void { n++; } public Get():int { n } } Use(c:RegionArray[Counter,r]):int \\ State(r) { c[0].Add(); c[0].Get() } W(1);','!'),
    ('own-escapes','class Counter { mutable n:int; public this() { n=0; } public Add():void { n++; } public Get():int { n } } Answer():Counter { region s { def c=Counter() @ s; c } } W(1);','!cannot escape'),
    ('struct-element-method','[Record] struct Pt { public mutable x:int; public Bump():void { x++; } } Answer():int \\ {} { region s { def a : array[Pt]=array(2) @ s; a[0].Bump(); a[0].x } } W(Answer());','1'),
    ('base-ctor','class A1 { protected mutable n:int; public this() { n=1; } } sealed class A2 : A1 { public this() { base(); n++; } public Get():int { n } } Answer():int \\ {} { region s { def c=A2() @ s; c.Get() } } W(Answer());','2'),
    ('base-ctor-keeps-io','class Base { public this() { System.Console.WriteLine(7); } } sealed class Derived : Base { public this() { base(); } public Get():int { 42 } } Answer():int \\ IO { region s { def c=Derived() @ s; c.Get() } } W(Answer());','7|42'),
    ('other-region-object','class Counter { mutable n:int; public this() { n=0; } public Add():void { n++; } public Get():int { n } } Answer(f:int->int):int \\ {} { region s { def c=Counter() @ s; _=f(1); c.Add(); c.Get() } } W(1);','!does not match'),
]

def ncc(path, out, *extra):
    r = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(path), '-out:' + str(out), '-launcher-',
                        '-target-references:' + str(tc / 'references'), '-no-color', *extra],
                       capture_output=True, text=True, timeout=180)
    return r.returncode, r.stdout + r.stderr


def check(name, want, code, text, out):
    assert 'internal compiler error' not in text.lower(), (name, text)
    if want.startswith('!'):
        assert code != 0 and want[1:] in text, (name, want, text)
    else:
        assert code == 0, (name, text)
        out.with_suffix('.runtimeconfig.json').write_text((tc / 'ncc.runtimeconfig.json').read_text())
        r = subprocess.run(['dotnet', str(out)], capture_output=True, text=True, timeout=60)
        got = r.stdout.strip().replace('\n', '|')
        assert got == want, (name, want, got, r.stderr)


for name, source, want in CASES:
    if a.case and name not in a.case: continue
    main, out = work / 'main.n', work / 'main.dll'
    main.write_text(PRE + source + '\n')
    code, text = ncc(main, out)
    check(name, want, code, text, out)
    print('PASS:', name, flush=True)
    if (tc / 'nscript.exe').exists():
        script = work / 'main.ns'
        script.write_text(main.read_text())
        r = subprocess.run(['dotnet', str(tc / 'nscript.exe'), 'run', str(script), '--no-cache'], capture_output=True, text=True, timeout=180)
        if want.startswith('!'): assert r.returncode != 0 and want[1:] in r.stdout + r.stderr, (name, 'script', r.stdout + r.stderr)
        else: assert r.stdout.strip().replace('\n', '|') == want, (name, 'script', r.stdout, r.stderr)
        print('PASS:', name, 'as script', flush=True)


# A library's helpers keep their effects and their proof: the consumer does not see their source.
if not a.case or 'library' in a.case:
    library, dll = work / 'helpers.n', work / 'helpers.dll'
    library.write_text('''[Record] public struct Pt { public mutable X:int; }
public Log(a:RegionArray[int,r]):void \\ {State(r), IO} { a[0]+=1; System.Console.WriteLine(a[0]); }
public Bump(a:RegionArray[Pt,r]):void { a[0].X+=1; }
public Make(n:int):RegionArray[string,r] { def a=array(n) @ r; a[0]="made"; a }
public Twice(n:int):int { n*2 }
public Call(a:RegionArray[int,r]):void { a[0]=Twice(a[0]); }
public Copy(from:RegionArray[int,q], into:RegionArray[int,r]):void \\ {State(q), State(r)} { into[0]=from[0]; }
public class Tally { mutable n:int; public Bump():void { n++; } public Count():int { n } }
public class Loud { mutable n:int; public Bump():void { n++; System.Console.WriteLine(n); } public Count():int { n } }
mutable seen:int=0;
public class Leaky { mutable n:int; public Bump():void { n++; seen++; } public Count():int { n } }
''')
    code, text = ncc(library, dll, '-target:library')
    assert code == 0, text
    library.unlink()
    out = work / 'use.dll'
    for name, source, want in [
        ('library-io', r'Answer():int \ IO { region s { def a=array[41] @ s; Log(a); a[0] } } System.Console.WriteLine(Answer());', '42|42'),
        ('library-structs', r'Answer():int \ {} { region s { def a : array[Pt]=array(1) @ s; a[0].X=41; Bump(a); a[0].X } } System.Console.WriteLine(Answer());', '42'),
        ('library-alloc', r'Answer():string \ {} { region s { def a=Make(1) @ s; a[0] } } System.Console.WriteLine(Answer());', 'made'),
        ('library-may-suspend', r'Answer():int \ {} { region s { def a=array[21] @ s; Call(a); a[0] } } System.Console.WriteLine(Answer());', '!inferred {State}'),
        ('library-outside-region', 'Log(array[1]);', '!same named region'),
        ('library-own-object', r'Answer():int \ {} { region s { def t=Tally() @ s; t.Bump(); t.Bump(); t.Count() } } System.Console.WriteLine(Answer());', '2'),
        ('library-own-object-io', r'Answer():int \ IO { region s { def t=Loud() @ s; t.Bump(); t.Count() } } System.Console.WriteLine(Answer());', '1|1'),
        ('library-not-own', r'Answer():int \ {} { region s { def t=Leaky() @ s; t.Bump(); t.Count() } } System.Console.WriteLine(Answer());', '!does not match'),
        ('library-two-regions', r'Answer():int \ {} { region o { def a=array[42] @ o; region i { def b=array(1) @ i; Copy(a,b); b[0] } } } System.Console.WriteLine(Answer());', '42'),
    ]:
        main = work / 'use.n'
        main.write_text('using helpers;\n' + source + '\n')
        code, text = ncc(main, out, '-r:' + str(dll))
        check(name, want, code, text, out)
        print('PASS:', name, flush=True)
