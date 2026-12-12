#!/usr/bin/env python3
"""Check logical return origins, caller loans, and CLR ABI preservation."""
import argparse
import pathlib
import shutil
import subprocess
import tempfile

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--toolchain', type=pathlib.Path, required=True)
p.add_argument('--mode', action='append', choices=('source', 'script'))
a = p.parse_args()
tc = a.toolchain.resolve()
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-result-origins-'))
print('Result origins artifacts:', work, flush=True)
shutil.copy2(tc / 'Nemerle.dll', work)
shutil.copy2(tc / 'ncc.runtimeconfig.json', work / 'program.runtimeconfig.json')
rules = 'public rule Reader {shared;} rule Owner {owned;}\n'
choose = ('public Choose(left[Reader]:array[int],right[Reader]:array[int],first:bool)'
          ':array[int] -> [left,right] {if(first) left else right}\n')
select = ('public Select(items[Reader]:array[array[int]],index:int):array[int] -> [items]'
          ' {items[index]}\n')
owners = 'let left[Owner]:array[int]=array[40];let right[Owner]:array[int]=array[42];'
view = 'let result[Reader]:array[int]=Choose(left,right,false);'
print_result = 'System.Console.WriteLine(result[0]);'


def run(command):
    return subprocess.run(command, cwd=work, capture_output=True, text=True, timeout=180)


def compile_source(name, output, *options):
    return run(['dotnet', str(tc / 'ncc.exe'), name, '-out:' + output, '-launcher-',
                '-target-references:' + str(tc / 'references'), '-no-color', *options])


failures = []


def check(name, source, output=None, diagnostic=None, library=False):
    for mode in a.mode or ('source', 'script'):
        if mode == 'source':
            (work / 'program.n').write_text(source)
            refs = ('-r:' + str(work / 'producer.dll'),) if library else ()
            result = compile_source('program.n', 'program.dll', *refs)
            if output is not None and result.returncode == 0:
                result = run(['dotnet', str(work / 'program.dll')])
        else:
            dependency = '[assembly: DependsOn("producer.dll")]\n' if library else ''
            (work / 'program.ns').write_text(dependency + source)
            result = run(['dotnet', str(tc / 'nscript.exe'), 'run', 'program.ns', '--no-cache'])
        text = result.stdout + result.stderr
        passed = ('internal compiler error' not in text.lower()
                  and (result.returncode == 0 and result.stdout.strip() == output if output is not None
                       else result.returncode != 0 and diagnostic in text))
        print('PASS:' if passed else 'FAIL:', name, mode, flush=True)
        if not passed:
            print(text, flush=True)
            failures.append((name, mode))


check('choice-and-release', rules + choose + 'Run():void {' + owners + '{' + view + print_result +
      '}left[0]=41;right[0]=43;System.Console.WriteLine(left[0]+right[0]);}Run();', '42\n84')
write_origins = 'left[0]=41;right[0]=43;System.Console.WriteLine(left[0]+right[0]);'
check('last-use-releases-both-origins', rules + choose + 'Run():void {' + owners + view +
      print_result + write_origins + '}Run();', '42\n84')
check('unused-result-releases-both-origins', rules + choose + 'Run():void {' + owners + view +
      write_origins + '}Run();', '84')
alias = 'let alias[Reader]:array[int]=result;'
print_alias = 'System.Console.WriteLine(alias[0]);'
check('last-alias-use-releases-origins', rules + choose + 'Run():void {' + owners + view + alias +
      print_alias + write_origins + '}Run();', '42\n84')
check('live-alias-keeps-origins-borrowed', rules + choose + 'Run():void {' + owners + view + alias +
      'left[0]=0;' + print_alias + '}Run();', diagnostic='shared borrow is still active')
check('release-after-branch', rules + choose + 'Run(first:bool):void {' + owners + view +
      'if(first) {' + print_result + '} else {' + print_result + '}' + write_origins + '}Run(false);', '42\n84')
check('release-after-loop', 'using Nemerle.Imperative;' + rules + choose + 'Run():void {' + owners + view +
      'mutable i=0; while(i<2) {' + print_result + 'i++;}' + write_origins + '}Run();', '42\n42\n84')
check('loop-back-edge-keeps-loan', 'using Nemerle.Imperative;' + rules + choose + 'Run():void {' + owners + view +
      'mutable i=0; while(i<2) {' + print_result + 'left[0]=0;i++;}}Run();',
      diagnostic='shared borrow is still active')
