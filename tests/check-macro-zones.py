#!/usr/bin/env python3
"""Compile and execute macro-zone insertion contexts and delimiter regressions."""
import argparse
import json
import os
import pathlib
import shutil
import subprocess
import tempfile

from windows_commands import lsp_command

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--toolchain', type=pathlib.Path, required=True)
p.add_argument('--server', type=pathlib.Path)
a = p.parse_args()
tc = a.toolchain.resolve()
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-macro-zones-'))
print('Zone artifacts:', work, flush=True)
shutil.copy2(tc / 'Nemerle.dll', work / 'Nemerle.dll')
shutil.copy2(tc / 'ncc.runtimeconfig.json', work / 'program.runtimeconfig.json')

cases = [
    ('expression', 'def value = <{ def x=40; x+2 }>; System.Console.WriteLine(value);', '42', None),
    ('statement', 'Run():void { <{ System.Console.WriteLine(42); }> } Run();', '42', None),
    ('file', '<{ Answer():int { 42 } }> System.Console.WriteLine(Answer());', '42', None),
    ('member', 'class Answer { <{ public Value():int { 42 } }> } System.Console.WriteLine(Answer().Value());', '42', None),
    ('nested', 'System.Console.WriteLine(<{ <{ 42 }> }>);', '42', None),
    ('string', 'System.Console.WriteLine(<{ "}>" }>);', '}>', None),
    ('comment', 'System.Console.WriteLine(<{ /* }> */ 42 }>);', '42', None),
    ('block-scope', 'Run():void { <{ def x=42; }> System.Console.WriteLine(x); } Run();', None, 'unbound name'),
    ('pseudo', '<{ pseudo T; Identity(x:T):T { x } }> System.Console.WriteLine(Identity(42));', '42', None),
    ('pseudo-expression', 'System.Console.WriteLine(<{ pseudo T; def Identity(x:T):T {x} Identity(42) }>);', '42', None),
    ('pseudo-member', 'class Test { <{ pseudo T; public Identity(x:T):T {x} }> } System.Console.WriteLine(Test().Identity(42));', '42', None),
    ('missing-close', 'System.Console.WriteLine(<{ 42 });', None, 'close macro zone'),
    ('indent', '#pragma indent\ndef value = <{ 42 }>\nSystem.Console.WriteLine(value)\n', '42', None),
]
for name, source, expected, error in cases:
    main = work / 'main.n'
    main.write_text(source + '\n')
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
        script.write_text(source + '\n')
        result = subprocess.run(['dotnet', str(tc / 'nscript.exe'), '--cache-dir', str(work / 'cache'), 'run', str(script)],
                                capture_output=True, text=True, timeout=120)
        diagnostic = result.stdout + result.stderr
        if error:
            assert result.returncode != 0 and error in diagnostic, (name, 'script', diagnostic)
        else:
            assert result.returncode == 0 and result.stdout.strip() == expected, (name, 'script', diagnostic)
        print('PASS:', name, 'as script', flush=True)

# Zone expansion uses the ordinary imported macro environment and its hygiene.
for dependency in tc.glob('*.dll'):
    if dependency.name.startswith('Nemerle.') or dependency.name in ('Mono.Cecil.dll', 'System.CodeDom.dll'):
        shutil.copy2(dependency, work / dependency.name)
definitions = work / 'extensions.n'
definitions.write_text('Base():int { 40 }\nmacro Answer() { <[ Base()+2 ]> }\n')
result = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(definitions), '-target:library',
                         '-r:' + str(tc / 'Nemerle.Compiler.dll'), '-out:' + str(work / 'extensions.dll'),
                         '-target-references:' + str(tc / 'references'), '-no-color'],
                        capture_output=True, text=True, timeout=120)
assert result.returncode == 0, result.stdout + result.stderr
for imported in (True, False):
    main.write_text(('using extensions;\n' if imported else '') +
                    'Base():int { 99 }\nSystem.Console.WriteLine(<{ Answer() }>);\n')
    result = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(main),
                             '-r:' + str(work / 'extensions.dll'), '-out:' + str(work / 'program.dll'),
                             '-launcher-', '-target-references:' + str(tc / 'references'), '-no-color'],
                            capture_output=True, text=True, timeout=120)
    if imported:
        assert result.returncode == 0, result.stdout + result.stderr
        run = subprocess.run(['dotnet', str(work / 'program.dll')], capture_output=True, text=True, timeout=30)
        assert run.returncode == 0 and run.stdout.strip() == '42', run.stdout + run.stderr
    else:
        assert result.returncode != 0 and 'Answer' in result.stdout + result.stderr, result.stdout + result.stderr
    if (tc / 'nscript.exe').exists():
        script = work / 'ordinary.ns'
        script.write_text('[assembly: DependsOn("extensions.dll")]\n' + main.read_text())
        run = subprocess.run(['dotnet', str(tc / 'nscript.exe'), '--cache-dir', str(work / 'ordinary-cache'), 'run', str(script)],
                             capture_output=True, text=True, timeout=120)
        if imported:
            assert run.returncode == 0 and run.stdout.strip() == '42', run.stdout + run.stderr
        else:
            assert run.returncode != 0 and 'Answer' in run.stdout + run.stderr, run.stdout + run.stderr
