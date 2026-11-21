#!/usr/bin/env python3
"""Exercise binding ownership through the compiler rather than runtime-only APIs."""
import argparse
import pathlib
import shutil
import subprocess
import tempfile

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--toolchain', type=pathlib.Path, required=True)
p.add_argument('--case', action='append', default=[], help='Run only named cases (repeatable)')
a = p.parse_args()
tc = a.toolchain.resolve()
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-ownership-'))
print('Ownership artifacts:', work, flush=True)
shutil.copy2(tc / 'Nemerle.dll', work / 'Nemerle.dll')
shutil.copy2(tc / 'ncc.runtimeconfig.json', work / 'program.runtimeconfig.json')
rules = 'using Nemerle.Imperative;\nrule Owner { owned; }\nrule Reader { shared; }\nrule Writer { exclusive; }\n'
main = work / 'main.n'
cases = [
    ('owned-scalar', 'decl x[Owner]:int=42; System.Console.WriteLine(x);', '42', None),
    ('move', 'decl x[Owner]:array[int]=array[42]; decl y[Owner]:array[int]=x; System.Console.WriteLine(y[0]);', '42', None),
    ('moved-read', 'decl x[Owner]:array[int]=array[42]; decl y[Owner]:array[int]=x; System.Console.WriteLine(x[0]);', None, 'moved'),
    ('shared-read', 'decl x[Owner]:array[int]=array[42]; { decl y[Reader]:array[int]=x; System.Console.WriteLine(y[0]); }', '42', None),
    ('shared-write', 'decl x[Owner]:array[int]=array[42]; decl y[Reader]:array[int]=x; y[0]=1;', None, 'read-only'),
    ('owner-write-borrowed', 'decl x[Owner]:array[int]=array[42]; decl y[Reader]:array[int]=x; x[0]=1;', None, 'shared borrow'),
    ('exclusive-write', 'decl x[Owner]:int=1; { decl y[Writer]:int=x; y=42; } System.Console.WriteLine(x);', '42', None),
    ('exclusive-array', 'decl x[Owner]:array[int]=array[1]; { decl y[Writer]:array[int]=x; y[0]=42; } System.Console.WriteLine(x[0]);', '42', None),
    ('exclusive-conflict', 'decl x[Owner]:array[int]=array[42]; decl y[Writer]:array[int]=x; System.Console.WriteLine(x[0]);', None, 'exclusive borrow'),
    ('scope-release', 'decl x[Owner]:array[int]=array[1]; { decl y[Reader]:array[int]=x; System.Console.WriteLine(y[0]); } x[0]=42; System.Console.WriteLine(x[0]);', '1\n42', None),
    ('uninitialized', 'decl x[Owner]:int; System.Console.WriteLine(x);', None, 'not initialized'),
    ('initialize-later', 'decl x[Owner]:int; x=42; System.Console.WriteLine(x);', '42', None),
    ('fixed-type', 'decl x[Owner]:int=1; x="bad";', None, 'string'),
    ('branch-move', 'decl x[Owner]:array[int]=array[42]; if (System.Environment.TickCount==0) { decl y[Owner]:array[int]=x; _=y[0]; } else (); System.Console.WriteLine(x[0]);', None, 'moved'),
    ('borrow-escape', 'decl x[Owner]:array[int]=array[42]; decl y[Reader]:array[int]=x; mutable z=y; _=z;', None, 'escape'),
    ('borrow-return', 'decl x[Owner]:array[int]=array[42]; decl y[Reader]:array[int]=x; return y;', None, 'escape'),
    ('bad-rule', 'decl x[int]:int=1;', None, 'ownership rule'),
    ('shared-ref-write', 'decl x[Owner]:int=1; decl y[Reader]:int=x; Change(ref y);', None, 'read-only'),
    ('closure-capture', 'decl x[Owner]:array[int]=array[42]; def f():int { x[0] } def escaped:System.Func[int]=f; System.Console.WriteLine(escaped());', None, 'ownership-qualified destination'),
    ('inline-local-borrow', 'decl x[Owner]:array[int]=array[42]; def f():int { x[0] } System.Console.WriteLine(f());', '42', None),
    ('all-paths-init', 'decl x[Owner]:int; if(System.Environment.TickCount==0) x=1; else x=42; System.Console.WriteLine(x>0);', 'True', None),
    ('some-paths-init', 'decl x[Owner]:int; if(System.Environment.TickCount==0) x=1; else (); System.Console.WriteLine(x);', None, 'not initialized'),
    ('exception-move', 'decl x[Owner]:array[int]=array[42]; try { decl y[Owner]:array[int]=x; throw System.Exception(); } catch { | _ => System.Console.WriteLine(x[0]); }', None, 'moved'),
    ('exception-borrow', 'decl x[Owner]:array[int]=array[42]; try { decl r[Reader]:array[int]=x; throw System.Exception(); } catch { | _ => x[0]=1; } System.Console.WriteLine(x[0]);', '1', None),
    ('shared-length', 'decl x[Owner]:array[int]=array[42]; decl r[Reader]:array[int]=x; System.Console.WriteLine(r.Length);', '1', None),
    ('shared-reborrow', 'decl x[Owner]:array[int]=array[42]; { decl w[Writer]:array[int]=x; { decl r[Reader]:array[int]=w; System.Console.WriteLine(r[0]); } w[0]=43; } System.Console.WriteLine(x[0]);', '42\n43', None),
    ('shared-reborrow-write', 'decl x[Owner]:array[int]=array[42]; decl w[Writer]:array[int]=x; decl r[Reader]:array[int]=w; w[0]=1;', None, 'shared borrow'),
    ('exclusive-reborrow', 'decl x[Owner]:int=1; { decl w[Writer]:int=x; { decl w2[Writer]:int=w; w2=42; } } System.Console.WriteLine(x);', '42', None),
    ('exclusive-from-shared', 'decl x[Owner]:int=1; decl r[Reader]:int=x; decl w[Writer]:int=r;', None, 'exclusive'),
    ('out-initializes', 'decl x[Owner]:int; _=int.TryParse("42",out x); System.Console.WriteLine(x);', '42', None),
    ('local-function-policy', 'def Local():int { decl x[Owner]:int=42; x } System.Console.WriteLine(Local());', '42', None),
    ('local-function-moved-read', 'def Local():int { decl x[Owner]:array[int]=array[42]; decl y[Owner]:array[int]=x; x[0] } System.Console.WriteLine(Local());', None, 'moved'),
    ('early-return', 'def Local():int { decl x[Owner]:int=42; return x; 0 } System.Console.WriteLine(Local());', '42', None),
    ('named-exit', 'decl x[Owner]:array[int]=array[42]; done: { done(); x[0]=1; } System.Console.WriteLine(x[0]);', '42', None),
    ('jump-skips-reinit', 'decl x[Owner]:array[int]=array[42]; done: { if(System.Environment.TickCount==0) { decl y[Owner]:array[int]=x; done(); } else (); x=array[1]; } System.Console.WriteLine(x[0]);', None, 'moved'),
    ('finally-borrow-unwind', 'decl x[Owner]:array[int]=array[42]; try { try { decl r[Reader]:array[int]=x; throw System.Exception(); } finally { x[0]=1; } } catch { | _ => (); } System.Console.WriteLine(x[0]);', '1', None),
    ('loop-read', 'decl x[Owner]:array[int]=array[42]; mutable i=0; while(i<2) { System.Console.WriteLine(x[0]); i++; }', '42\n42', None),
    ('loop-borrow', 'decl x[Owner]:array[int]=array[42]; mutable i=0; while(i<2) { decl r[Reader]:array[int]=x; System.Console.WriteLine(r[0]); i++; } x[0]=43; System.Console.WriteLine(x[0]);', '42\n42\n43', None),
    ('loop-move', 'decl x[Owner]:array[int]=array[42]; mutable i=0; while(i<2) { decl y[Owner]:array[int]=x; System.Console.WriteLine(y[0]); i++; }', None, 'moved'),
    ('loop-reinitialize', 'decl x[Owner]:array[int]=array[42]; mutable i=0; while(i<2) { decl y[Owner]:array[int]=x; x=array[43]; i++; } System.Console.WriteLine(x[0]);', '43', None),
    ('finally-exit', 'decl x[Owner]:array[int]=array[42]; done: { try { done(); } finally { x[0]=43; } } System.Console.WriteLine(x[0]);', '43', None),
    ('finally-exit-move', 'decl x[Owner]:array[int]=array[42]; done: { try { done(); } finally { decl y[Owner]:array[int]=x; _=y[0]; } } System.Console.WriteLine(x[0]);', None, 'moved'),
    ('finally-exit-reinitialize', 'decl x[Owner]:array[int]=array[42]; done: { try { decl y[Owner]:array[int]=x; done(); } finally { x=array[43]; } } System.Console.WriteLine(x[0]);', '43', None),
]
for name, body, expected, error in cases:
    if a.case and name not in a.case:
        continue
    # Keep declarations local: the entry function itself returns void.
    source = rules + 'Change(x:ref int):void { x=42; }\nRun():void { ' + body + ' }\nRun();\n'
    if name == 'borrow-return':
        source = rules + 'Run():array[int] { ' + body + ' array[0] }\n_=Run();\n'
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

