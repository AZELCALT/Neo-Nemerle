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
tuple_result = ('public Hold(left[Reader]:array[int],right[Reader]:array[int])'
                ':array[int] * array[int] -> [left,right] {(left,right)}\n')
tuple_view = 'let result[Reader]:array[int] * array[int]=Hold(left,right);'
tuple_print = 'System.Console.WriteLine(result[0][0]+result[1][0]);'
check('tuple-release-after-last-use', rules + tuple_result + 'Run():void {' + owners + tuple_view +
      tuple_print + write_origins + '}Run();', '82\n84')
check('tuple-alias-keeps-origins-borrowed', rules + tuple_result + 'Run():void {' + owners + tuple_view +
      'let member[Reader]:array[int]=result[0];right[0]=0;System.Console.WriteLine(member[0]);}Run();',
      diagnostic='shared borrow is still active')
check('tuple-return-cannot-hide-origin', rules + tuple_result.replace('[left,right]', '[left]') +
      'System.Console.WriteLine(0);', diagnostic='parameter listed in the result origins')
check('tuple-component-is-read-only', rules + tuple_result + 'Run():void {' + owners + tuple_view +
      'result[0][0]=0;}Run();', diagnostic='read-only')
check('local-tuple-carries-result-loan', rules + choose + 'Run():void {' + owners +
      'let hold[Reader]:array[int] * int=(Choose(left,right,false),1);' +
      'System.Console.WriteLine(hold[0][0]+hold[1]);' + write_origins + '}Run();', '43\n84')
holder = ('public sealed class Holder {public let Item[Reader]:array[int];'
          'public this(value[Reader]:array[int]) -> [value] {this.Item=value;}}\n'
          'public HoldBox(value[Reader]:array[int]):Holder -> [value] {Holder(value)}\n')
holder_view = 'let result[Reader]:Holder=HoldBox(right);'
holder_read = 'System.Console.WriteLine(result.Item[0]);'
check('field-holder-releases-origin', rules + holder + 'Run():void {' + owners + holder_view +
      holder_read + write_origins + '}Run();', '42\n84')
check('field-alias-keeps-origin-borrowed', rules + holder + 'Run():void {' + owners + holder_view +
      'let member[Reader]:array[int]=result.Item;right[0]=0;System.Console.WriteLine(member[0]);}Run();',
      diagnostic='shared borrow is still active')
check('unchecked-constructor-cannot-store-borrow',
      rules + holder.split('public HoldBox', 1)[0].replace(' -> [value]', '') + 'System.Console.WriteLine(0);',
      diagnostic='cannot escape')
check('holder-constructor-cannot-publish-this',
      rules + holder.replace('this.Item=value;', 'this.Item=value;System.GC.KeepAlive(this);') +
      'System.Console.WriteLine(0);', diagnostic='must only store its declared origins')
closure = ('public Defer(value[Reader]:array[int]):(void -> int) -> [value]'
           ' {fun() {value[0]}}\n')
closure_view = 'let result[Reader]:(void -> int)=Defer(right);'
closure_read = 'System.Console.WriteLine(result());'
check('closure-releases-origin', rules + closure + 'Run():void {' + owners + closure_view +
      closure_read + write_origins + '}Run();', '42\n84')
check('live-closure-keeps-origin-borrowed', rules + closure + 'Run():void {' + owners + closure_view +
      'right[0]=0;' + closure_read + '}Run();', diagnostic='shared borrow is still active')
check('closure-cannot-mutate-capture', rules +
      closure.replace('{value[0]}', '{value[0]=0;42}') + 'System.Console.WriteLine(0);',
      diagnostic='read-only')
check('closure-cannot-return-capture-unchecked', rules +
      closure.replace('void -> int', 'void -> array[int]').replace('{value[0]}', '{value}') +
      'System.Console.WriteLine(0);', diagnostic='cannot escape')
check('closure-cannot-hide-origin-through-helper', rules +
      'Defer(left[Reader]:array[int],right[Reader]:array[int]):(void -> int) -> [left]'
      ' {def Hidden():int {right[0]} fun() {left[0]+Hidden()}} System.Console.WriteLine(0);',
      diagnostic='cannot capture an outer local function')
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

(work / 'producer.n').write_text(rules + choose + select + tuple_result + holder + closure)
result = compile_source('producer.n', 'producer.dll', '-target:library')
assert result.returncode == 0, result.stdout + result.stderr
(work / 'producer.n').rename(work / 'producer.source')
consumer = 'using producer; rule Owner {owned;} Run():void {' + owners + view
check('DLL-choice', consumer + print_result + '}Run();', '42', library=True)
check('DLL-last-use-releases-origins', consumer + print_result + write_origins + '}Run();',
      '42\n84', library=True)
check('DLL-tuple-last-use', 'using producer; rule Owner {owned;} Run():void {' + owners + tuple_view +
      tuple_print + write_origins + '}Run();', '82\n84', library=True)
check('DLL-field-last-use', 'using producer; rule Owner {owned;} Run():void {' + owners + holder_view +
      holder_read + write_origins + '}Run();', '42\n84', library=True)
check('DLL-borrowed-constructor', 'using producer; rule Owner {owned;} Run():void {' + owners +
      holder_view.replace('HoldBox', 'Holder') + holder_read + write_origins + '}Run();', '42\n84', library=True)
check('DLL-closure-last-use', 'using producer; rule Owner {owned;} Run():void {' + owners + closure_view +
      closure_read + write_origins + '}Run();', '42\n84', library=True)
check('DLL-retains-both-origins', consumer + 'left[0]=0;' + print_result + '}Run();',
      diagnostic='shared borrow is still active', library=True)
check('DLL-single-CLR-result',
      'def owner=System.Reflection.Assembly.LoadFrom("producer.dll").GetType("producer") :> System.Type;'
      'def method=owner.GetMethod("Choose") :> System.Reflection.MethodInfo;'
      'System.Console.WriteLine(if(method.ReturnType==typeof(array[int]) && method.GetParameters().Length==3) 42 else 0);',
      '42', library=True)
raise SystemExit(bool(failures))