print('PASS: macro visibility and definition-site hygiene', flush=True)

# Parser-stage providers receive arbitrary grouped tokens and return real AST,
# before ordinary Nemerle grammar or file-member classification is applied.
providers = work / 'wildcards.n'
providers.write_text('''using Nemerle.Compiler;
using Nemerle.Compiler.macro_zones;
using Nemerle.Compiler.Lexer;
using Nemerle.Compiler.pre_parser;
Base():int { 40 }
[Nemerle.Internal.MacroZone]
macro Words(context, body)
{
  _=body;
  match(context.Position)
  {
    | MacroZonePosition.Expression => MacroZoneExpansion.Expression(<[ Base()+2 ]>)
    | _ => MacroZoneExpansion.Members([<[ decl: public $(context.UseSite("Answer") : name)():int { Base()+2 } ]>])
  }
}
[Nemerle.Internal.MacroZoneAttribute]
macro Raw(context:MacroZoneContext, body:Token):MacroZoneExpansion
{
  MacroZoneExpansion.Expression(context.ParseExpression(body))
}
[Nemerle.Internal.MacroZone]
macro Rewrite(context, body)
{
  _=body;
  MacroZoneExpansion.Tokens(context.ParseTokens(
    if(context.Position==MacroZonePosition.Expression) "def a=40; a+2"
    else "public Answer():int { 42 }"))
}
[Nemerle.Internal.MacroZone]
macro Generic(context, body)
{
  _=body;
  MacroZoneExpansion.Tokens(context.ParseTokens(
    if(context.Position==MacroZonePosition.Expression) "pseudo T; def Identity(x:T):T {x} Identity(42)"
    else "pseudo T; public Identity(x:T):T {x}"))
}
[Nemerle.Internal.MacroZone]
macro MembersOnly(context, body)
{ _=context; _=body; MacroZoneExpansion.Members([]) }
[Nemerle.Internal.MacroZone]
macro ExprOnly(context, body)
{ _=context; _=body; MacroZoneExpansion.Expression(<[ 42 ]>) }
[Nemerle.Internal.MacroZone]
macro Broken(context, body)
{ _=context; _=body; throw System.InvalidOperationException("broken provider"); }
[Nemerle.Internal.MacroZone]
macro External(context, body)
{
  _=body;
  def path=System.IO.Path.Combine(System.IO.Path.GetDirectoryName(context.Location.File),"zone-value.txt");
  def value=System.Int32.Parse(System.IO.File.ReadAllText(path));
  MacroZoneExpansion.Members([<[ decl: public $(context.UseSite("Answer") : name)():int { $(value : int) } ]>])
}
''')
result = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(providers), '-target:library',
                         '-r:' + str(tc / 'Nemerle.Compiler.dll'), '-out:' + str(work / 'wildcards.dll'),
                         '-target-references:' + str(tc / 'references'), '-no-color'],
                        capture_output=True, text=True, timeout=120)
assert result.returncode == 0, result.stdout + result.stderr
providers.rename(work / 'wildcards.source')
for namespace, declaration in [
    ('alternate', '[Nemerle.Internal.MacroZone] macro Words(context,body) { _=context; _=body; MacroZoneExpansion.Expression(<[ 99 ]>) }'),
    ('callmacros', 'macro Words() { <[ 7 ]> }'),
]:
    source = work / (namespace + '.n')
    source.write_text('using Nemerle.Compiler; using Nemerle.Compiler.macro_zones;\n' + declaration + '\n')
    compiled = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(source), '-target:library',
                               '-r:' + str(tc / 'Nemerle.Compiler.dll'), '-out:' + str(work / (namespace + '.dll')),
                               '-target-references:' + str(tc / 'references'), '-no-color'],
                              capture_output=True, text=True, timeout=120)
    assert compiled.returncode == 0, compiled.stdout + compiled.stderr
    source.rename(source.with_suffix('.source'))
