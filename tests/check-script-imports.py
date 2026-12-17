#!/usr/bin/env python3
"""Exercise ordinary .n using and script .ns import through the real runner."""
import argparse
import json
import pathlib
import shutil
import subprocess
import tempfile

from windows_commands import lsp_command

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--toolchain', type=pathlib.Path, required=True)
p.add_argument('--server', type=pathlib.Path, help='also check script diagnostics through the language server')
a = p.parse_args()
tc = a.toolchain.resolve()
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle script imports '))
scripts = work / 'scripts'
scripts.mkdir()
print('Script import artifacts:', work, flush=True)


def source(name, text):
    path = scripts / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text + '\n')
    return path


def run(path, expected=None, error=None, command='run', extra=()):
    r = subprocess.run(['dotnet', str(tc / 'nscript.exe'), '--cache-dir', str(work / 'cache'),
                        command, str(path), *map(str, extra)], cwd=work,
                       capture_output=True, text=True, timeout=120)
    if error:
        assert r.returncode != 0 and error in r.stdout + r.stderr, r.stdout + r.stderr
    else:
        assert r.returncode == 0 and r.stdout.strip() == expected, r.stdout + r.stderr


child = source('counter.ns', 'mutable count : int = 0;\nSystem.Console.WriteLine("ready");\n'
               'public Next() : int { count++; count }\nprivate Hidden() : int { 99 }')
main = source('main.ns', 'import counter;\nSystem.Console.WriteLine(Next());\nSystem.Console.WriteLine(counter.Next())')
run(main, 'ready\n1\n2')
run(main, 'ready\n1\n2')
child.write_text(child.read_text().replace('count++; count', 'count += 2; count'))
run(main, 'ready\n2\n4')
print('PASS: short imports open public names, share child state and invalidate cached parents', flush=True)

# a script's extension methods, as a file's: called as an extension, as a plain function, through the child's name;
# one reads the child's own state (its body is the running child's), and the child's other functions stay its own
source('scale.ns', 'mutable factor : int = 3;\nSystem.Console.WriteLine("scale ready");\n'
       'public Doubled(this n : int) : int { n * 2 }\npublic Scaled(this n : int) : int { n * factor }\n'
       'public Plain(n : int) : int { n + 100 }')
uses = source('use_scale.ns', 'import scale;\nSystem.Console.WriteLine(21.:Doubled());\nSystem.Console.WriteLine(Doubled(5));\n'
              'System.Console.WriteLine(scale.Doubled(5));\nSystem.Console.WriteLine(4.:Scaled());\nSystem.Console.WriteLine(scale.Plain(1))')
run(uses, 'scale ready\n42\n10\n10\n12\n101')
own = source('own_ext.ns', 'mutable unit : string = "!";\nShout(this s : string) : string { s.ToUpper() + unit }\n'
             'System.Console.WriteLine("hey".:Shout());\nSystem.Console.WriteLine(Shout("you"))')
run(own, 'HEY!\nYOU!')
print('PASS: script extension methods: as an extension, a plain call or through the child, reading the script\'s state', flush=True)

source('local.n', 'public Twice(x : int) : int { x * 2 }')
source('local.ns', 'public Twice(x : int) : int { 999 }')
main.write_text('using local;\nimport counter;\nSystem.Console.WriteLine(Twice(21));\nSystem.Console.WriteLine(Next())\n')
run(main, 'ready\n42\n2')
source('tools/numbers.ns', 'public Answer() : int { 42 }')
(work / 'numbers.ns').write_text('public Answer() : int { 999 }\n')
for directive in ('import tools.numbers;', 'import "tools/numbers.ns";', 'import /* header */ tools.numbers;'):
    main.write_text(directive + '\nSystem.Console.WriteLine(Answer());\nSystem.Console.WriteLine(numbers.Answer())\n')
    run(main, '42\n42')
main.write_text('#pragma indent\nimport tools.numbers\nwhen (true):\n    System.Console.WriteLine(Answer())\n')
run(main, '42')
print('PASS: .n using, dotted/quoted paths, comments, caller-relative lookup and indentation', flush=True)

