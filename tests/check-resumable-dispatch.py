#!/usr/bin/env python3
"""Execute source effects through virtual, abstract and interface dispatch."""
import argparse
import pathlib
import re
import shutil
import subprocess
import tempfile

cases = {
    'virtual': 'class Base {public virtual Read():int \\ effect{Ask} {perform Ask.ask()}} class Derived:Base {public override Read():int {perform Ask.ask()+40}} ReadThrough(value:Base):int {value.Read()} System.Console.WriteLine(handle {ReadThrough(Derived())} with {Ask.ask(resume)=>resume(2)});',
    'interface': 'interface Reader {Read():int \\ effect{Ask};} class Derived:Reader {public Read():int {perform Ask.ask()+40}} ReadThrough(value:Reader):int {value.Read()} System.Console.WriteLine(handle {ReadThrough(Derived())} with {Ask.ask(resume)=>resume(2)});',
    'abstract': 'abstract class Base {public abstract Read():int \\ effect{Ask};} class Derived:Base {public override Read():int {perform Ask.ask()+40}} ReadThrough(value:Base):int {value.Read()} System.Console.WriteLine(handle {ReadThrough(Derived())} with {Ask.ask(resume)=>resume(2)});',
    'pure-override': 'class Base {public virtual Read():int \\ effect{Ask} {perform Ask.ask()}} class Derived:Base {public override Read():int {42}} ReadThrough(value:Base):int {value.Read()} System.Console.WriteLine(handle {ReadThrough(Derived())} with {Ask.ask(resume)=>resume(2)});',
    'override-chain': 'class Base {public virtual Read():int \\ effect{Ask} {perform Ask.ask()}} class Middle:Base {public override Read():int {base.Read()+20}} class Derived:Middle {public override Read():int {base.Read()+20}} ReadThrough(value:Base):int {value.Read()} System.Console.WriteLine(handle {ReadThrough(Derived())} with {Ask.ask(resume)=>resume(2)});',
    'generic-override': 'class Base {public virtual Read[T](value:T):int \\ effect{Ask} {perform Ask.ask()}} class Derived:Base {public override Read[T](value:T):int {perform Ask.ask()+40}} ReadThrough(value:Base):int {value.Read(0)} System.Console.WriteLine(handle {ReadThrough(Derived())} with {Ask.ask(resume)=>resume(2)});',

}
cases['pure-interface'] = cases['interface'].replace('perform Ask.ask()+40', '42')
cases['sealed-interface'] = cases['interface'].replace('class Derived', 'sealed class Derived')
cases['sealed-pure-interface'] = cases['sealed-interface'].replace('perform Ask.ask()+40', '42')
cases['pure-abstract'] = cases['abstract'].replace('perform Ask.ask()+40', '42')
cases['generic-owner'] = 'class Base[T] {public virtual Read(value:T):int \\ effect{Ask} {perform Ask.ask()}} class Derived:Base[int] {public override Read(value:int):int {perform Ask.ask()+40}} ReadThrough(value:Base[int]):int {value.Read(0)} System.Console.WriteLine(handle {ReadThrough(Derived())} with {Ask.ask(resume)=>resume(2)});'
p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--toolchain', required=True, type=pathlib.Path)
p.add_argument('--case', choices=cases, action='append')
p.add_argument('--dll', action='store_true', help='Remove producer source and dispatch through exported metadata')
p.add_argument('--external-implementation', action='store_true', help='Put only the base contract in the DLL')
p.add_argument('--negative-only', action='store_true', help='Check ordinary missing members and unauthenticated slot names')
a = p.parse_args()
if a.external_implementation and not a.dll:
    p.error('--external-implementation requires --dll')