check('finally-use-keeps-loan', rules + choose + 'Run():void {' + owners + view +
      'try {left[0]=0;} finally {' + print_result + '}}Run();', diagnostic='shared borrow is still active')
for origin in ('left', 'right'):
    check('write-conflict-' + origin, rules + choose + 'Run():void {' + owners + view +
          origin + '[0]=0;' + print_result + '}Run();', diagnostic='shared borrow is still active')
check('read-only-result', rules + choose + 'Run():void {' + owners + view +
      'result[0]=0;}Run();', diagnostic='read-only')
check('unlisted-origin', rules + choose.replace('[left,right]', '[left]') + 'System.Console.WriteLine(0);',
      diagnostic='parameter listed in the result origins')
check('unknown-origin', rules + choose.replace('[left,right]', '[missing]') + 'System.Console.WriteLine(0);',
      diagnostic='unknown result origin: missing')
check('duplicate-origin', rules + choose.replace('[left,right]', '[left,left]') + 'System.Console.WriteLine(0);',
      diagnostic='duplicate result origin: left')
check('unchecked-origin', rules + choose.replace('right[Reader]', 'right') + 'System.Console.WriteLine(0);',
      diagnostic='result origins must name checked shared parameters')
check('unqualified-destination', rules + choose + 'Run():void {' + owners + view.replace('let result[Reader]:array[int]', 'def result') +
      print_result + '}Run();', diagnostic='borrowed result must go directly into a borrowed binding')
check('forwarding', rules + choose +
      'Forward(left[Reader]:array[int],right[Reader]:array[int]):array[int] -> [left,right]'
      ' {let selected[Reader]:array[int]=Choose(left,right,false); selected}'
      'Run():void {' + owners + view.replace('Choose(left,right,false)', 'Forward(left,right)') + print_result + '}Run();', '42')
check('forwarding-cannot-hide-origin', rules + choose +
      'Forward(left[Reader]:array[int],right[Reader]:array[int]):array[int] -> [left]'
      ' {Choose(left,right,false)} System.Console.WriteLine(0);',
      diagnostic='parameter listed in the result origins')
check('indexed-result', rules + select +
      'Run():void {let items[Owner]:array[array[int]]=array[array[40],array[42]];'
      'mutable calls=0; def Index():int {calls++;1}'
      'let result[Reader]:array[int]=Select(items,Index());' + print_result +
      'System.Console.WriteLine(calls);}Run();', '42\n1')
dispatch = (
    'interface Picker {Choose(left[Reader]:array[int],right[Reader]:array[int],first:bool)'
    ':array[int] -> [left,right];}'
    'sealed class PickRight:Picker {public Choose(a[Reader]:array[int],b[Reader]:array[int],first:bool)'
    ':array[int] -> [b,a] {b}}'
)
check('interface-preserves-origins', rules + dispatch + 'Run():void {' + owners + 'def picker:Picker=PickRight();'
      + view.replace('=Choose(', '=picker.Choose(') + print_result + '}Run();', '42')
check('interface-rejects-changed-origins', rules + dispatch.replace('-> [b,a]', '-> [b]') +
      'System.Console.WriteLine(0);', diagnostic='preserve the borrowed result contract')
check('callable-return-keeps-arrow',
      'Make():int -> int {x=>x+1} System.Console.WriteLine(Make()(41));', '42')

(work / 'producer.n').write_text(rules + choose + select)
result = compile_source('producer.n', 'producer.dll', '-target:library')
assert result.returncode == 0, result.stdout + result.stderr
(work / 'producer.n').rename(work / 'producer.source')
consumer = 'using producer; rule Owner {owned;} Run():void {' + owners + view
check('DLL-choice', consumer + print_result + '}Run();', '42', library=True)
check('DLL-last-use-releases-origins', consumer + print_result + write_origins + '}Run();',
      '42\n84', library=True)
check('DLL-retains-both-origins', consumer + 'left[0]=0;' + print_result + '}Run();',
      diagnostic='shared borrow is still active', library=True)
check('DLL-single-CLR-result',
      'def owner=System.Reflection.Assembly.LoadFrom("producer.dll").GetType("producer") :> System.Type;'
      'def method=owner.GetMethod("Choose") :> System.Reflection.MethodInfo;'
      'System.Console.WriteLine(if(method.ReturnType==typeof(array[int]) && method.GetParameters().Length==3) 42 else 0);',
      '42', library=True)
raise SystemExit(bool(failures))