provider_cases = [
    ('raw-expression', 'using wildcards; Base():int {99} System.Console.WriteLine(<{ Words not ordinary Nemerle !! }>);', '42', None),
    ('raw-normalizer-isolation', 'using wildcards; System.Console.WriteLine(<{ Words arbitrary; pseudo T; this is not a declaration; fake():int \\ effect{Unregistered}; rule R { unknown } }>);', '42', None),
    ('raw-statement', 'using wildcards; System.Console.WriteLine(<{ Raw 40+2 }>);', '42', None),
    ('raw-local-binding', 'using wildcards; Run():int { def n=40; <{ Raw n+2 }> } System.Console.WriteLine(Run());', '42', None),
    ('raw-top-binding', 'using wildcards; def n=40; System.Console.WriteLine(<{ Raw n+2 }>);', '42', None),
    ('async-expression', 'using wildcards; using System.Threading.Tasks; async Run():Task[int] { await Task.Yield(); <{ Words anything !! }> } System.Console.WriteLine(Run().Result);', '42', None),
    ('file-ast', 'using wildcards; <{ Words declarations !! }> System.Console.WriteLine(Answer());', '42', None),
    ('member-ast', 'using wildcards; class Test { <{ Words arbitrary grammar !! }> } System.Console.WriteLine(Test().Answer());', '42', None),
    ('expression-tokens', 'using wildcards; System.Console.WriteLine(<{ Rewrite !! }>);', '42', None),
    ('file-tokens', 'using wildcards; <{ Rewrite !! }> System.Console.WriteLine(Answer());', '42', None),
    ('member-tokens', 'using wildcards; class Test { <{ Rewrite !! }> } System.Console.WriteLine(Test().Answer());', '42', None),
    ('generic-expression-tokens', 'using wildcards; System.Console.WriteLine(<{ Generic !! }>);', '42', None),
    ('generic-file-tokens', 'using wildcards; <{ Generic !! }> System.Console.WriteLine(Identity(42));', '42', None),
    ('generic-member-tokens', 'using wildcards; class Test { <{ Generic !! }> } System.Console.WriteLine(Test().Identity(42));', '42', None),
    ('qualified', 'System.Console.WriteLine(<{ wildcards.Words raw syntax !! }>);', '42', None),
    ('file-expression', 'using wildcards; <{ ExprOnly }> System.Console.WriteLine(42);', '42', None),
    ('missing-using', 'System.Console.WriteLine(<{ Words raw syntax !! }>);', None, 'error'),
    ('outside-zone', 'using wildcards; System.Console.WriteLine(Words(1,2));', None, 'error'),
    ('wrong-expression-kind', 'using wildcards; System.Console.WriteLine(<{ MembersOnly }>);', None, 'must produce an expression'),
    ('wrong-member-kind', 'using wildcards; class Test { <{ ExprOnly }> }', None, 'must produce member declarations'),
    ('provider-error', 'using wildcards; System.Console.WriteLine(<{ Broken }>);', None, 'broken provider'),
    ('no-keyword-pollution', 'using wildcards; def Words=42; System.Console.WriteLine(Words);', '42', None),
    ('local-call-not-polluted', 'using wildcards; def Words = x=>x+1; System.Console.WriteLine(Words(41));', '42', None),
    ('member-call-not-polluted', 'using wildcards; Words(x:int):int {x+1} System.Console.WriteLine(Words(41));', '42', None),
    ('ambiguous-provider', 'using wildcards; using alternate; System.Console.WriteLine(<{ Words anything }>);', None, 'ambiguous'),
    ('qualified-ambiguity', 'using wildcards; using alternate; System.Console.WriteLine(<{ wildcards.Words anything }>);', '42', None),
    ('ordinary-macro-isolated', 'using wildcards; using callmacros; System.Console.WriteLine(Words()); System.Console.WriteLine(<{ Words anything }>);', '7\n42', None),
    ('ordinary-macro-in-zone', 'using callmacros; System.Console.WriteLine(<{ Words() }>);', '7', None),
]
for name, text, expected, error in provider_cases:
    main.write_text(text + '\n')
    compiled = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(main),
                               *['-r:' + str(work / (lib + '.dll')) for lib in ('wildcards', 'alternate', 'callmacros')],
                               '-out:' + str(work / 'program.dll'), '-launcher-',
                               '-target-references:' + str(tc / 'references'), '-no-color'],
                              capture_output=True, text=True, timeout=120)
    diagnostic = compiled.stdout + compiled.stderr
    if error:
        assert compiled.returncode != 0 and error in diagnostic, (name, diagnostic)
    else:
        assert compiled.returncode == 0, (name, diagnostic)
        run = subprocess.run(['dotnet', str(work / 'program.dll')], capture_output=True, text=True, timeout=30)
        assert run.returncode == 0 and run.stdout.strip() == expected, (name, run.stdout, run.stderr)
    print('PASS: provider', name, flush=True)
    if (tc / 'nscript.exe').exists():
        script = work / 'provider.ns'
        script.write_text(''.join('[assembly: DependsOn("' + lib + '.dll")]\n'
                                  for lib in ('wildcards', 'alternate', 'callmacros')) + text + '\n')
        run = subprocess.run(['dotnet', str(tc / 'nscript.exe'), '--cache-dir', str(work / 'provider-cache'), 'run', str(script)],
                             capture_output=True, text=True, timeout=120)
        diagnostic = run.stdout + run.stderr
        if error:
            assert run.returncode != 0 and error in diagnostic, (name, 'script', diagnostic)
        else:
            assert run.returncode == 0 and run.stdout.strip() == expected, (name, 'script', diagnostic)
        print('PASS: provider', name, 'as script', flush=True)

