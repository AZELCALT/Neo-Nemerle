#!/usr/bin/env python3
"""Check optional Send and Sync bounds through source, script, and DLL calls."""
import argparse
import pathlib
import shutil
import subprocess
import tempfile

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--toolchain', type=pathlib.Path, required=True)
a = p.parse_args()
tc = a.toolchain.resolve()
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-thread-contracts-'))
print('Thread contract artifacts:', work, flush=True)
shutil.copy2(tc / 'Nemerle.dll', work)
shutil.copy2(tc / 'ncc.runtimeconfig.json', work / 'program.runtimeconfig.json')
prelude = 'using Nemerle.thread_contracts;'
contracts = (
    'public Transfer[T](value:T):T where T:Send {value}'
    'public Share[T](value:T):T where T:Sync {value}'
    'public Both[T,U](value:T,shared:U):U where T:Send where U:Send,Sync {shared}'
    'public class ThreadBox[T] where T:Sync {public Value:T; public this(value:T) {Value=value;}}'
)


def run(command):
    return subprocess.run(command, cwd=work, capture_output=True, text=True, timeout=180)


def compile_source(name, output, *options):
    return run(['dotnet', str(tc / 'ncc.exe'), name, '-out:' + output, '-launcher-',
                '-target-references:' + str(tc / 'references'), '-no-color', *options])


def check(name, source, error=None, library=False):
    for mode in ('source', 'script'):
        if mode == 'source':
            (work / 'program.n').write_text(source)
            refs = ('-r:' + str(work / 'producer.dll'),) if library else ()
            result = compile_source('program.n', 'program.dll', *refs)
            diagnostic = result.stdout + result.stderr
            if error is None:
                assert result.returncode == 0, (name, mode, diagnostic)
                result = run(['dotnet', str(work / 'program.dll')])
        else:
            dependency = '[assembly: DependsOn("producer.dll")]\n' if library else ''
            (work / 'program.ns').write_text(dependency + source)
            result = run(['dotnet', str(tc / 'nscript.exe'), 'run', 'program.ns', '--no-cache'])
        diagnostic = result.stdout + result.stderr
        assert 'internal compiler error' not in diagnostic.lower(), (name, mode, diagnostic)
        if error is None:
            assert result.returncode == 0 and result.stdout.strip() == '42', (name, mode, diagnostic)
        else:
            assert result.returncode != 0 and error in diagnostic, (name, mode, diagnostic)
        print('PASS:', name, mode, flush=True)


check('blank-contract',
      'class MutableData {public mutable Value:int=42;}'
      'Plain[T](x:T):T {x} System.Console.WriteLine(Plain.[MutableData](MutableData()).Value);')
check('transfer-array-and-share-immutable', prelude + contracts +
      'Forward[T](x:T):T where T:Send {Transfer.[T](x)}'
      'System.Console.WriteLine(Both(Forward.[array[int]](array[0]),Share(42)));')
check('explicit-thread-boundary', prelude +
      'OnWorker[T](value:T):T where T:Send {'
      'System.Threading.Tasks.Task.Run.[T](System.Func.[T](()=>value)).GetAwaiter().GetResult()}'
      'System.Console.WriteLine(OnWorker(42));')
check('ordinary-CLR-thread-keeps-blank-contract',
      'class MutableData {public mutable Value:int;}'
      'Run():int {def cell=MutableData();'
      'def worker=System.Threading.Thread(()=>{cell.Value=42;});'
      'worker.Start();worker.Join();cell.Value} System.Console.WriteLine(Run());')
check('transfer-requires-proof', prelude + contracts +
      'class MutableData {public mutable Value:int;} _=Transfer.[MutableData](MutableData());',
      'Send thread contract')
check('share-requires-proof', prelude + contracts + '_=Share.[array[int]](array[42]);',
      'Sync thread contract')
check('blank-generic-is-not-a-proof', prelude + contracts +
      'Forward[T](x:T):T {Transfer.[T](x)} _=Forward.[int](42);', 'Send thread contract')
check('sync-generic-does-not-imply-send', prelude + contracts +
      'Forward[T](x:T):T where T:Sync {Transfer.[T](x)} _=Forward.[int](42);', 'Send thread contract')

(work / 'producer.n').write_text(prelude + contracts)
result = compile_source('producer.n', 'producer.dll', '-target:library')
assert result.returncode == 0, result.stdout + result.stderr
(work / 'producer.n').rename(work / 'producer.source')
check('DLL-round-trip', 'using producer; System.Console.WriteLine(ThreadBox.[int](Both(array[0],42)).Value);',
      library=True)
check('DLL-method-bound', 'using producer; _=Both.[int,array[int]](0,array[42]);',
      'Sync thread contract', library=True)
check('DLL-type-bound', 'using producer; _=ThreadBox.[array[int]](array[42]);',
      'Sync thread contract', library=True)
