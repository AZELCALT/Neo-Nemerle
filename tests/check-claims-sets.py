#!/usr/bin/env python3
"""What a claim knows of sets kept as lists, of loops that fill them, and of objects by another name (proof_facts.n). Every file is
compiled once: each line that ends with `// refused' says something wrong and must be refused, and nothing else may be."""
import argparse, concurrent.futures, pathlib, re, shutil, subprocess, sys, tempfile
p = argparse.ArgumentParser(); p.add_argument('--toolchain', required=True); p.add_argument('--references'); o = p.parse_args()
tc = pathlib.Path(o.toolchain).resolve(); refs = pathlib.Path(o.references).resolve() if o.references else tc / 'references'
USING = 'using Nemerle.Collections;\nusing Nemerle.Imperative;\n'
# the locks a stretch of code may still take (as in lock_planning.n)
LOCKS = r'''
public sealed class Var { public Name : string; public this(n : string) { Name = n } }
public variant LockRoot
{
  | Local { value : Var }
  | This
  | Owner { name : string; type : object }
  | Incoming

  public Same(other : LockRoot) : bool
  {
    match((this,other))
    {
      | (Local(a),Local(b)) => a == b
      | (This,This) | (Incoming,Incoming) => true
      | (Owner(a,_),Owner(b,_)) => a==b
      | _ => false
    }
  }
}

public sealed class LockSet
{
  public Roots : list[LockRoot];
  public Unknown : bool;
  fact { Roots.ForAll(r => r != null) }
  public this(roots : list[LockRoot], unknown : bool) { assume { roots != null && roots.ForAll(r => r != null) }; Roots=roots; Unknown=unknown; }

  public Has(root : LockRoot) : bool { Roots.Exists(known=>known.Same(root)) }
  public Add(root : LockRoot) : LockSet
  {
    if(root==null) LockSet(Roots,true) else if(Has(root)) this else LockSet(root::Roots,Unknown)
  }
  public Without(root : LockRoot) : LockSet { LockSet(Roots.Filter(known => !known.Same(root)),Unknown) }
  public Join(other : LockSet) : LockSet
  {
    mutable result=if(other.Unknown && !Unknown) LockSet(Roots,true) else this;
    foreach(root in other.Roots) result=result.Add(root);
    result
  }
  public Covers(other : LockSet) : bool { (Unknown || !other.Unknown) && other.Roots.ForAll(Has) }
}
'''
FILES = {
    'locks_join': LOCKS.replace('result=result.Add(root);\n', 'result=result.Add(root);\n    fact { result.Covers(this) };\n    fact { result.Covers(other) };\n') + r'''module Claims
{
  public join_unknown(s : LockSet, o : LockSet) : void { when (s == null || o == null) return; fact { s.Join(o).Unknown || !(s.Unknown || o.Unknown) } }
  public join_covers_this(s : LockSet, o : LockSet) : void { when (s == null || o == null) return; fact { s.Join(o).Covers(s) } }
  public join_covers_other(s : LockSet, o : LockSet) : void { when (s == null || o == null) return; fact { s.Join(o).Covers(o) } }
  public join_false(s : LockSet, o : LockSet) : void { when (s == null || o == null) return; fact { o.Covers(s.Join(o)) } } // refused
}
''',
    'loops': LOCKS + r'''module Claims
{
  public loop(s : LockSet, o : LockSet) : void { when (s == null || o == null) return; mutable result = s; foreach (root in o.Roots) { result = result.Add(root); fact { result != null && result.Covers(s) } } }
  public loop_u(s : LockSet, o : LockSet) : void { when (s == null || o == null) return; mutable result = s; foreach (root in o.Roots) { result = result.Add(root); fact { result.Unknown == s.Unknown } } fact { result.Unknown == s.Unknown } }
  public loop_o(s : LockSet, o : LockSet) : void { when (s == null || o == null) return; mutable result = s; foreach (root in o.Roots) result = result.Add(root); fact { o.Roots.ForAll(r => result.Has(r)) } }
  public loop_n(o : LockSet) : void { when (o == null) return; mutable n = 0; foreach (root in o.Roots) { n = if (root != null) 1 else 0 }; fact { n >= 0 } }
  public loop_all(s : LockSet, o : LockSet) : void { when (s == null || o == null) return; mutable result = s; foreach (root in o.Roots) result = result.Add(root); fact { result.Unknown == s.Unknown }; fact { result.Covers(s) }; }
  public loop_bad(s : LockSet, o : LockSet) : void { when (s == null || o == null) return; mutable result = s; foreach (root in o.Roots) result = result.Add(root); fact { o.Covers(result) } } // refused
  public mono(a : LockSet, s : LockSet, r : LockRoot) : void { when (a == null || s == null || r == null) return; when (a.Covers(s)) { fact { a.Add(r).Covers(s) }; } }
  public mono3(a : LockSet, s : LockSet, r : LockRoot) : void { when (a == null || s == null || r == null) return; def b = LockSet(r :: a.Roots, a.Unknown); when (s.Roots.ForAll(x => a.Has(x))) { fact { s.Roots.ForAll(x => b.Has(x)) }; } }
}
''',
    'locks': LOCKS + r'''module Claims
{
  public same_self(r : LockRoot) : void { when (r == null) return; fact { r.Same(r) } }
  public Same1(r : LockRoot) : bool { r == null || r.Same(r) } property { Same1(r) }
  public same_sym(a : LockRoot, b : LockRoot) : void { when (a == null || b == null) return; fact { a.Same(b) == b.Same(a) } }
  public same_trans(a : LockRoot, b : LockRoot, c : LockRoot) : void { when (a == null || b == null || c == null) return; when (a.Same(b) && b.Same(c)) { fact { a.Same(c) }; } }
  public same_false(a : LockRoot, b : LockRoot) : void { when (a == null || b == null) return; fact { a.Same(b) } } // refused
  public add_null(s : LockSet) : void { when (s == null) return; fact { s.Add(null).Unknown } }
  public add_has(s : LockSet, r : LockRoot) : void { when (s == null || r == null) return; fact { s.Add(r).Has(r) } }
  public add_keeps(s : LockSet, r : LockRoot, q : LockRoot) : void { when (s == null || r == null) return; when (q != null && s.Has(q)) { fact { s.Add(r).Has(q) }; } }
  public add_unknown(s : LockSet, r : LockRoot) : void { when (s == null || r == null) return; fact { s.Add(r).Unknown == s.Unknown } }
  public add_covers(s : LockSet, r : LockRoot) : void { when (s == null || r == null) return; fact { s.Add(r).Covers(s) } }
  public add_false(s : LockSet, r : LockRoot, q : LockRoot) : void { when (s == null || r == null) return; when (q != null) { fact { s.Add(r).Has(q) }; } } // refused
  public without(s : LockSet, r : LockRoot) : void { when (s == null || r == null) return; fact { !s.Without(r).Has(r) } }
  public without_keeps(s : LockSet, r : LockRoot, q : LockRoot) : void { when (s == null || r == null) return; when (q != null && s.Has(q) && !q.Same(r)) { fact { s.Without(r).Has(q) }; } }
  public without_covers(s : LockSet, r : LockRoot) : void { when (s == null || r == null) return; fact { s.Covers(s.Without(r)) } }
  public without_false(s : LockSet, r : LockRoot) : void { when (s == null || r == null) return; fact { s.Without(r).Covers(s) } } // refused
  public covers_self(s : LockSet) : void { when (s == null) return; fact { s.Covers(s) } }
  public covers_trans(a : LockSet, b : LockSet, c : LockSet) : void { when (a == null || b == null || c == null) return; when (a.Covers(b) && b.Covers(c)) { fact { a.Covers(c) }; } }
  public covers_has(s : LockSet, o : LockSet, r : LockRoot) : void { when (s == null || r == null) return; when (o != null && s.Covers(o) && o.Has(r)) { fact { s.Has(r) }; } }
}
''',
    'locks_equals': LOCKS.replace('public sealed class Var { public Name : string; public this(n : string) { Name = n } }', '''public class Var : System.IEquatable[Var] { id : int; public this(n : int) { id = n } public Equals(other : Var) : bool implements System.IEquatable[Var].Equals { id == other.id } public override Equals(o : object) : bool { | v is Var => Equals(v) | _ => false } public override GetHashCode() : int { id } }''').replace('=> a == b', '=> a.Equals(b)'),
    'this_again': r'''public sealed class P
{
  public U : bool;
  public N : int;
  public this(u : bool, n : int) { U = u; N = n }
  public Ge(o : P) : bool { U || !o.U }
  public A() : void { def r = this; fact { r.U == this.U } }
  public B() : void { def r = this; fact { r.Ge(this) } }
  public C() : void { def r = this; fact { this.Ge(r) } }
  public D() : void { def r = this; fact { r.N == N } }
}
public class Q
{
  public mutable N : int;
  public this() { }
  public Set(n : int) : void { N = n }
  public B() : void { N = 1; def r = this; r.N = 2; fact { N == 2 } }
  public BadA() : void { N = 1; def r = this; r.Set(2); fact { N == 1 } } // refused
  public BadB() : void { N = 1; def r = this; r.N = 2; fact { N == 1 } } // refused
  public BadC(o : Q) : void { N = 1; def r = if (o.N > 3) this else o; r.Set(2); fact { N == 1 } } // refused
  public BadD(o : Q) : void { N = 1; def r = if (o.N > 3) this else o; r.Set(2); fact { N == 2 } } // refused
}
''',
    'new_objects': r'''public sealed class A1
{
  public L : list[int];
  public N : int;
  public this(l : list[int], n : int) { L = l; N = n }
  public A(x : int) : void { def p = A1(x :: L, 3); fact { p.N == 3 } }
  public B(x : int) : void { def p = A1(x :: L, 3); fact { p.L.Exists(y => y == x) } }
}
public sealed class A2
{
  public L : list[int];
  public N : int;
  fact { N >= 0 }
  public this(l : list[int], n : int) { assume { n >= 0 }; L = l; N = n }
  public A(x : int) : void { def p = A2(x :: L, 3); fact { p.N == 3 } }
  public B(x : int) : void { def p = A2(x :: L, 3); fact { p.L.Exists(y => y == x) } }
  public Add(x : int) : A2 { A2(x :: L, N) }
  public C(x : int) : void { def p = Add(x); fact { p.L.Exists(y => y == x) } }
  public D(x : int) : void { def p = this.Add(x); fact { p.N == N } }
  public E(q : A2, x : int) : void { def p = q.Add(x); fact { p.N == q.N } }
  public F(q : A2, x : int) : void { def p = q.Add(x); fact { p.L.Exists(y => y == x) } }
  public G(x : int) : void { mutable p = this; p = p.Add(x); fact { p.L.Exists(y => y == x) } }
  public H(x : int, b : bool) : void { mutable p = this; when (b) p = p.Add(x); fact { !b || p.L.Exists(y => y == x) } }
  public I(x : int, n : int) : void { mutable p = this; for (mutable i = 0; i < n; i++) { p = p.Add(x); fact { p.L.Exists(y => y == x) } } }
  public Bad(x : int) : void { def p = Add(x); fact { p.L.Exists(y => y == x + 1) } } // refused
}
''',
    'half_made': r'''public sealed class K1
{
  public N : int; public M : int;
  fact { N > M }
  public this(m : int) { assume { m < 1000 }; System.Console.WriteLine("x"); M = m; N = m + 1 }
  public BadA(m : int) : void { when (m < 1000) { def p = K1(m); fact { p.N == 77 } } } // refused
  public BadB(m : int) : void { when (m < 1000) { def p = K1(m); _ = p; fact { m == 77 } } } // refused
  public OkA(m : int) : void { when (m < 1000) { def p = K1(m); fact { p.N == m + 1 } } }
}
public sealed class K2
{
  public N : int; public L : list[string];
  fact { L != null && L.ForAll(s => s != null) }
  public this(l : list[string], n : int) { assume { l != null && l.ForAll(s => s != null) }; System.Console.WriteLine("x"); L = l; N = n }
  public BadA(n : int) : void { def p = K2(L, n); fact { p.N == 77 } } // refused
  public BadB(n : int) : void { def p = K2(L, n); _ = p; fact { n == 77 } } // refused
  public OkA(n : int) : void { def p = K2(L, n); fact { p.N == n } }
  public OkB(n : int) : void { def p = K2("a" :: L, n); fact { p.L.Exists(s => s == "a") } }
}
''',
    # code no run reaches, in a class whose fact is read again after a call
    'not_reached': r'''using Nemerle.Assertions;
public class R1
{
  mutable a : int; mutable b : int;
  fact { b <= 9 && b >= -9 }
  public Set(n : int) : void { a = n }
  public A(n : int) : int requires n != n { b = b; Set(n); b }
  public B(n : int) : int requires n > 3 { when (n < 2) { b = 4; Set(n) }; Set(n); b }
  public C(n : int) : void { when (n > 3 && n < 2) { Set(n); b = 3; Set(b) }; fact { b <= 9 } }
  public Bad(n : int) : void { when (n > 3) Set(n); fact { a == n } } // refused
}
''',
    # (by itself: with an error beside it, it is not looked at far enough)
    'never_called': r'''using Nemerle.Assertions;
public class R2 {
 mutable a : int;
 mutable b : int;
 fact { b <= 9 && b >= -9 }
 public M0(n : int) : int
 {
  mutable i8 = 0;
  while (i8 != 1 && (a > n)) {
  }
  b + 2
 }
 public M1(n : int) : void
 {
  a = 2 + 3;
 }
 public M2(n : int) : int
  requires n != n
 {
  { fact { n <= n } } def o = Other;
  M1((if (n <= b) b else b));
  b
 }
 mutable other : R2;
 Other : R2 { get { if (other == null) this else other } }
}
''',
    'choice': r'''public sealed class S1
{
  public U : bool; public N : int;
  fact { N >= 0 }
  public this(u : bool, n : int) { assume { n >= 0 }; U = u; N = n }
  public A(o : S1) : void { def r = if (o.U && !U) S1(true, N) else this; fact { r.U || !o.U } }
  public B(o : S1) : void { def r = if (o.U) this else this; fact { r.U == U } }
  public C(o : S1) : void { def u = o.U; fact { u == o.U } }
  public D(o : S1) : void { def u = o.U; def r = S1(true, N); fact { u == o.U && r.U } }
  public E(o : S1) : void { def r = if (o.U) S1(true, N) else S1(false, N); fact { r.U == o.U } }
  public F(o : S1) : void { def r = if (o.U) S1(true, N) else this; fact { r.U || !o.U } }
  public Bad(o : S1) : void { def r = if (o.U && !U) S1(true, N) else this; fact { r.U } } // refused
}
public sealed class S3
{
  public mutable U : bool; public N : int;
  fact { N >= 0 }
  public this(u : bool, n : int) { assume { n >= 0 }; U = u; N = n }
  public Flip() : void { U = !U }
  public Ok(o : S3) : void { def r = if (o.U) 1 else 2; fact { r == 1 || !o.U } }
  public BadA(o : S3) : void { def r = if (o.U) { o.Flip(); 1 } else 2; fact { r == 2 || o.U } } // refused
  public BadB(o : S3) : void { def r = if (o.U) { o.U = false; 1 } else 2; fact { r == 2 || o.U } } // refused
  public BadC(o : S3) : void { def r = if (o.U) { Flip(); 1 } else 2; fact { r == 2 || o.U } } // refused
}
public sealed class S2
{
  public U : bool; public N : int;
  public this(u : bool, n : int) { U = u; N = n }
  public A(o : S2) : void { def r = if (o.U && !U) S2(true, N) else this; fact { r.U || !o.U } }
}
module Out { public A(t : S1, o : S1) : void { when (t != null && o != null) { def r = if (o.U && !t.U) S1(true, 2) else t; fact { r.U || !o.U } } } }
''',
    'filter': r'''public class V { public N : int; public this(n : int) { N = n } public Same(o : V) : bool { N == o.N } }
public class T
{
  public static Good(l : list[V], k : V) : void { when (l != null && l.ForAll(x => x != null)) { def r = l.Filter(x => x.Same(k)); fact { r.ForAll(x => x != null) } } }
  public static Part(l : list[int], k : V) : void { when (l != null && l.ForAll(x => x > 3)) { def r = l.Filter(x => x != k.N); fact { r.ForAll(x => x > 2) } } }
  public static BadAll(l : list[int], k : V) : void { when (l != null && l.ForAll(x => x > 3)) { def r = l.Filter(x => x != k.N); fact { l.ForAll(x => r.Contains(x)) } } } // refused
  public static BadSome(l : list[int], k : V) : void { when (l != null && l.Contains(5)) { def r = l.Filter(x => x != k.N); fact { r.Contains(5) } } } // refused
  public static BadNone(l : list[int], k : V) : void { when (l != null && l.Contains(5)) { def r = l.Filter(x => x != k.N); fact { !r.Contains(5) } } } // refused
}
''',
}
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-claims-sets-')); failures = []
def check(name):
    d = work / name; d.mkdir()
    text = USING + FILES[name]; (d / (name + '.n')).write_text(text)
    r = subprocess.run(['dotnet', str(tc / 'ncc.exe'), '-no-color', '-t:library', name + '.n', '-out:' + str(d / 'all.dll'), '-target-references:' + str(refs)],
                       capture_output=True, text=True, cwd=d, stdin=subprocess.DEVNULL)
    lines = text.splitlines(); wrong = {k + 1 for k, line in enumerate(lines) if line.endswith('// refused')}
    said = {}; bad = []
    for line in (r.stdout + r.stderr).splitlines():
        m = re.search(r'\w+\.n:(\d+):.* error: (.*)', line)
        if m: said.setdefault(int(m.group(1)), m.group(2))
        elif 'error' in line and 'confused by' not in line: bad.append(f'{name}: {line[:300]}')
    for k in sorted(wrong - set(said)): bad.append(f'{name}: this false claim is not refused: {lines[k - 1].strip()[:200]}')
    for k in sorted(said):
        if k not in wrong: bad.append(f'{name}: {lines[k - 1].strip()[:160]}: {said[k][:300]}')
        elif 'cannot prove' not in said[k]: bad.append(f'{name}: refused for another reason: {said[k][:300]}')
    if (r.returncode == 0) != (not wrong): bad.append(f'{name}: exit {r.returncode}')
    return name, len(wrong), bad
with concurrent.futures.ThreadPoolExecutor(2) as pool:
    for name, wrong, bad in pool.map(check, FILES):
        print(f"{'FAILED' if bad else 'ok'} {name} ({wrong} refused)", flush=True); failures += bad
shutil.rmtree(work, ignore_errors=True)
if failures: print('\n'.join(['FAILED:'] + failures)); sys.exit(1)
print('PASS: sets, loops that fill them, and objects by another name')