for source, error in [('rule Broken { owned; shared; }', 'exactly one'),
                      ('rule Broken { arbitrary; }', 'exactly one')]:
    main.write_text(source)
    result = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(main), '-target:library',
                             '-out:' + str(work / 'invalid.dll'), '-target-references:' + str(tc / 'references'), '-no-color'],
                            capture_output=True, text=True, timeout=120)
    assert result.returncode != 0 and error in result.stdout + result.stderr, result.stdout + result.stderr
    print('PASS: invalid rule rejected', flush=True)

# Rule metadata must survive an assembly boundary; no source-policy table is
# available when the consumer is compiled in a separate process.
library = work / 'policies.n'
library.write_text('public rule ImportedOwner { owned; }\npublic rule ImportedReader { shared; }\n')
result = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(library), '-target:library',
                         '-out:' + str(work / 'policies.dll'), '-target-references:' + str(tc / 'references'), '-no-color'],
                        capture_output=True, text=True, timeout=120)
assert result.returncode == 0, result.stdout + result.stderr
library.rename(work / 'policies.source')
main.write_text('using policies;\nRun():void { decl x[ImportedOwner]:array[int]=array[42]; '
                'decl r[ImportedReader]:array[int]=x; System.Console.WriteLine(r[0]); }\nRun();\n')
result = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(main), '-r:' + str(work / 'policies.dll'),
                         '-out:' + str(work / 'program.dll'), '-launcher-',
                         '-target-references:' + str(tc / 'references'), '-no-color'],
                        capture_output=True, text=True, timeout=120)
assert result.returncode == 0, result.stdout + result.stderr
run = subprocess.run(['dotnet', str(work / 'program.dll')], capture_output=True, text=True, timeout=30)
assert run.returncode == 0 and run.stdout.strip() == '42', run.stdout + run.stderr
print('PASS: rules imported from compiled library', flush=True)

# An ordinary CLR signature does not prove that a callee consumes ownership
# safely. Keep that boundary closed until ownership call contracts are wired.
callee = work / 'unqualified_calls.n'
callee.write_text('public Sink(value:array[int]):void { value[0]=0; }\n')
result = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(callee), '-target:library',
                         '-out:' + str(work / 'unqualified_calls.dll'),
                         '-target-references:' + str(tc / 'references'), '-no-color'],
                        capture_output=True, text=True, timeout=120)
assert result.returncode == 0, result.stdout + result.stderr
callee.rename(work / 'unqualified_calls.source')
boundary_source = ('using unqualified_calls;\n' + rules +
                   'Run():void { decl x[Owner]:array[int]=array[42]; Sink(x); }\nRun();\n')
