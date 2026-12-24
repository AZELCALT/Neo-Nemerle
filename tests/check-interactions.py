#!/usr/bin/env python3
"""Features used together: ownership with match, `==', `using', closures, slots, owned fields and statics, script top
level; effects leaving iterators, async bodies and functions given to compiled code; regions and last-use borrows in
async. Each case is compiled and run; an expected output is its lines joined by `|', and `!text' is an error with text."""
import argparse, concurrent.futures as cf, pathlib, shutil, subprocess, sys, tempfile

p = argparse.ArgumentParser()
p.add_argument('--toolchain', type=pathlib.Path, required=True)
p.add_argument('--case', action='append', default=[], help='Run only named cases (repeatable)')
args = p.parse_args()
T = args.toolchain.resolve()

P = 'rule Owner { owned; } rule Reader { shared; } rule Writer { exclusive; } class File : System.IDisposable { public mutable N : int; name : string; public this(n : string) { name = n } public Read(k : int) : int { N + k } public Dispose() : void { System.Console.WriteLine(name + " closed") } } effect One { def one() : int; } W(x : object) : void { System.Console.WriteLine(x) } '
CASES = [
    ('nll-async', '$P$using System.Threading.Tasks; async Run() : Task[int] { let f[Owner] : File = File("a"); let r[Writer] : File = f; r.N = 5; f.N = 6; await Task.Yield(); f.N } Main() : void { W(Run().Result) }', 'a closed|6'),
    ('nll-async-across', '$P$using System.Threading.Tasks; async Run() : Task[int] { let f[Owner] : File = File("a"); let r[Writer] : File = f; r.N = 5; await Task.Yield(); f.N = 6; f.N } Main() : void { W(Run().Result) }', 'a closed|6'),
    ('nll-async-live', '$P$using System.Threading.Tasks; async Run() : Task[int] { let f[Owner] : File = File("a"); let r[Writer] : File = f; await Task.Yield(); f.N = 6; r.N } Main() : void { W(Run().Result) }', '!borrow'),
    ('nll-localfn-later', '$P$Main() : void { let f[Owner] : File = File("a"); let r[Writer] : File = f; def g() { r.N = 3 } f.N = 1; g(); W(f.N) }', '!borrow'),
    ('borrow-call-read', '$P$Main() : void { let f[Owner] : File = File("a"); let r[Reader] : File = f; W(r.Read(2)) }', '2|a closed'),
    ('borrow-call-write-shared', '$P$class C { public mutable N : int; public Bump() : void { N++ } } Main() : void { let c[Owner] : C = C(); let r[Reader] : C = c; r.Bump() }', '!changes its object'),
    ('borrow-call-write-excl', '$P$class C { public mutable N : int; public Bump() : void { N++ } } Main() : void { let c[Owner] : C = C(); let r[Writer] : C = c; r.Bump(); W(c.N) }', '1'),
    ('borrow-call-escape', '$P$module K { public mutable Keep : C; } class C { public Leak() : void { K.Keep = this } } Main() : void { let c[Owner] : C = C(); let r[Writer] : C = c; r.Leak() }', '!keep or return'),
    ('borrow-iface', '$P$interface IUse { Use(f[Reader] : File) : int; } class U : IUse { public Use(f[Reader] : File) : int { f.Read(5) } } Main() : void { let f[Owner] : File = File("a"); def u : IUse = U(); W(u.Use(f)); f.N = 1; W(f.N) }', '5|1|a closed'),
    ('match-owner-shape', '$P$variant Box { | Full { f : File } | Empty } Main() : void { let b[Owner] : Box = Box.Full(File("a")); match (b) { | Box.Full(_) => W(1) | Box.Empty => W(0) } }', '1'),
    ('match-owner-field', '$P$variant Box { | Full { f : File } | Empty } Main() : void { let b[Owner] : Box = Box.Full(File("a")); match (b) { | Box.Full(x) => W(x.Read(3)) | Box.Empty => W(0) } }', '3'),
    ('match-owner-field-escape', '$P$module K { public mutable Keep : File; } variant Box { | Full { f : File } | Empty } Main() : void { let b[Owner] : Box = Box.Full(File("a")); match (b) { | Box.Full(x) => K.Keep = x | Box.Empty => () } }', '!a borrow cannot escape into an unqualified binding or call'),
    ('match-owner-whole', '$P$module K { public mutable Keep : Box; } variant Box { | Full { f : File } | Empty } Main() : void { let b[Owner] : Box = Box.Full(File("a")); match (b) { | x => K.Keep = x } }', '!use an ownership-qualified destination or an immutable snaps'),
    ('match-borrow', '$P$variant Box { | Full { f : File } | Empty } Main() : void { let b[Owner] : Box = Box.Full(File("a")); let r[Reader] : Box = b; match (r) { | Box.Full(_) => W(1) | _ => W(0) } }', '1'),
    ('is-owner', '$P$Main() : void { let f[Owner] : File = File("a"); when (f is File) W(1) }', '1|a closed'),
    ('eq-owner', '$P$Main() : void { let f[Owner] : File = File("a"); W(f == null); W(f.Equals(f)); W(f.GetHashCode() == f.GetHashCode()) }', 'False|True|True|a closed'),
    ('slot-foreach-writer', '$P$Bump(f[Writer] : File) : void { f.N++ } Main() : void { let l[Owner] : System.Collections.Generic.List[File : Writer] = System.Collections.Generic.List(); l.Add(File("a")); l.Add(File("b")); foreach (x in l) Bump(x); W(l[0].N + l[1].N) }', '2'),
    ('list-owner-dispose', '$P$Main() : void { { let l[Owner] : System.Collections.Generic.List[File : Owner] = System.Collections.Generic.List(); l.Add(File("x")); l.Add(File("y")); W(l.Count) } W("after") }', '2|x closed|y closed|after'),
    ('dict-owner-dispose', '$P$Main() : void { { let d[Owner] : System.Collections.Generic.Dictionary[string, File : Owner] = System.Collections.Generic.Dictionary(); d["a"] = File("a"); W(d.Count) } W("after") }', '1|a closed|after'),
    ('list-reader-nodispose', '$P$Main() : void { let f[Owner] : File = File("a"); { let l[Owner] : System.Collections.Generic.List[File : Reader] = System.Collections.Generic.List(); l.Add(f); W(l.Count) } W("after") }', '1|after|a closed'),
    ('region-async', '$P$using System.Threading.Tasks; async Run() : Task[int] { region s { def a = array[40] @ s; await Task.Yield(); a[0] += 2; a[0] } } Main() : void { W(Run().Result) }', '42'),
    ('region-async-no-await', '$P$using System.Threading.Tasks; async Run() : Task[int] { def n = region s { def a = array[40] @ s; a[0] += 2; a[0] }; await Task.Yield(); n } Main() : void { W(Run().Result) }', '42'),
    ('region-lambda-value', '$P$Answer() : int { region s { def a = array[40] @ s; def f = () => a[0] + 2; f() } } Main() : void { W(Answer()) }', '!escape'),
    ('using-owner', '$P$Main() : void { let f[Owner] : File = File("a"); using (f) { W(f.Read(1)) } W("after") }', '1|a closed|after'),
    ('using-owner-named', '$P$Main() : void { let f[Owner] : File = File("a"); using (g = f) { W(g.Read(2)) } W("after") }', '2|a closed|after'),
    ('using-owner-after', '$P$Main() : void { let f[Owner] : File = File("a"); using (f) { W(1) } W(f.N) }', '!moved'),
    ('using-owner-move-inside', '$P$Take(f[Owner] : File) : void { W(f.N) } Main() : void { let f[Owner] : File = File("a"); using (f) { Take(f) } }', '!using'),
    ('using-owner-throw', '$P$Main() : void { let f[Owner] : File = File("a"); try { using (f) { throw System.Exception("x") } } catch { | _ => W("caught") } }', 'a closed|caught'),
    ('using-plain', 'Main() : void { using (s = System.IO.MemoryStream()) { System.Console.WriteLine(s.Length) } }', '0'),
    ('fresh-result', '$P$Make() : File { File("m") } Main() : void { { let f[Owner] : File = Make(); W(f.Read(1)) } W("after") }', '1|m closed|after'),
    ('fresh-result-local', '$P$Make() : File { def f = File("m"); f.N = 4; f } Main() : void { { let f[Owner] : File = Make(); W(f.N) } W("after") }', '4|m closed|after'),
    ('fresh-result-kept', '$P$module K { public mutable Keep : File; } Make() : File { def f = File("m"); K.Keep = f; f } Main() : void { let f[Owner] : File = Make(); W(f.N) }', '!fresh'),
    ('fresh-result-static', '$P$module K { public Keep : File = File("k"); } Get() : File { K.Keep } Main() : void { let f[Owner] : File = Get(); W(f.N) }', '!fresh'),
    ('owned-struct', '$P$[Record] struct S { public A : int; } Main() : void { let s[Owner] : S = S(); W(s.A) }', '0'),
    ('closure-borrow', '$P$Main() : void { let f[Owner] : File = File("a"); let r[Reader] : File = f; def g = () => r.Read(1); W(g()); f.N = 3; W(f.N) }', '1|3|a closed'),
    ('closure-borrow-live', '$P$Main() : void { let f[Owner] : File = File("a"); let r[Reader] : File = f; def g = () => r.Read(1); f.N = 3; W(g()) }', '!borrow'),
    ('closure-borrow-escape', '$P$module K { public mutable Keep : void -> int; } Main() : void { let f[Owner] : File = File("a"); let r[Reader] : File = f; def g = () => r.Read(1); K.Keep = g }', '!a borrow cannot escape into an unqualified binding or call'),
    ('closure-borrow-writer', '$P$Main() : void { let f[Owner] : File = File("a"); let r[Writer] : File = f; def g = () => { r.N += 2 }; g(); g(); W(f.N) }', '4|a closed'),
    ('eff-in-iterator', '$P$Gen() : System.Collections.Generic.IEnumerable[int] { yield perform One.one(); yield 2 } Main() : void { W(handle { mutable s = 0; foreach (x in Gen()) s += x; s } with { One.one(resume) => resume(40) }) }', '42'),
    ('eff-in-map', '$P$Main() : void { W(handle { [1, 2].Map(x => x + perform One.one()).FoldLeft(0, _ + _) } with { One.one(resume) => resume(10) }) }', '23'),
    ('eff-in-dotnet-delegate', '$P$Main() : void { W(handle { mutable s = 0; def l = System.Collections.Generic.List([1, 2]); l.ForEach(x => s += x + perform One.one()); s } with { One.one(resume) => resume(10) }) }', '23'),
    ('eff-in-map-abort', '$P$Main() : void { W(handle { [1, 2].Map(x => x + perform One.one()).FoldLeft(0, _ + _) } with { One.one(resume) => 7 }) }', '7'),
    ('eff-in-async', '$P$using System.Threading.Tasks; async Run() : Task[int] { await Task.Yield(); perform One.one() } Main() : void { W(handle { Run().Result } with { One.one(resume) => resume(1) }) }', '1'),
    ('eff-async-stream', '$P$using System.Threading.Tasks; async Gen() : System.Collections.Generic.IAsyncEnumerable[int] { yield perform One.one() } Main() : void { W(handle { def e = Gen().GetAsyncEnumerator(); _ = e.MoveNextAsync().AsTask().Result; e.Current } with { One.one(resume) => resume(5) }) }', '5'),
    ('eff-iterator-no-handler', '$P$Gen() : System.Collections.Generic.IEnumerable[int] { yield perform One.one() } Main() : void { try { foreach (x in Gen()) W(x) } catch { | e is System.InvalidOperationException => W(e.Message) } }', 'Unhandled effect: One.one is performed where no handler of it is active'),
    ('static-owner', '$P$module K { public mutable Keep : File; } Main() : void { let f[Owner] : File = File("a"); K.Keep = f; W(K.Keep.N) }', '!use an ownership-qualified destination or an immutable snaps'),
    ('script-owner', 'rule Owner { owned; } rule Reader { shared; } rule Writer { exclusive; } class File : System.IDisposable { public mutable N : int; name : string; public this(n : string) { name = n } public Read(k : int) : int { N + k } public Dispose() : void { System.Console.WriteLine(name + " closed") } } let f[Owner] : File = File("s"); System.Console.WriteLine(f.Read(1));', '1|s closed'),
    ('field-owner-assign', '$P$class Box { public let Keep[Owner] : File = File("b"); } Main() : void { def b = Box(); let f[Owner] : File = File("a"); b.Keep = f; W(b.Keep.N) }', 'b closed|0'),
    ('static-owner-assign', '$P$module K { public let Keep[Owner] : File = File("k"); } Main() : void { let f[Owner] : File = File("a"); K.Keep = f; W(K.Keep.N) }', 'k closed|0'),
    ('static-owner-assign-fresh', '$P$module K { public let Keep[Owner] : File = null; } Main() : void { K.Keep = File("a"); K.Keep = File("c"); W(K.Keep.N) }', 'a closed|0'),
    ('static-owner-use-after', '$P$module K { public let Keep[Owner] : File = null; } Main() : void { let f[Owner] : File = File("a"); K.Keep = f; W(f.N) }', '!moved'),
    ('owned-box-assign', '$P$class Box { public let Keep[Owner] : File = File("b"); } Main() : void { { let b[Owner] : Box = Box(); let f[Owner] : File = File("a"); b.Keep = f; W(b.Keep.N) } W("end") }', 'b closed|0|a closed|end'),
    # a borrow last used in an `if`/`match` test ends before the branches; with effects, async and iterators
    ('test-if-test-only', '$P$Main() : void { let f[Owner] : File = File("a"); let r[Reader] : File = f; if (r.N == 0) { let w[Writer] : File = f; w.N = 5; W(w.N) } else W(1) }', '5|a closed'),
    ('test-when-test-only', '$P$Main() : void { let f[Owner] : File = File("a"); let r[Reader] : File = f; when (r.N == 0) { let w[Writer] : File = f; w.N = 5; W(w.N) } }', '5|a closed'),
    ('test-if-used-in-branch', '$P$Main() : void { let f[Owner] : File = File("a"); let r[Reader] : File = f; if (r.N == 0) { let w[Writer] : File = f; w.N = 5; W(w.N); W(r.N) } else W(1) }', '!a shared borrow is still active'),
    ('test-if-used-in-other-branch', '$P$Main() : void { let f[Owner] : File = File("a"); let r[Reader] : File = f; if (r.N == 0) { let w[Writer] : File = f; w.N = 5; W(w.N) } else W(r.N) }', '!a shared borrow is still active'),
    ('test-if-used-after', '$P$Main() : void { let f[Owner] : File = File("a"); let r[Reader] : File = f; if (r.N == 0) { let w[Writer] : File = f; w.N = 5; W(w.N) } else W(1); W(r.N) }', '!a shared borrow is still active'),
    ('test-if-local-fn-in-branch', '$P$Main() : void { let f[Owner] : File = File("a"); let r[Reader] : File = f; def peek() { r.N } if (r.N == 0) { let w[Writer] : File = f; w.N = 5; W(w.N); W(peek()) } else W(1) }', '!a shared borrow is still active'),
    ('test-while-test', '$P$Main() : void { let f[Owner] : File = File("a"); let r[Reader] : File = f; while (r.N < 3) { let w[Writer] : File = f; w.N = 5; W(w.N) } }', '!a shared borrow is still active'),
    ('test-match-subject-only', '$P$Main() : void { let f[Owner] : File = File("a"); let r[Reader] : File = f; match (r.N) { | 0 => let w[Writer] : File = f; w.N = 5; W(w.N) | _ => W(1) } }', '5|a closed'),
    ('test-match-guard-uses', '$P$Main() : void { let f[Owner] : File = File("a"); let r[Reader] : File = f; match (r.N) { | n when n == r.N => let w[Writer] : File = f; w.N = 5; W(w.N) | _ => W(1) } }', '!a shared borrow is still active'),
    ('test-match-binding-borrows', '$P$class Box { public mutable F : File = File("b"); } Main() : void { let b[Owner] : Box = Box(); let r[Reader] : Box = b; match (r) { | x => let w[Writer] : Box = b; w.F = File("c"); W(x.F.N) } }', '!a borrow cannot escape'),
    ('test-match-field-binding', '$P$variant V { | A { f : File } } Main() : void { let v[Owner] : V = V.A(File("a")); let r[Reader] : V = v; match (r) { | V.A(g) => let w[Writer] : V = v; _ = w; W(g.N) } }', '!a shared borrow is still active'),
    ('test-nested-block-if', '$P$Main() : void { let f[Owner] : File = File("a"); let r[Reader] : File = f; when (true) { W(0); if (r.N == 0) { let w[Writer] : File = f; w.N = 5; W(w.N) } else W(1) } }', '0|5|a closed'),
    ('test-branch-last-use', '$P$Main() : void { def k = 1; let f[Owner] : File = File("a"); let r[Reader] : File = f; if (k == 1) { W(r.N); let w[Writer] : File = f; w.N = 5; W(w.N) } else W(1) }', '0|5|a closed'),
    ('test-branch-last-use-other-reads', '$P$Main() : void { def k = 1; let f[Owner] : File = File("a"); let r[Reader] : File = f; if (k == 1) { W(r.N); let w[Writer] : File = f; w.N = 5; W(w.N) } else W(1); W(r.N) }', '!a shared borrow is still active'),
    ('test-try-catch-uses', '$P$Main() : void { let f[Owner] : File = File("a"); let r[Reader] : File = f; try { if (r.N == 0) { let w[Writer] : File = f; w.N = 5; W(w.N) } else W(1) } catch { | _ => W(r.N) } }', '!a shared borrow is still active'),
    ('test-cond-perform-multishot', '$P$Work() : int { let f[Owner] : File = File("a"); let r[Reader] : File = f; if (r.N + perform One.one() == 1) { let w[Writer] : File = f; w.N = 5; W(w.N); 0 } else 1 } Main() : void { W(handle { Work() } with { One.one(resume) => resume(1) + resume(1) }) }', '!plain `resume'),
    ('test-cond-perform-oneshot', '$P$Work() : int { let f[Owner] : File = File("a"); let r[Reader] : File = f; if (r.N + perform One.one() == 1) { let w[Writer] : File = f; w.N = 5; W(w.N); 0 } else 1 } Main() : void { W(handle { Work() } with { One.one(resume[Owner]) => resume(1) }) }', '5|a closed|0'),
    ('test-branch-perform-multishot', '$P$Work() : int { let f[Owner] : File = File("a"); let r[Reader] : File = f; if (r.N == 0) { let w[Writer] : File = f; w.N = 5; W(w.N); perform One.one() } else 1 } Main() : void { W(handle { Work() } with { One.one(resume) => resume(1) + resume(1) }) }', '!plain `resume'),
    ('test-handle-body-if', '$P$Main() : void { let f[Owner] : File = File("a"); let r[Reader] : File = f; W(handle { if (r.N + perform One.one() == 1) { let w[Writer] : File = f; w.N = 5; W(w.N); 0 } else 1 } with { One.one(resume[Owner]) => resume(1) }) }', '!a shared borrow is still active'),
    ('test-iterator-cond', '$P$Gen() : System.Collections.Generic.IEnumerable[int] { let f[Owner] : File = File("a"); let r[Reader] : File = f; if (r.N == 0) { let w[Writer] : File = f; w.N = 5; yield w.N } else yield 1 } Main() : void { foreach (x in Gen()) W(x) }', '5|a closed'),
    ('test-async-cond', 'using System.Threading.Tasks; $P$async Run() : Task[int] { let f[Owner] : File = File("a"); let r[Reader] : File = f; if (r.N == 0) { await Task.Yield(); let w[Writer] : File = f; w.N = 5; w.N } else 1 } Main() : void { W(Run().Result) }', 'a closed|5'),
    ('test-async-cond-await', 'using System.Threading.Tasks; $P$async Run() : Task[int] { let f[Owner] : File = File("a"); let r[Reader] : File = f; if (r.N + await Task.FromResult(0) == 0) { let w[Writer] : File = f; w.N = 5; w.N } else 1 } Main() : void { W(Run().Result) }', 'a closed|5'),
    ('test-iterator-cond-perform', '$P$Gen() : System.Collections.Generic.IEnumerable[int] { let f[Owner] : File = File("a"); let r[Reader] : File = f; if (r.N + perform One.one() == 1) { let w[Writer] : File = f; w.N = 5; yield w.N } else yield 1 } Main() : void { W(handle { def l = System.Collections.Generic.List(Gen()); l[0] } with { One.one(resume) => resume(1) }) }', 'a closed|5'),
    # a handler resuming more than once runs the rest again, as a loop runs its body: what is live after the call and
    # changed later (moved, dropped, written through another name) needs `resume[Owner]`, nothing else does
    ('replay-shared-read', '$P$Work(f[Reader] : File) : int { let r[Reader] : File = f; def n = perform One.one(); r.N + n } Main() : void { let f[Owner] : File = File("a"); W(handle { Work(f) } with { One.one(resume) => resume(1) + resume(2) }) }', '3|a closed'),
    ('replay-local-reader', '$P$Work() : int { let f[Owner] : File = File("a"); let r[Reader] : File = f; def k = r.N; def n = perform One.one(); k + n } Main() : void { W(handle { Work() } with { One.one(resume) => resume(1) + resume(2) }) }', '!plain `resume'),
    ('replay-local-dead-borrow', '$P$Main() : void { let f[Owner] : File = File("a"); W(handle { let r[Reader] : File = f; def k = r.N; def n = perform One.one(); k + n } with { One.one(resume) => resume(1) + resume(2) }) }', '3|a closed'),
    ('replay-local-live-read', '$P$Main() : void { let f[Owner] : File = File("a"); W(handle { let r[Reader] : File = f; def n = perform One.one(); r.N + n } with { One.one(resume) => resume(1) + resume(2) }) }', '3|a closed'),
    ('replay-write-then-read', '$P$Main() : void { let f[Owner] : File = File("a"); W(handle { let r[Reader] : File = f; if (r.N + perform One.one() < 10) { let w[Writer] : File = f; w.N = 20; 0 } else 1 } with { One.one(resume) => resume(1) + resume(2) }) }', '!plain `resume'),
    ('replay-move-after', '$P$Take(x[Owner] : File) : void { _ = x } Main() : void { let f[Owner] : File = File("a"); W(handle { def n = perform One.one(); Take(f); n } with { One.one(resume) => resume(1) + resume(2) }) }', '!plain `resume'),
    ('replay-owner-inside', '$P$Main() : void { W(handle { let g[Owner] : File = File("g"); def n = perform One.one(); g.N + n } with { One.one(resume) => resume(1) + resume(2) }) }', '!plain `resume'),
    ('replay-owner-inside-oneshot', '$P$Main() : void { W(handle { let g[Owner] : File = File("g"); def n = perform One.one(); g.N + n } with { One.one(resume[Owner]) => resume(1) }) }', 'g closed|1'),
    ('replay-exclusive-self', '$P$Main() : void { let f[Owner] : File = File("a"); W(handle { let w[Writer] : File = f; def n = perform One.one(); w.N = w.N + n; w.N } with { One.one(resume) => resume(1) + resume(2) }) }', '4|a closed'),
    ('replay-exclusive-other-read', '$P$Main() : void { let f[Owner] : File = File("a"); W(handle { let w[Writer] : File = f; def n = perform One.one(); w.N = n; f.N } with { One.one(resume) => resume(1) + resume(2) }) }', '!plain `resume'),
    ('replay-callee-owner', '$P$Work() : int { let g[Owner] : File = File("g"); def n = perform One.one(); g.N + n } Main() : void { W(handle { Work() } with { One.one(resume) => resume(1) + resume(2) }) }', '!plain `resume'),
    ('replay-callee-borrow-param', '$P$Work(f[Reader] : File) : int { def n = perform One.one(); f.N + n } Main() : void { let f[Owner] : File = File("a"); W(handle { Work(f) } with { One.one(resume) => resume(1) + resume(2) }) }', '3|a closed'),
    ('replay-callee-then-move', '$P$Take(x[Owner] : File) : void { _ = x } Work(f[Reader] : File) : int { def n = perform One.one(); f.N + n } Main() : void { let f[Owner] : File = File("a"); W(handle { def k = Work(f); Take(f); k } with { One.one(resume) => resume(1) + resume(2) }) }', '!plain `resume'),
    ('replay-leaves-method', '$P$Work() : int \\ One { let f[Owner] : File = File("a"); let r[Reader] : File = f; def k = r.N; def n = perform One.one(); k + n } Main() : void { W(handle { Work() } with { One.one(resume) => resume(1) + resume(2) }) }', '!plain `resume'),
    ('replay-nested-handles', '$P$effect Two { def two() : int; } Main() : void { let f[Owner] : File = File("a"); W(handle { handle { let r[Reader] : File = f; def n = perform One.one(); r.N + n } with { Two.two(resume) => resume(0) } } with { One.one(resume) => resume(1) + resume(2) }) }', '3|a closed'),
    ('replay-inner-writes-outer-answers', '$P$effect Two { def two() : int; } Main() : void { let f[Owner] : File = File("a"); W(handle { def x = handle { let r[Reader] : File = f; def n = perform One.one(); r.N + n } with { Two.two(resume) => resume(0) }; let w[Writer] : File = f; w.N = 9; x } with { One.one(resume) => resume(1) + resume(2) }) }', '!plain `resume'),
    # a borrow of an ordinary variable keeps it from changing (shared) or from being reached another way (exclusive)
    ('plain-write-while-reader', '$P$Main() : void { mutable g = File("a"); let r[Reader] : File = g; g.N = 7; W(r.N) }', '!it cannot change'),
    ('plain-closure-write-while-reader', '$P$Main() : void { mutable g = File("a"); let r[Reader] : File = g; def set() { g.N = 7 } set(); W(r.N) }', '!it cannot change'),
    ('plain-lambda-write-while-reader', '$P$Main() : void { mutable g = File("a"); def set = () => { g.N = 7 }; let r[Reader] : File = g; set(); W(r.N) }', '!it cannot change'),
    ('plain-copy-write', '$P$Main() : void { mutable g = File("a"); def h = g; let r[Reader] : File = g; h.N = 7; W(r.N) }', '!it cannot change'),
    ('plain-field-alias-write', '$P$class Box { public mutable F : File; } Main() : void { mutable g = File("a"); def b = Box(); b.F = g; let r[Reader] : File = g; b.F.N = 7; W(r.N) }', '!it cannot change'),
    ('plain-rebind', '$P$Main() : void { mutable g = File("a"); let r[Reader] : File = g; g = File("b"); W(r.N) }', '!it cannot change'),
    ('plain-pass-to-call', '$P$Set(x : File) : void { x.N = 7 } Main() : void { mutable g = File("a"); let r[Reader] : File = g; Set(g); W(r.N) }', '!it cannot change'),
    ('plain-writer-then-read', '$P$Main() : void { mutable g = File("a"); let w[Writer] : File = g; W(g.N); w.N = 3 }', '!borrowed exclusively'),
    ('plain-reader-then-writer', '$P$Main() : void { mutable g = File("a"); let r[Reader] : File = g; let w[Writer] : File = g; w.N = 3; W(r.N) }', '!it cannot change'),
    ('plain-write-after-last-use', '$P$Main() : void { mutable g = File("a"); let r[Reader] : File = g; W(r.N); g.N = 7; W(g.N) }', '0|7'),
    ('plain-read-while-reader', '$P$Main() : void { mutable g = File("a"); let r[Reader] : File = g; W(g.N + r.N) }', '0'),
    ('plain-tostring-while-reader', '$P$Main() : void { mutable g = File("a"); let r[Reader] : File = g; W(g.ToString() == null); W(r.N) }', 'False|0'),
    ('plain-writer-writes', '$P$Main() : void { mutable g = File("a"); let w[Writer] : File = g; w.N = 3; W(g.N) }', '3'),
    ('plain-other-object', '$P$Main() : void { mutable g = File("a"); mutable h = File("b"); let r[Reader] : File = g; h.N = 7; W(r.N + h.N) }', '7'),
    ('plain-reader-param', '$P$Show(x[Reader] : File) : int { x.N } Main() : void { mutable g = File("a"); let r[Reader] : File = g; W(Show(r) + g.N) }', '0'),
    ('classic-no-borrow', '$P$Main() : void { mutable g = File("a"); def h = g; h.N = 7; g.N = 8; W(h.N) }', '8'),
    ('plain-if-test', '$P$Main() : void { mutable g = File("a"); let r[Reader] : File = g; if (r.N == 0) { g.N = 5; W(g.N) } else W(1) }', '5'),
    # a handler clause runs as a call where what it answers is performed: checked against each such call
    ('clause-writes-borrowed', '$P$Main() : void { let f[Owner] : File = File("a"); W(handle { let r[Reader] : File = f; def n = perform One.one(); r.N + n } with { One.one(resume) => { let w[Writer] : File = f; w.N = 7; resume(1) } }) }', '!is borrowed there'),
    ('clause-writes-plain', '$P$Main() : void { mutable g = File("a"); W(handle { let r[Reader] : File = g; def n = perform One.one(); r.N + n } with { One.one(resume) => { g.N = 7; resume(1) } }) }', '!is borrowed there'),
    ('clause-moves-resumes', '$P$Take(x[Owner] : File) : void { _ = x } Main() : void { let f[Owner] : File = File("a"); W(handle { def n = perform One.one(); n } with { One.one(resume) => { Take(f); resume(1) } }) }', '!resumes cannot move'),
    ('clause-reads-while-writer', '$P$Main() : void { let f[Owner] : File = File("a"); W(handle { let w[Writer] : File = f; def n = perform One.one(); w.N = n; w.N } with { One.one(resume) => { W(f.N); resume(1) } }) }', '!borrowed exclusively there'),
    ('clause-after-resume-moved', '$P$Take(x[Owner] : File) : void { _ = x } Main() : void { let f[Owner] : File = File("a"); W(handle { def n = perform One.one(); Take(f); n } with { One.one(resume[Owner]) => { def v = resume(1); W(f.N); v } }) }', '!may be moved'),
    ('clause-callee-performs', '$P$Work() : int { perform One.one() } Main() : void { let f[Owner] : File = File("a"); W(handle { let r[Reader] : File = f; def x = Work(); r.N + x } with { One.one(resume) => { let w[Writer] : File = f; w.N = 7; resume(1) } }) }', '!is borrowed there'),
    ('clause-after-last-use', '$P$Main() : void { let f[Owner] : File = File("a"); W(handle { let r[Reader] : File = f; def k = r.N; def n = perform One.one(); k + n } with { One.one(resume) => { let w[Writer] : File = f; w.N = 7; resume(1) } }); W(f.N) }', '1|7|a closed'),
    ('clause-reads-shared', '$P$Main() : void { let f[Owner] : File = File("a"); W(handle { let r[Reader] : File = f; def n = perform One.one(); r.N + n } with { One.one(resume) => resume(f.N + 1) }) }', '1|a closed'),
    ('clause-writes-free', '$P$Main() : void { let f[Owner] : File = File("a"); W(handle { def n = perform One.one(); n + f.N } with { One.one(resume) => { let w[Writer] : File = f; w.N = 5; resume(1) } }) }', '6|a closed'),
    ('clause-reads-before-resume-body-moves', '$P$Take(x[Owner] : File) : void { _ = x } Main() : void { let f[Owner] : File = File("a"); W(handle { def n = perform One.one(); Take(f); n } with { One.one(resume[Owner]) => { W(f.N); resume(1) } }) }', '0|a closed|1'),
    ('clause-moves-aborts', '$P$Take(x[Owner] : File) : void { _ = x } Main() : void { let f[Owner] : File = File("a"); W(handle { def n = perform One.one(); n } with { One.one(resume) => { Take(f); 0 } }) }', 'a closed|0'),
    ('clause-moves-aborts-use-after', '$P$Take(x[Owner] : File) : void { _ = x } Main() : void { let f[Owner] : File = File("a"); W(handle { def n = perform One.one(); n } with { One.one(resume) => { Take(f); 0 } }); W(f.N) }', '!moved'),
    ('clause-non-performing-call', '$P$Other() : int { 3 } Main() : void { let f[Owner] : File = File("a"); W(handle { let r[Reader] : File = f; def k = r.N + Other(); def n = perform One.one(); k + n } with { One.one(resume) => { let w[Writer] : File = f; w.N = 7; resume(1) } }) }', '4|a closed'),
    ('clause-multishot-writes-free', '$P$Main() : void { let f[Owner] : File = File("a"); W(handle { def n = perform One.one(); n } with { One.one(resume) => { let w[Writer] : File = f; w.N = w.N + 1; resume(f.N) + resume(f.N) } }) }', '2|a closed'),
    ('clause-write-between-resumes', '$P$Main() : void { let f[Owner] : File = File("a"); W(handle { let r[Reader] : File = f; def n = perform One.one(); r.N + n } with { One.one(resume) => { def a = resume(1); let w[Writer] : File = f; w.N = 7; a + resume(2) } }) }', '!is borrowed there'),
    ('clause-write-after-oneshot-resume', '$P$Main() : void { let f[Owner] : File = File("a"); W(handle { let r[Reader] : File = f; def n = perform One.one(); r.N + n } with { One.one(resume[Owner]) => { def a = resume(1); let w[Writer] : File = f; w.N = 7; a } }); W(f.N) }', '1|7|a closed'),
]