main.write_text('import tools.numbers;\nSystem.Console.WriteLine(Answer())\n')
artifact = work / 'saved.dll'
run(main, '', command='compile', extra=(artifact,))
relocated = work / 'relocated'
relocated.mkdir()
for path in (artifact, pathlib.Path(str(artifact) + '.script')):
    shutil.copy2(path, relocated / path.name)
shutil.copytree(str(artifact) + '.dependencies', relocated / (artifact.name + '.dependencies'))
source('tools/numbers.ns', 'public Answer() : int { 17 }')
run(relocated / artifact.name, '42', command='run-compiled')
run(main, '17')
print('PASS: saved imports relocate independently and source runs see later dependency edits', flush=True)

for text, message in [
    ('import "local.n";', 'use using for .n sources'),
    ('import "library.dll";', 'DependsOn for assemblies'),
    ('import tools.;', 'Expected a script name'),
    ('import counter\nSystem.Console.WriteLine(1)', "Expected ';'"),
    ('import missing;', 'missing.ns'),
    ('import counter;\nSystem.Console.WriteLine(Hidden())', 'Hidden'),
    ('import counter;\nimport "counter.ns";', 'Duplicate script import'),
]:
    main.write_text(text + '\n')
    run(main, error=message)
source('cycle.ns', 'import cycle;\n()')
main.write_text('import cycle;\n()\n')
run(main, error='Cyclic script import')
main.write_text('def text = "import missing;";\nSystem.Console.WriteLine(text)\n')
run(main, 'import missing;')
# A script function that uses nothing of the running script is static, so the script's classes call it as a file's do.
for name, text, expected in [
    ('class-calls-function', r'''Read() : int { 1 }
class C { public this() {} public Get() : int { Read() } }
System.Console.WriteLine(C().Get() + Read());''', '2'),
    ('class-calls-recursive', r'''Even(n : int) : bool { if (n == 0) true else Odd(n - 1) }
Odd(n : int) : bool { if (n == 0) false else Even(n - 1) }
class C { public this() {} public Get() : string { $"$(Even(4)) $(Odd(4))" } }
System.Console.WriteLine(C().Get());''', 'True False'),
    ('functions-share-state', r'''mutable count = 0;
Next() : int { count++; count }
Twice() : int { Next() + Next() }
System.Console.WriteLine(Twice());
System.Console.WriteLine(count);''', '3\n2'),
    ('parameter-named-as-value', r'''def limit = 3;
Over(limit : int) : int { limit + 1 }
Show() : string { $"limit $limit" }
class C { public this() {} public Get() : int { Over(4) } }
System.Console.WriteLine($"$(C().Get()) $(Show())");''', '5 limit 3'),
    ('through-this', r'''Read() : int { 5 }
Use() : int { this.Read() }
System.Console.WriteLine(this.Read() + Use());''', '10'),
    ('class-calls-async', r'''async Later(x : int) : System.Threading.Tasks.Task[int] { await System.Threading.Tasks.Task.Delay(1); x + 1 }
class C { public this() {} public Get() : int { Later(4).Result } }
System.Console.WriteLine(await Later(1));
System.Console.WriteLine(C().Get());''', '2\n5'),
    ('class-calls-effect', r'''effect Ask { def ask():int; }
Read():int \ Ask { perform Ask.ask()+1 }
interface R { Get():int \ Ask; }
class C : R { public this(){} public Get():int \ Ask { Read() } }
Answer():int \ {} { handle { C().Get() } with { Ask.ask(resume) => resume(41) } }
System.Console.WriteLine(Answer());''', '42'),
    ('class-calls-generic', r'''Change[A, B](x : A, f : A -> B) : B { f(x) }
class C { public this() {} public Get() : int { Change("abc", s => s.Length) } }
System.Console.WriteLine($"$(C().Get()) $(Change(1, x => x + 1))");''', '3 2'),
    ('class-calls-overloads', r'''F(x : int) : int { x }
F(s : string) : int { s.Length }
class C { public this() {} public Get() : int { F(2) + F("abc") } }
System.Console.WriteLine(C().Get());''', '5'),
    ('class-calls-iterator', r'''Seq(n : int) : System.Collections.Generic.IEnumerable[int] { for (mutable i = 0; i < n; i++) yield i }
class C { public this() {} public Get() : int { mutable t = 0; foreach (x in Seq(4)) t += x; t } }
System.Console.WriteLine(C().Get());''', '6'),
]:
    run(source('static_' + name.replace('-', '_') + '.ns', text), expected)
