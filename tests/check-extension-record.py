#!/usr/bin/env python3
"""A program carries the list of other people's macro libraries and grammars it was compiled with (language_extensions.n)."""
import argparse, hashlib, pathlib, shutil, subprocess, sys, tempfile
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
p = argparse.ArgumentParser(); p.add_argument('--toolchain', required=True); p.add_argument('--references'); o = p.parse_args()
tc = pathlib.Path(o.toolchain).resolve(); refs = pathlib.Path(o.references).resolve() if o.references else tc / 'references'
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-extension-record-')); failures = []
READ = '''foreach (a in System.Reflection.Assembly.LoadFrom(System.Environment.GetCommandLineArgs()[1]).GetCustomAttributesData())
  when (a.AttributeType.Name == "AssemblyMetadataAttribute")
    System.Console.WriteLine($"$(a.ConstructorArguments[0].Value)|$(a.ConstructorArguments[1].Value)");
'''
def ncc(out, *args, fail=False):
    r = subprocess.run(['dotnet', str(tc / 'ncc.exe'), '-no-color', *map(str, args), f'-out:{work / out}', f'-target-references:{refs}'], capture_output=True, text=True, cwd=work)
    if (r.returncode != 0) != fail: failures.append(f'{out}: exit {r.returncode}\n{r.stdout}{r.stderr}'[:1500])
    return r.stdout + r.stderr
def record(out):
    r = subprocess.run(['dotnet', str(work / 'read.exe'), str(work / out)], capture_output=True, text=True, cwd=work)
    if r.returncode: failures.append(f'reading {out}: {r.stderr[:600]}')
    return [l.split('|', 1)[1] for l in r.stdout.splitlines() if l.startswith('Nemerle.LanguageExtension|')]
def check(what, ok, got):
    print(('PASS: ' if ok else 'FAIL: ') + what, flush=True)
    if not ok: failures.append(f'{what}: got {got!r}')
def write(name, text): (work / name).write_text(text)
sha = lambda f: hashlib.sha256((work / f).read_bytes()).hexdigest()

shutil.copy(tc / 'Nemerle.dll', work); write('read.n', READ); ncc('read.exe', 'read.n')
write('coolmacros.n', '''using Nemerle;
using Nemerle.Compiler;
macro Twice(e) { <[ $e + $e ]> }
[MacroUsage(MacroPhase.BeforeInheritance, MacroTargets.Class)]
macro Marked(t : TypeBuilder) { ignore(t) }
macro Again(e) syntax ("again", e) { <[ $e + $e ]> }
''')
comp = f'-r:{tc / "Nemerle.Compiler.dll"}'
ncc('Cool.dll', 'coolmacros.n', '-t:library', comp, '-repository:https://example.org/cool', '-assembly-version:1.2.3.4')
ncc('Silent.dll', 'coolmacros.n', '-t:library', comp)
if failures: print('\n'.join(['FAILED:'] + failures)); sys.exit(1)
line = lambda f, n, v, s: f'macros; name={n}; version={v}; sha256={sha(f)}; source={s}'
cool = line('Cool.dll', 'Cool', '1.2.3.4', 'https://example.org/cool')
CALL = 'using coolmacros;\nSystem.Console.WriteLine(Twice(21));\n'

write('call.n', CALL); said = ncc('call.exe', 'call.n', '-m:Cool.dll')
check('a macro call', record('call.exe') == [cool], record('call.exe')); check('no warning with a source', 'N10016' not in said, said)
write('syntax.n', 'using coolmacros;\nSystem.Console.WriteLine(again 21);\n'); ncc('syntax.exe', 'syntax.n', '-m:Cool.dll')
check('new syntax', record('syntax.exe') == [cool], record('syntax.exe'))
write('attribute.n', 'using coolmacros;\n[Marked] class A { }\nSystem.Console.WriteLine(A());\n'); ncc('attribute.exe', 'attribute.n', '-m:Cool.dll')
check('a macro attribute', record('attribute.exe') == [cool], record('attribute.exe'))
write('unused.n', 'System.Console.WriteLine(42);\n'); ncc('unused.exe', 'unused.n', '-m:Cool.dll')
check('a library not used is not listed', record('unused.exe') == [], record('unused.exe'))
write('plain.n', 'foreach (x in [1, 2]) when (x > 1) System.Console.WriteLine($"$x");\n'); ncc('plain.exe', 'plain.n')
check("the compiler's own macros are not listed", record('plain.exe') == [], record('plain.exe'))
said = ncc('silent.exe', 'call.n', '-m:Silent.dll'); got = record('silent.exe')
check('no source: listed as unknown, with a warning', len(got) == 1 and got[0].endswith('source=unknown') and 'N10016' in said and "`Silent'" in said, (got, said))
said = ncc('quiet.exe', 'call.n', '-m:Silent.dll', '-nowarn:10016'); check('-nowarn turns the warning off, not the record', 'N10016' not in said and len(record('quiet.exe')) == 1, said)
ncc('parallel.exe', 'call.n', 'unused.n', 'attribute.n', '-m:Cool.dll', '-parallel', '-main:call'); check('-parallel', record('parallel.exe') == [cool], record('parallel.exe'))