def run(case):
    name, source, expected = case
    source = source.replace('$P$', P)
    with tempfile.TemporaryDirectory(prefix='nemerle-interactions-') as directory:
        work = pathlib.Path(directory)
        shutil.copy2(T / 'Nemerle.dll', work / 'Nemerle.dll')
        (work / 'main.n').write_text(source)
        exe = work / 'main.exe'
        compiled = subprocess.run([str(T / 'ncc'), '-no-color', '-out:' + str(exe), str(work / 'main.n')], capture_output=True, text=True, cwd=work, timeout=600)
        text = compiled.stdout + compiled.stderr
        if 'internal compiler error' in text.lower(): return name, False, 'compiler crash: ' + text[-400:]
        if compiled.returncode != 0 or not exe.exists():
            if expected.startswith('!') and expected[1:] in text: return name, True, ''
            return name, False, 'compile: ' + text[-400:]
        if expected.startswith('!'): return name, False, 'compiled, but expected an error: ' + expected[1:]
        ran = subprocess.run(['dotnet', str(exe)], capture_output=True, text=True, cwd=work, timeout=120)
        out = (ran.stdout + ran.stderr).strip().replace('\n', '|')
        return name, out == expected, 'output ' + repr(out) + ', expected ' + repr(expected)

selected = [case for case in CASES if not args.case or case[0] in args.case]
failed = 0
with cf.ThreadPoolExecutor(8) as pool:
    for name, passed, detail in pool.map(run, selected):
        if not passed:
            failed += 1
            print('FAIL: ' + name + ': ' + detail)
if failed: sys.exit(1)
print('PASS: %d feature interactions compile, run and refuse as expected' % len(selected))