source('plain_child.ns', 'mutable count : int = 0;\npublic Plain(x : int) : int { x + 1 }\npublic Next() : int { count++; Plain(count) }')
run(source('plain_main.ns', 'import plain_child;\nUse() : int { Plain(10) }\nOwn() : int { 7 }\nclass C { public this() {} public Get() : int { Own() + Use() + Plain(1) + plain_child.Plain(1) } }\n'
           'System.Console.WriteLine($"$(Plain(1)) $(plain_child.Plain(2)) $(Next()) $(Use()) $(C().Get())")'), '2 3 2 11 22')
source('near_child.ns', 'public Read() : int { 1 }\npublic Wide(x : int) : int { x }')
run(source('near_main.ns', 'import near_child;\nRead() : int { 42 }\nWide(s : string) : int { s.Length }\ndef f = Read;\ndef wide = Wide("abc");\n'
           'class C { public this() {} public Get() : int { Read() } }\n'
           'System.Console.WriteLine($"$(Read()) $(f()) $(C().Get()) $(near_child.Read()) $wide")'), '42 42 42 1 3')
run(source('static_bad_import.ns', 'import plain_child;\nclass C { public this() {} public Get() : int { plain_child.Next() } }\n'
           'System.Console.WriteLine(C().Get())'), error='belongs to the running copy of the script')
for name, text in [('value', 'def limit = 3;\nclass C { public this() {} public Get() : int { limit } }'),
                   ('function', 'def limit = 3;\nOver() : int { limit + 1 }\nclass C { public this() {} public Get() : int { Over() } }')]:
    run(source('static_bad_' + name + '.ns', text + '\nSystem.Console.WriteLine(C().Get())'), error='belongs to the running script')
print('PASS: classes of a script call its functions that use none of its state', flush=True)

main.write_text('import(x : int) : int { x + 1 }\nSystem.Console.WriteLine(import(41))\n')
run(main, '42')
main.write_text('[assembly: Import("counter.ns")]\nSystem.Console.WriteLine(counter.Next())\n')
run(main, 'ready\n2')
print('PASS: diagnostics, privacy, cycles, ordinary identifiers and legacy metadata compatibility', flush=True)

repl = subprocess.run(['dotnet', str(tc / 'nscript.exe'), '--cache-dir', str(work / 'cache'),
                       'repl', '--history', str(work / 'history')],
                      cwd=scripts, input='import counter;\nNext()\nNext()\n:quit\n',
                      capture_output=True, text=True, timeout=120)
assert repl.returncode == 0 and repl.stdout.strip() == 'ready\n2\n4', repl.stdout + repl.stderr
print('PASS: CLI REPL imports retain public names and child state across submissions', flush=True)

repl = subprocess.run(['dotnet', str(tc / 'nscript.exe'), '--cache-dir', str(work / 'cache'),
                       'repl', '--history', str(work / 'history-static')],
                      cwd=scripts, input='Plain(x : int) : int { x + 1 }\nPlain(1)\nTwice(x : int) : int { Plain(Plain(x)) }\nTwice(1)\n:quit\n',
                      capture_output=True, text=True, timeout=120)
assert repl.returncode == 0 and repl.stdout.strip() == '2\n3', repl.stdout + repl.stderr
print('PASS: a later REPL line calls a static function of an earlier one', flush=True)

if a.server:
    for extension in ('.ns', '.n'):
        text = 'import counter;\ndef bad : string = Next();\n'
        path = source('editor' + extension, text)
        request = {'root': str(scripts), 'references': str(tc / 'references'),
                   'files': [{'path': str(path), 'text': text}], 'fileNameNamespaces': True}
        result = subprocess.run([*lsp_command(a.server.resolve()), '--check'], input=json.dumps(request),
                                capture_output=True, text=True, timeout=120)
        assert result.returncode == 0, result.stdout + result.stderr
        errors = [d for d in json.loads(result.stdout)['diagnostics'] if d['severity'] == 1]
        assert len(errors) == 1 and errors[0]['line'] == 2 and 'string' in errors[0]['message'], errors
    print('PASS: .ns and script .n imports receive correctly located editor diagnostics without execution', flush=True)
