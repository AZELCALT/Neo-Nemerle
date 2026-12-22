#!/usr/bin/env python3
"""Slot policies (arrays and generic types): `let a[Owner] : array[File : Reader]' writes the policy where the slot is. An element of a `Reader'
slot is a borrow of whoever stored it there, held while the array's binding lives; an `Owner' slot takes ownership; an
element lends only what its slot allows and never escapes unqualified. Nested arrays work the same."""
import argparse
import pathlib
import shutil
import subprocess
import tempfile

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--toolchain', type=pathlib.Path, required=True)
a = p.parse_args()
tc = a.toolchain.resolve()
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-slot-policies-'))
print('Slot policy checks:', work, flush=True)
shutil.copy(tc / 'Nemerle.dll', work)

PRE = ('rule Owner { owned; } rule Reader { shared; } rule Writer { exclusive; } '
       'class File { public mutable N : int; public this(n : int) { N = n } } '
       'Read(f[Reader] : File) : int { f.N } Bump(f[Writer] : File) : void { f.N++ } ')
OWN = 'let f[Owner] : File = File(20); '
BAG = ('class Bag[T] { items : System.Collections.Generic.List[T] = System.Collections.Generic.List(); mutable last : T; '
       'public Put(x : T) : void { items.Add(x) } public Keep(x : T) : void { last = x } public Has(x : T) : bool { items.Contains(x) } '
       'public Same(x : T) : bool { x.Equals(last) } public Probe(x : T) : bool { Has(x) || Same(x) } public Echo(x : T) : T { x } '
       'public Later(x : T) : void -> T { () => x } public Loop(x : T, n : int) : bool { if (n == 0) x.Equals(null) else Loop(x, n - 1) } } ')