# a build that reuses the unchanged files still lists what they use
write('body.n', 'public Body() : int { 1 }\n'); write('marks.n', 'using coolmacros;\n[Marked] class B { public F() : int { 2 } }\n'); write('main.n', 'System.Console.WriteLine(body.Body() + marks.B().F());\n')
for turn, text in enumerate(['1', '3', '4']):
    write('body.n', 'public Body() : int { %s }\n' % text); ncc('inc.exe', 'body.n', 'marks.n', 'main.n', '-m:Cool.dll', '-main:main', f'-incremental:{work / "inc"}')
    check(f'-incremental, build {turn + 1}', record('inc.exe') == [cool], record('inc.exe'))

# a grammar stored in another binary is listed when a space is written in it, and not otherwise
write('host.n', """grammar Demo
{
  using Nemerle.Compiler.Parsetree;
  syntax module Query
  {
    using Nitra.Core;
    [StartRule] syntax Input = Item { map PExpr = <[ System.Console.WriteLine($(this.Item.GetAst())) ]>; }
    syntax Item
    {
      map PExpr;
      | A = "one" { map PExpr = <[ 1 ]>; }
    }
  }
}
space Demo { one }
""")
ncc('host.exe', 'host.n', '-repository:https://example.org/demo')
check("a program's own grammar is in it, not listed", record('host.exe') == [], record('host.exe'))
write('guest.n', 'space Demo { one }\n'); ncc('guest.exe', 'guest.n', f'-continue:{work / "host.exe"}'); got = record('guest.exe')
check('a grammar of another binary', len(got) == 1 and got[0].startswith('grammar; name=host; ') and f'sha256={sha("host.exe")}; source=https://example.org/demo' in got[0], got)
ncc('stranger.exe', 'unused.n', f'-continue:{work / "host.exe"}'); check('a grammar not used is not listed', record('stranger.exe') == [], record('stranger.exe'))

ncc('reference.exe', 'call.n', '-r:Cool.dll'); check('a macro library given as a reference', record('reference.exe') == [cool], record('reference.exe'))

# a macro zone's provider
book = (pathlib.Path(__file__).resolve().parents[1] / 'doc/book/src/09-macros.md').read_text()
zone = book.split('```nemerle,lib=zone_tools\n')[1].split('```')[0]
write('zone_tools.n', zone); ncc('zone_tools.dll', 'zone_tools.n', '-t:library', comp, '-repository:https://example.org/zone')
write('zone.n', 'using zone_tools;\nRun() : int { <{ trace 40+2 }> }\nSystem.Console.WriteLine(Run());\n'); ncc('zone.exe', 'zone.n', '-r:zone_tools.dll'); got = record('zone.exe')
check('a macro zone', len(got) == 1 and got[0].startswith('macros; name=zone_tools; ') and got[0].endswith('source=https://example.org/zone'), got)

# `repository' in a project says where its source is
(work / 'lib').mkdir(); (work / 'lib/lib.nproj').write_text('name = "lib"\nkind = "library"\n[package]\nrepository = "https://example.org/project"\n'); (work / 'lib/lib.n').write_text('public One() : int { 1 }\n')
r = subprocess.run(['dotnet', str(tc / 'ncc.exe'), 'build', str(work / 'lib')], capture_output=True, text=True, cwd=work)
found = subprocess.run(['dotnet', str(work / 'read.exe'), str(work / 'lib/out/lib.dll')], capture_output=True, text=True, cwd=work).stdout
check('`repository` in a project', 'RepositoryUrl|https://example.org/project' in found, r.stdout + r.stderr + found)

# a macro library made with another one says so too
write('more.n', 'using Nemerle.Compiler;\nusing coolmacros;\nmacro Four(e) { def n = Twice(2); ignore(n); <[ $e * 4 ]> }\n'); ncc('More.dll', 'more.n', '-t:library', comp, '-m:Cool.dll')
check('a macro library that uses one', record('More.dll') == [cool], record('More.dll'))

print('\n'.join(['FAILED:'] + failures) if failures else 'PASS: a program lists the language extensions it was compiled with')
if not failures: shutil.rmtree(work, ignore_errors=True)
sys.exit(bool(failures))