main.write_text(boundary_source)
result = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(main),
                         '-r:' + str(work / 'unqualified_calls.dll'),
                         '-out:' + str(work / 'program.dll'), '-launcher-',
                         '-target-references:' + str(tc / 'references'), '-no-color'],
                        capture_output=True, text=True, timeout=120)
diagnostic = result.stdout + result.stderr
assert result.returncode != 0 and 'ownership-consuming call needs a declared ownership contract' in diagnostic, diagnostic
print('PASS: owned argument rejected across an unqualified compiled call boundary', flush=True)
if (tc / 'nscript.exe').exists():
    script = work / 'boundary.ns'
    script.write_text('[assembly: DependsOn("unqualified_calls.dll")]\n' + boundary_source)
    result = subprocess.run(['dotnet', str(tc / 'nscript.exe'), '--cache-dir', str(work / 'boundary-cache'), 'run', str(script)],
                            capture_output=True, text=True, timeout=120)
    diagnostic = result.stdout + result.stderr
    assert result.returncode != 0 and 'ownership-consuming call needs a declared ownership contract' in diagnostic, diagnostic
    print('PASS: unqualified compiled call boundary rejected as script', flush=True)

# Exercise actual backward typed-tree edges, not only source while loops (which
# lower to tail-recursive local functions). A macro may emit either shape.
for dependency in tc.glob('*.dll'):
    if dependency.name.startswith('Nemerle.') or dependency.name in ('Mono.Cecil.dll', 'System.CodeDom.dll'):
        shutil.copy2(dependency, work / dependency.name)
library = work / 'edges.n'
library.write_text('''using Nemerle.Compiler;
using Nemerle.Compiler.Typedtree;
using Nemerle.Compiler.AST;
macro RepeatTwice(body) {
  mutable manager=Nemerle.Compiler.manager_class.ManagerClass.Instance;
  def label=manager.GetNewId("OwnershipEdgeTest");
  mutable type=manager.InternalType.Void;
  def start=TExpr.Label(type,label,TExpr.Literal(type,Literal.Void()));
  def again=TExpr.Goto(type,label,1);
  <[ mutable iteration=0;
     $(start:typed);
     when(iteration<2) { iteration++; $body; $(again:typed); }
  ]>
}
''')
result = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(library), '-target:library',
                         '-r:' + str(tc / 'Nemerle.Compiler.dll'), '-out:' + str(work / 'edges.dll'),
                         '-target-references:' + str(tc / 'references'), '-no-color'],
                        capture_output=True, text=True, timeout=120)
assert result.returncode == 0, result.stdout + result.stderr
for name, body, expected, error in [
    ('backward-read', 'RepeatTwice({ System.Console.WriteLine(x[0]); });', '42\n42', None),
    ('backward-move', 'RepeatTwice({ decl y[Owner]:array[int]=x; _=y[0]; });', None, 'moved'),
    ('backward-reinitialize', 'RepeatTwice({ decl y[Owner]:array[int]=x; x=array[43]; System.Console.WriteLine(y[0]); });', '42\n43', None),
]:
    main.write_text('using edges;\n' + rules + 'Run():void { decl x[Owner]:array[int]=array[42]; ' + body + ' }\nRun();\n')
    result = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(main), '-r:' + str(work / 'edges.dll'),
                             '-out:' + str(work / 'program.dll'), '-launcher-',
                             '-target-references:' + str(tc / 'references'), '-no-color'],
                            capture_output=True, text=True, timeout=120)
    diagnostic = result.stdout + result.stderr
    if error:
        assert result.returncode != 0 and error in diagnostic, (name, diagnostic)
    else:
        assert result.returncode == 0, (name, diagnostic)
        run = subprocess.run(['dotnet', str(work / 'program.dll')], capture_output=True, text=True, timeout=30)
        assert run.returncode == 0 and run.stdout.strip() == expected, (name, run.stdout, run.stderr)
    print('PASS:', name, flush=True)