# (name, source, what it prints with `|' between the lines, or `!' and a part of an error)
CASES = [
    ('shared', PRE + 'Main() : void { ' + OWN + 'let g[Owner] : File = File(22); let a[Owner] : array[File : Reader] = array(2); a[0] = f; a[1] = g; System.Console.WriteLine(Read(a[0]) + Read(a[1])) }', '42'),
    ('write-while-held', PRE + 'Main() : void { ' + OWN + 'let a[Owner] : array[File : Reader] = array(1); a[0] = f; f.N = 3; System.Console.WriteLine(Read(a[0])) }', '!a shared borrow is still active'),
    ('held-ends', PRE + 'Main() : void { ' + OWN + '{ let a[Owner] : array[File : Reader] = array(1); a[0] = f; System.Console.WriteLine(Read(a[0])) } f.N = 42; System.Console.WriteLine(f.N) }', '20|42'),
    # (an element bound without a rule is bound by its slot: a borrow of the holder)
    ('element-binding', PRE + 'Main() : void { ' + OWN + 'let a[Owner] : array[File : Reader] = array(1); a[0] = f; def x = a[0]; System.Console.WriteLine(Read(x)) }', '20'),
    ('element-binding-leak', PRE + 'class Keep { public static mutable Last : File; } Main() : void { ' + OWN + 'let a[Owner] : array[File : Reader] = array(1); a[0] = f; def x = a[0]; Keep.Last = x }', '!a borrow cannot escape'),
    ('escape-element', PRE + 'class Keep { public static mutable Last : File; } Main() : void { ' + OWN + 'let a[Owner] : array[File : Reader] = array(1); a[0] = f; Keep.Last = a[0] }', "!an element of a `shared' slot cannot escape"),
    ('exclusive-from-shared', PRE + 'Main() : void { ' + OWN + 'let a[Owner] : array[File : Reader] = array(1); a[0] = f; Bump(a[0]) }', "!an exclusive borrow cannot be made from a `shared' slot"),
    ('exclusive-slot', PRE + 'Main() : void { ' + OWN + '{ let a[Owner] : array[File : Writer] = array(1); a[0] = f; Bump(a[0]); Bump(a[0]) } System.Console.WriteLine(f.N) }', '22'),
    ('exclusive-slot-read', PRE + 'Main() : void { ' + OWN + 'let a[Owner] : array[File : Writer] = array(1); a[0] = f; System.Console.WriteLine(f.N); Bump(a[0]) }', '!an exclusive borrow is still active'),
    ('holder-returns', PRE + 'Make(f[Reader] : File) : array[File] { let a[Owner] : array[File : Reader] = array(1); a[0] = f; a } Main() : void { }', "!holds borrows of `f' in its elements"),
    ('owned-slot', PRE + 'Main() : void { ' + OWN + 'let a[Owner] : array[File : Owner] = array(1); a[0] = f; System.Console.WriteLine(Read(a[0])); System.Console.WriteLine(f.N) }', '!moved on at least one path'),
    ('owned-slot-moves-in', PRE + 'Main() : void { ' + OWN + 'let a[Owner] : array[File : Owner] = array(1); a[0] = f; System.Console.WriteLine(Read(a[0])) }', '20'),
    ('nested', PRE + 'Main() : void { let f[Owner] : File = File(42); let a[Owner] : array[array[File : Reader] : Owner] = array(1); a[0] = array(1); a[0][0] = f; System.Console.WriteLine(Read(a[0][0])) }', '42'),
    ('unqualified-holder', PRE + 'Main() : void { ' + OWN + 'def a : array[File : Reader] = array(1); a[0] = f; _ = a }', '!needs an ownership-qualified binding'),
    ('outside-type-argument', PRE + 'Main() : void { let f[Owner] : (File : Reader) = File(1); _ = f }', '!a slot policy is written inside a type argument'),
    ('not-a-rule', PRE + 'Main() : void { let a[Owner] : array[File : File] = array(1); _ = a }', '!expected an ownership rule'),
    # generic types: a method's parameter of the slot's type stores into the slot, its result of that type reads one
    ('list', PRE + 'Main() : void { ' + OWN + 'let g[Owner] : File = File(22); let l[Owner] : System.Collections.Generic.List[File : Reader] = System.Collections.Generic.List(); l.Add(f); l.Add(g); System.Console.WriteLine(Read(l[0]) + Read(l[1])) }', '42'),
    ('list-write-held', PRE + 'Main() : void { ' + OWN + 'let l[Owner] : System.Collections.Generic.List[File : Reader] = System.Collections.Generic.List(); l.Add(f); f.N = 3; _ = l }', '!a shared borrow is still active'),
    ('list-held-ends', PRE + 'Main() : void { ' + OWN + '{ let l[Owner] : System.Collections.Generic.List[File : Reader] = System.Collections.Generic.List(); l.Add(f); System.Console.WriteLine(Read(l[0])) } f.N = 42; System.Console.WriteLine(f.N) }', '20|42'),
    ('list-query', PRE + 'Main() : void { ' + OWN + 'let l[Owner] : System.Collections.Generic.List[File : Owner] = System.Collections.Generic.List(); System.Console.WriteLine(l.Contains(f)); System.Console.WriteLine(f.N) }', 'False|20'),
    ('list-owned', PRE + 'Main() : void { ' + OWN + 'let l[Owner] : System.Collections.Generic.List[File : Owner] = System.Collections.Generic.List(); l.Add(f); System.Console.WriteLine(f.N) }', '!moved on at least one path'),
    ('list-owned-lends', PRE + 'Main() : void { ' + OWN + 'let l[Owner] : System.Collections.Generic.List[File : Owner] = System.Collections.Generic.List(); l.Add(f); System.Console.WriteLine(Read(l[0])) }', '20'),
    ('list-exclusive-from-shared', PRE + 'Main() : void { ' + OWN + 'let l[Owner] : System.Collections.Generic.List[File : Reader] = System.Collections.Generic.List(); l.Add(f); Bump(l[0]) }', "!an exclusive borrow cannot be made from a `shared' slot"),
    ('list-foreach', PRE + 'Main() : void { ' + OWN + 'let l[Owner] : System.Collections.Generic.List[File : Reader] = System.Collections.Generic.List(); l.Add(f); foreach (x in l) System.Console.WriteLine(Read(x)) }', '20'),
    ('list-foreach-leak', PRE + 'class Keep { public static mutable Last : File; } Main() : void { ' + OWN + 'let l[Owner] : System.Collections.Generic.List[File : Reader] = System.Collections.Generic.List(); l.Add(f); foreach (x in l) Keep.Last = x }', '!a borrow cannot escape'),
    ('list-nested', PRE + 'Main() : void { ' + OWN + 'let l[Owner] : System.Collections.Generic.List[array[File : Reader] : Owner] = System.Collections.Generic.List(); l.Add(array(1)); l[0][0] = f; System.Console.WriteLine(Read(l[0][0])) }', '20'),
    # a source holder: what each method does with its argument is read from its body
    ('profile-keeps', PRE + BAG + 'Main() : void { ' + OWN + 'let b[Owner] : Bag[File : Owner] = Bag(); b.Put(f); System.Console.WriteLine(f.N) }', '!moved on at least one path'),
    ('profile-keeps-field', PRE + BAG + 'Main() : void { ' + OWN + 'let b[Owner] : Bag[File : Owner] = Bag(); b.Keep(f); System.Console.WriteLine(f.N) }', '!moved on at least one path'),
    ('profile-keeps-result', PRE + BAG + 'Main() : void { ' + OWN + 'let b[Owner] : Bag[File : Owner] = Bag(); _ = b.Echo(f); System.Console.WriteLine(f.N) }', '!moved on at least one path'),
    ('profile-keeps-closure', PRE + BAG + 'Main() : void { ' + OWN + 'let b[Owner] : Bag[File : Owner] = Bag(); _ = b.Later(f); System.Console.WriteLine(f.N) }', '!moved on at least one path'),
    ('profile-looks', PRE + BAG + 'Main() : void { ' + OWN + 'let b[Owner] : Bag[File : Owner] = Bag(); System.Console.WriteLine(b.Has(f)); System.Console.WriteLine(f.N) }', 'False|20'),
    ('profile-looks-equals', PRE + BAG + 'Main() : void { ' + OWN + 'let b[Owner] : Bag[File : Owner] = Bag(); System.Console.WriteLine(b.Same(f)); System.Console.WriteLine(f.N) }', 'False|20'),
    ('profile-looks-through-callees', PRE + BAG + 'Main() : void { ' + OWN + 'let b[Owner] : Bag[File : Owner] = Bag(); System.Console.WriteLine(b.Probe(f)); System.Console.WriteLine(f.N) }', 'False|20'),
    ('profile-cycle-keeps', PRE + BAG + 'Main() : void { ' + OWN + 'let b[Owner] : Bag[File : Owner] = Bag(); System.Console.WriteLine(b.Loop(f, 3)); System.Console.WriteLine(f.N) }', '!moved on at least one path'),
    ('dictionary', PRE + 'Main() : void { ' + OWN + 'let d[Owner] : System.Collections.Generic.Dictionary[string, File : Reader] = System.Collections.Generic.Dictionary(); d["a"] = f; System.Console.WriteLine(Read(d["a"])) }', '20'),
    ('dictionary-write-held', PRE + 'Main() : void { ' + OWN + 'let d[Owner] : System.Collections.Generic.Dictionary[string, File : Reader] = System.Collections.Generic.Dictionary(); d["a"] = f; f.N = 1; _ = d }', '!a shared borrow is still active'),
    ('classic', 'Main() : void { def a : array[System.Collections.Generic.List[int]] = array(1); a[0] = System.Collections.Generic.List(); a[0].Add(42); System.Console.WriteLine(a[0][0]) }', '42'),
]
failed = []
for name, source, want in CASES:
    main = work / (name.replace('-', '_') + '.n')
    main.write_text(source + '\n')
    out = main.with_suffix('.exe')
    r = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(main), '-out:' + str(out), '-target-references:' + str(tc / 'references'),
                        '-no-color'], capture_output=True, text=True, timeout=300)
    text = r.stdout + r.stderr
    if want.startswith('!'):
        ok = r.returncode != 0 and want[1:] in text
    else:
        ok = r.returncode == 0
        if ok:
            run = subprocess.run(['dotnet', str(out.with_suffix('.dll') if out.with_suffix('.dll').exists() else out)],
                                 capture_output=True, text=True, timeout=120, cwd=work)
            text = run.stdout + run.stderr
            ok = run.stdout.strip().replace('\n', '|') == want
    print(('PASS: ' if ok else 'FAIL: ') + name, flush=True)
    if not ok:
        failed.append(name); print(text[-1500:])
if failed:
    raise SystemExit(f'{len(failed)} slot policy check(s) failed: ' + ', '.join(failed))
print('All slot policy checks passed.')