tc = a.toolchain.resolve()
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-resumable-dispatch-'))
print('Resumable dispatch artifacts:', work, flush=True)
shutil.copy2(tc / 'Nemerle.dll', work / 'Nemerle.dll')
shutil.copy2(tc / 'ncc.runtimeconfig.json', work / 'program.runtimeconfig.json')
failures = []
for name in ([] if a.negative_only else a.case or cases):
    source = work / ('dispatch_' + name.replace('-', '_') + '.n')
    references = []
    if a.dll:
        declarations, separator, statement = cases[name].partition('System.Console.WriteLine')
        assert separator, name
        implementation = ''
        if a.external_implementation:
            derived = re.search(r'(?:sealed\s+)?class Derived', declarations)
            assert derived, name
            implementation = declarations[derived.start():]
            declarations = declarations[:derived.start()]
        declarations = declarations.replace('class ', 'public class ').replace('interface ', 'public interface ')
        declarations = declarations.replace('ReadThrough(value:', 'public ReadThrough(value:')
        producer = work / 'dispatch_contract.n'
        producer.write_text('public effect Ask {def ask():int;}' + declarations + '\n')
        library = work / 'dispatch_contract.dll'
        built = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(producer), '-target:library',
                                '-launcher-', '-out:' + str(library),
                                '-target-references:' + str(tc / 'references'), '-no-color'],
                               capture_output=True, text=True, timeout=120)
        producer.rename(work / 'dispatch_contract.source')
        if built.returncode:
            failures.append((name, 'DLL producer compile', built.stdout + built.stderr))
            continue
        source.write_text('using dispatch_contract;' + implementation + separator + statement + '\n')
        references = ['-r:' + str(library)]
    else:
        source.write_text('effect Ask {def ask():int;}' + cases[name] + '\n')
    built = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(source), '-launcher-',
                            *references,
                            '-out:' + str(work / 'program.dll'),
                            '-target-references:' + str(tc / 'references'), '-no-color'],
                           capture_output=True, text=True, timeout=120)
    if built.returncode:
        failures.append((name, 'source compile', built.stdout + built.stderr))
    else:
        ran = subprocess.run(['dotnet', str(work / 'program.dll')], capture_output=True, text=True, timeout=30)
        if ran.returncode or ran.stdout.strip() != '42':
            failures.append((name, 'source run', ran.stdout + ran.stderr))
        else:
            print('PASS:', name, 'as source', flush=True)
    script = source.with_suffix('.ns')
    script.write_text(('[assembly: DependsOn("dispatch_contract.dll")]\n' if a.dll else '') + source.read_text())
    ran = subprocess.run(['dotnet', str(tc / 'nscript.exe'), 'run', str(script), '--no-cache'],
                         capture_output=True, text=True, timeout=120)
    if ran.returncode or ran.stdout.strip() != '42':
        failures.append((name, 'script', ran.stdout + ran.stderr))
    else:
        print('PASS:', name, 'as script', flush=True)
if a.negative_only or not a.case:
    library = work / 'negative_contract.n'
    library.write_text('public effect Ask {def ask():int;}'
                       'public interface Reader {Read():int \\ effect{Ask};}'
                       'public abstract class Base {public abstract Read():int \\ effect{Ask};}'
                       'public interface Manual {_N_effects_user():int;}\n')
    built = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(library), '-target:library',
                            '-launcher-', '-out:' + str(work / 'negative_contract.dll'),
                            '-target-references:' + str(tc / 'references'), '-no-color'],
                           capture_output=True, text=True, timeout=120)
    library.rename(work / 'negative_contract.source')
    if built.returncode:
        failures.append(('missing-members', 'DLL producer compile', built.stdout + built.stderr))
    else:
        for name, parent, expected in [('missing-interface', 'Reader', 'does not implement'),
                                       ('missing-abstract', 'Base', 'must be overriden'),
                                       ('unauthenticated-slot', 'Manual', '_N_effects_user')]:
            source = work / 'negative_consumer.n'
            text = 'using negative_contract;class Missing:' + parent + '{}\n'
            source.write_text(text)
            command = ['dotnet', str(tc / 'ncc.exe'), str(source), '-target:library',
                       '-r:' + str(work / 'negative_contract.dll'), '-launcher-',
                       '-out:' + str(work / 'negative_consumer.dll'),
                       '-target-references:' + str(tc / 'references'), '-no-color']
            for mode in ('source', 'script'):
                if mode == 'script':
                    script = source.with_suffix('.ns')
                    script.write_text('[assembly: DependsOn("negative_contract.dll")]\n' + text)
                    command = ['dotnet', str(tc / 'nscript.exe'), 'run', str(script), '--no-cache']
                result = subprocess.run(command, capture_output=True, text=True, timeout=120)
                diagnostic = result.stdout + result.stderr
                if result.returncode == 0 or expected not in diagnostic or 'internal compiler error' in diagnostic.lower():
                    failures.append((name, mode, diagnostic))
                else:
                    print('PASS:', name, 'as', mode, flush=True)
for name, mode, diagnostic in failures:
    print('FAIL:', name, mode, diagnostic, flush=True)
if failures:
    raise SystemExit(1)