# A parser-stage provider can read inputs outside the source text. Its result
# must never be replaced with old IL merely because that source is unchanged.
main.write_text('using wildcards; <{ External }> System.Console.WriteLine(Answer());\n')
for value in (41, 42):
    (work / 'zone-value.txt').write_text(str(value))
    compiled = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(main), '-r:' + str(work / 'wildcards.dll'),
                               '-out:' + str(work / 'program.dll'), '-launcher-',
                               '-incremental:' + str(work / 'incremental'),
                               '-target-references:' + str(tc / 'references'), '-no-color'],
                              env=dict(os.environ, NEMERLE_INCREMENTAL_DEBUG='1'),
                              capture_output=True, text=True, timeout=120)
    assert compiled.returncode == 0, compiled.stdout + compiled.stderr
    run = subprocess.run(['dotnet', str(work / 'program.dll')], capture_output=True, text=True, timeout=30)
    assert run.returncode == 0 and run.stdout.strip() == str(value), run.stdout + run.stderr
print('PASS: parser-stage provider inputs are not hidden by incremental IL reuse', flush=True)

if (tc / 'nscript.exe').exists():
    saved_source = work / 'saved.ns'
    saved_source.write_text('[assembly: DependsOn("wildcards.dll")]\nusing wildcards;\n'
                            'System.Console.WriteLine(<{ Words raw syntax !! }>);\n')
    artifact = work / 'saved.dll'
    compiled = subprocess.run(['dotnet', str(tc / 'nscript.exe'), 'compile', str(saved_source), str(artifact)],
                              capture_output=True, text=True, timeout=120)
    assert compiled.returncode == 0, compiled.stdout + compiled.stderr
    runtime = work / 'runtime-only'
    runtime.mkdir()
    for name in ('Nemerle.dll', 'Nemerle.Platform.dll', 'Nemerle.Scripting.dll', 'nscript.exe', 'nscript.runtimeconfig.json'):
        shutil.copy2(tc / name, runtime / name)
    run = subprocess.run(['dotnet', str(runtime / 'nscript.exe'), 'run-compiled', str(artifact)], cwd=runtime,
                         capture_output=True, text=True, timeout=60)
    assert run.returncode == 0 and run.stdout.strip() == '42', run.stdout + run.stderr
    assert not list(pathlib.Path(str(artifact) + '.dependencies').rglob('Nemerle.Compiler.dll'))
    print('PASS: saved provider expansion runs without the compiler, macros or SDK', flush=True)

if a.server:
    # Keep definition source available outside the consumer's source root, so
    # the provider is consumed from its real binary rather than rediscovered.
    (work / 'wildcards.source').rename(providers)
    editor = work / 'editor'
    editor.mkdir()
    path = editor / 'main.n'
    text = 'using wildcards;\nSystem.Console.WriteLine(<{ Words anything !! }>);\n'
    path.write_text(text)
    request = {'root': str(editor), 'references': str(tc / 'references'),
               'libraries': [str(work / 'wildcards.dll')],
               'files': [{'path': str(path), 'text': text}], 'fileNameNamespaces': True}
    checked = subprocess.run([*lsp_command(a.server.resolve()), '--check'], input=json.dumps(request),
                             capture_output=True, text=True, timeout=120)
    assert checked.returncode == 0, checked.stdout + checked.stderr
    result = json.loads(checked.stdout)
    assert not [d for d in result['diagnostics'] if d['severity'] == 1], result
    facts = [f for f in result['facts'] if f.get('name') == 'Words' and f.get('kind') == 'macro']
    assert facts and facts[0]['line'] == 2 and facts[0]['hover'].startswith('macro zone '), result
    assert pathlib.Path(facts[0]['target']['path']) == providers, facts
    print('PASS: zone-provider hover, semantic macro classification and definition navigation', flush=True)
