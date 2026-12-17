#!/usr/bin/env python3
"""Check generated ownership cleanup, including transfers and exception paths."""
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
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-owned-resources-'))
print('Owned resource artifacts:', work, flush=True)
shutil.copy2(tc / 'Nemerle.dll', work / 'Nemerle.dll')
shutil.copy2(tc / 'ncc.runtimeconfig.json', work / 'program.runtimeconfig.json')
prefix = '''using Nemerle.Imperative;
rule Owner { owned; }
class Resource : System.IDisposable {
  public static mutable Drops:int=0;
  public static mutable Created:int=0;
  public Id:int;
  public this() { Created++; Id=Created; }
  public static mutable Fail:bool=false;
  public Dispose():void { Drops++; when(Fail) throw System.Exception("dispose"); }
}
'''
cases = [
    ('closure-cleanup', 'Run():void { let x[Owner]:Resource=Resource(); let action[Owner]:(void->string)=()=>x.ToString(); } Run();', '1', None),
    ('closure-repeat', 'Run():void { let x[Owner]:Resource=Resource(); let action[Owner]:(void->string)=()=>x.ToString(); _=action(); _=action(); } Run();', '1', None),
    ('closure-rebind-source', 'Run():void { let x[Owner]:Resource=Resource(); let action[Owner]:(void->int)=()=>x.Id; x=Resource(); unless(action()==1) throw System.Exception("capture followed source rebinding"); } Run();', '2', None),
    ('closure-consuming-capture', 'Take(x[Owner]:Resource):void {} Run():void { let x[Owner]:Resource=Resource(); let action[Owner]:(void->void)=()=>Take(x); action(); } Run();', '1', None),
    ('closure-once-guard', 'Take(x[Owner]:Resource):void {} Run():void { let x[Owner]:Resource=Resource(); let action[Owner]:(void->void)=()=>Take(x); action(); mutable rejected=false; try { action(); } catch { | _ is System.InvalidOperationException => rejected=true; } unless(rejected) throw System.Exception("consumed capture reused"); } Run();', '1', None),
    ('closure-partial-capture', 'Run():void { let pair[Owner]:(Resource*Resource)=(Resource(),Resource()); let action[Owner]:(void->void)=()=>{ let first[Owner]:Resource=pair[0]; }; action(); } Run();', '2', None),
    ('closure-delegate', 'Run():void { let x[Owner]:Resource=Resource(); let action[Owner]:System.Func[int]=System.Func.[int](()=>x.Id); unless(action()==1) throw System.Exception("delegate capture changed"); } Run();', '1', None),
    ('closure-ref-delegate', 'delegate Add(value:ref int):void; Run():void { let x[Owner]:Resource=Resource(); let action[Owner]:Add=Add(fun(value:ref int) { value+=x.Id; }); mutable value=41; action(ref value); unless(value==42) throw System.Exception("ref delegate capture changed"); } Run();', '1', None),
    ('closure-owned-return', '[Nemerle.Internal.OwnedResult] Make():void->int { let x[Owner]:Resource=Resource(); ()=>x.Id } Run():void { let action[Owner]:(void->int)=Make(); unless(action()==1) throw System.Exception("returned closure changed"); } Run();', '1', None),
    ('tuple-owned-return', '[Nemerle.Internal.OwnedResult] Make():Resource*Resource {(Resource(),Resource())} Run():void {let pair[Owner]:(Resource*Resource)=Make();} Run();', '2', None),
    ('tuple-cleanup', 'Run():void { let pair[Owner]:(Resource*Resource)=(Resource(),Resource()); } Run();', '2', None),
    ('tuple-partial-move', 'Run():void { let pair[Owner]:(Resource*Resource)=(Resource(),Resource()); let first[Owner]:Resource=pair[0]; } Run();', '2', None),
    ('tuple-partial-siblings', 'Run():void { let pair[Owner]:(Resource*Resource)=(Resource(),Resource()); let first[Owner]:Resource=pair[0]; let second[Owner]:Resource=pair[1]; } Run();', '2', None),
    ('tuple-partial-repeat', 'Run():void { let pair[Owner]:(Resource*Resource)=(Resource(),Resource()); let first[Owner]:Resource=pair[0]; let again[Owner]:Resource=pair[0]; } Run();', None, 'moved'),
    ('tuple-partial-whole', 'Run():void { let pair[Owner]:(Resource*Resource)=(Resource(),Resource()); let first[Owner]:Resource=pair[0]; let whole[Owner]:(Resource*Resource)=pair; } Run();', None, 'partially moved'),
    ('field-cleanup', 'class Bundle { public let Item[Owner]:Resource=Resource(); } Run():void { let bundle[Owner]:Bundle=Bundle(); } Run();', '1', None),
    ('field-partial-move', 'class Bundle { public let Item[Owner]:Resource=Resource(); } Run():void { let bundle[Owner]:Bundle=Bundle(); let item[Owner]:Resource=bundle.Item; } Run();', '1', None),
    ('field-replace', 'class Bundle { public let Item[Owner]:Resource=Resource(); } Run():void { let bundle[Owner]:Bundle=Bundle(); bundle.Item=Resource(); } Run();', '2', None),
    ('field-reinitialize', 'class Bundle { public let Item[Owner]:Resource=Resource(); } Run():void { let bundle[Owner]:Bundle=Bundle(); let item[Owner]:Resource=bundle.Item; bundle.Item=Resource(); } Run();', '2', None),
    ('field-partial-repeat', 'class Bundle { public let Item[Owner]:Resource=Resource(); } Run():void {let bundle[Owner]:Bundle=Bundle(); let first[Owner]:Resource=bundle.Item; let second[Owner]:Resource=bundle.Item;} Run();', None, 'moved'),
    ('field-partial-whole', 'class Bundle { public let Item[Owner]:Resource=Resource(); } Run():void {let bundle[Owner]:Bundle=Bundle(); let first[Owner]:Resource=bundle.Item; let whole[Owner]:Bundle=bundle;} Run();', None, 'partially moved'),
    ('scope', 'Run():void { let x[Owner]:Resource=Resource(); } Run();', '1', None),
    ('move', 'Run():void { let x[Owner]:Resource=Resource(); let y[Owner]:Resource=x; } Run();', '1', None),
    ('nested-move', 'Run():void { let x[Owner]:Resource=Resource(); { let y[Owner]:Resource=x; } } Run();', '1', None),
    ('replace', 'Run():void { let x[Owner]:Resource=Resource(); x=Resource(); } Run();', '2', None),
    ('replace-move', 'Run():void { let x[Owner]:Resource=Resource(); let y[Owner]:Resource=Resource(); x=y; } Run();', '2', None),
    ('self-move', 'Run():void { let x[Owner]:Resource=Resource(); x=x; } Run();', '1', None),
    ('exception', 'Run():void { let x[Owner]:Resource=Resource(); throw System.Exception(); } try { Run(); } catch { | _ => (); }', '1', None),
    ('drop-throws', 'Run():void { let x[Owner]:Resource=Resource(); } Resource.Fail=true; try { Run(); } catch { | _ => (); }', '1', None),
    ('uninitialized', 'Run():void { let x[Owner]:Resource; } Run();', '0', None),
    ('initialize', 'Run():void { let x[Owner]:Resource; x=Resource(); } Run();', '1', None),
    ('local-function', 'Run():void { def Local():void { let x[Owner]:Resource=Resource(); } Local(); } Run();', '1', None),
    ('loop-resources', 'Run():void { mutable i=0; while(i<3) { let x[Owner]:Resource=Resource(); i++; } } Run();', '3', None),
    ('loop-owner-replace', 'Run():void { let x[Owner]:Resource=Resource(); mutable i=0; while(i<3) { let y[Owner]:Resource=x; x=Resource(); i++; } } Run();', '4', None),
    ('early-return', 'Run():int { let x[Owner]:Resource=Resource(); return 42; 0 } _=Run();', '1', None),
    ('return-through-finally', 'Run():int { let x[Owner]:Resource=Resource(); try { return 42; } finally { System.Console.Write(""); } 0 } _=Run();', '1', None),
    ('loop-break-finally', 'Run():void { let x[Owner]:Resource=Resource(); while(true) { try { break; } finally { System.Console.Write(""); } } } Run();', '1', None),
    ('two-drops-throw', 'Run():void { let x[Owner]:Resource=Resource(); let y[Owner]:Resource=Resource(); Resource.Fail=true; } try { Run(); } catch { | _ => (); }', '2', None),
    ('replace-drop-throws', 'Run():void { let x[Owner]:Resource=Resource(); Resource.Fail=true; x=Resource(); } try { Run(); } catch { | _ => (); }', '2', None),
    ('async', 'async Run():System.Threading.Tasks.Task { let x[Owner]:Resource=Resource(); await System.Threading.Tasks.Task.Yield(); } Run().GetAwaiter().GetResult();', '1', None),
    ('async-exception', 'async Run():System.Threading.Tasks.Task { let x[Owner]:Resource=Resource(); await System.Threading.Tasks.Task.Yield(); throw System.Exception(); } try { Run().GetAwaiter().GetResult(); } catch { | _ => (); }', '1', None),
    ('async-move', 'async Run():System.Threading.Tasks.Task { let x[Owner]:Resource=Resource(); await System.Threading.Tasks.Task.Yield(); let y[Owner]:Resource=x; } Run().GetAwaiter().GetResult();', '1', None),
    ('async-moved-read', 'async Run():System.Threading.Tasks.Task { let x[Owner]:Resource=Resource(); let y[Owner]:Resource=x; await System.Threading.Tasks.Task.Yield(); _=x.ToString(); } Run().GetAwaiter().GetResult();', None, 'moved'),
    ('async-uninitialized', 'async Run():System.Threading.Tasks.Task { let x[Owner]:Resource; await System.Threading.Tasks.Task.Yield(); _=x.ToString(); } Run().GetAwaiter().GetResult();', None, 'not initialized'),
    ('iterator', 'Run():System.Collections.Generic.IEnumerable[int] { let x[Owner]:Resource=Resource(); yield 1; yield 2; } foreach (_ in Run()) ();', '1', None),
    ('iterator-dispose', 'Run():System.Collections.Generic.IEnumerable[int] { let x[Owner]:Resource=Resource(); yield 1; yield 2; } def iterator=Run().GetEnumerator(); _=iterator.MoveNext(); iterator.Dispose(); iterator.Dispose();', '1', None),
    ('iterator-not-started', 'Run():System.Collections.Generic.IEnumerable[int] { let x[Owner]:Resource=Resource(); yield 1; } def iterator=Run().GetEnumerator(); iterator.Dispose();', '0', None),
    ('conditional-move-taken', 'Take(x[Owner]:Resource):void {} Run(b:bool):void { let x[Owner]:Resource=Resource(); when(b) Take(x); } Run(true);', '1', None),
    ('conditional-move-skipped', 'Take(x[Owner]:Resource):void {} Run(b:bool):void { let x[Owner]:Resource=Resource(); when(b) Take(x); } Run(false);', '1', None),
    ('conditional-move-read', 'Take(x[Owner]:Resource):void {} Run(b:bool):void { let x[Owner]:Resource=Resource(); when(b) Take(x); _=x.Id; } Run(false);', None, 'moved'),
    ('match-move-one-branch', 'Take(x[Owner]:Resource):void {} Run(n:int):void { let x[Owner]:Resource=Resource(); match(n) { | 1 => Take(x) | _ => () } } Run(1); Run(2);', '2', None),
    ('cleanup-order', 'class Named : System.IDisposable { name:string; public this(n:string) {name=n;} public Dispose():void { System.Console.Write(name); } } Run():void { let a[Owner]:Named=Named("a"); let b[Owner]:Named=Named("b"); let c[Owner]:Named=Named("c"); } Run();', 'cba0', None),
    ('cleanup-order-throw', 'class Named : System.IDisposable { name:string; public this(n:string) {name=n;} public Dispose():void { System.Console.Write(name); } } Run():void { let a[Owner]:Named=Named("a"); let b[Owner]:Named=Named("b"); throw System.Exception(); } try { Run(); } catch { | _ => (); }', 'ba0', None),
    ('cleanup-order-catch', 'class Named : System.IDisposable { name:string; public this(n:string) {name=n;} public Dispose():void { System.Console.Write(name); } } Run():void { try { let a[Owner]:Named=Named("a"); throw System.Exception(); } catch { | _ => System.Console.Write("c"); } finally { System.Console.Write("f"); } } Run();', 'acf0', None),
    ('argument-throws', 'Bad():int { throw System.Exception() } Two(x[Owner]:Resource,n:int):void {} Run():void { let x[Owner]:Resource=Resource(); Two(x,Bad()); } try { Run(); } catch { | _ => (); }', '1', None),
    ('callee-throws', 'Two(x[Owner]:Resource):void { throw System.Exception() } Run():void { let x[Owner]:Resource=Resource(); Two(x); } try { Run(); } catch { | _ => (); }', '1', None),
    ('second-initializer-throws', '[Nemerle.Internal.OwnedResult] Bad():Resource { throw System.Exception() } Run():void { let x[Owner]:Resource=Resource(); let y[Owner]:Resource=Bad(); } try { Run(); } catch { | _ => (); }', '1', None),
    ('loop-continue', 'Run():void { foreach(i in [1,2,3]) { let x[Owner]:Resource=Resource(); when(i==2) continue; _=x.Id; } } Run();', '3', None),
    ('loop-break', 'Run():void { foreach(i in [1,2,3]) { let x[Owner]:Resource=Resource(); when(i==2) break; _=x.Id; } } Run();', '2', None),
    ('loop-throw', 'Run():void { foreach(i in [1,2,3]) { let x[Owner]:Resource=Resource(); when(i==2) throw System.Exception(); _=x.Id; } } try { Run(); } catch { | _ => (); }', '2', None),
    ('recursion', 'Run(n:int):void { let x[Owner]:Resource=Resource(); when(n>0) Run(n-1); _=x.Id; } Run(4);', '5', None),
    ('slow-async-cleanup', 'async Run():System.Threading.Tasks.Task { let x[Owner]:Resource=Resource(); await System.Threading.Tasks.Task.Delay(20); _=x.Id; await System.Threading.Tasks.Task.Delay(20); } Run().GetAwaiter().GetResult();', '1', None),
    ('slow-async-throw-between', 'async Run():System.Threading.Tasks.Task { let x[Owner]:Resource=Resource(); await System.Threading.Tasks.Task.Delay(20); when(x.Id==1) throw System.Exception(); await System.Threading.Tasks.Task.Delay(20); } try { Run().GetAwaiter().GetResult(); } catch { | _ => (); }', '1', None),
    ('slow-async-awaited-fails', 'async Bad():System.Threading.Tasks.Task { await System.Threading.Tasks.Task.Delay(20); throw System.Exception(); } async Run():System.Threading.Tasks.Task { let x[Owner]:Resource=Resource(); await Bad(); _=x.Id; } try { Run().GetAwaiter().GetResult(); } catch { | _ => (); }', '1', None),
    ('slow-async-loop', 'async Run():System.Threading.Tasks.Task { foreach(i in [1,2,3]) { let x[Owner]:Resource=Resource(); await System.Threading.Tasks.Task.Delay(20); _=x.Id; } } Run().GetAwaiter().GetResult();', '3', None),
    ('slow-async-together', 'async Run():System.Threading.Tasks.Task { let x[Owner]:Resource=Resource(); await System.Threading.Tasks.Task.Delay(20); _=x.Id; } System.Threading.Tasks.Task.WhenAll(Run(),Run(),Run()).GetAwaiter().GetResult();', '3', None),
    ('slow-async-conditional-move', 'Take(x[Owner]:Resource):void {} async Run(b:bool):System.Threading.Tasks.Task { let x[Owner]:Resource=Resource(); await System.Threading.Tasks.Task.Delay(20); when(b) Take(x); await System.Threading.Tasks.Task.Delay(20); } Run(true).GetAwaiter().GetResult(); Run(false).GetAwaiter().GetResult();', '2', None),
    ('iterator-throws', 'Run():System.Collections.Generic.IEnumerable[int] { let x[Owner]:Resource=Resource(); yield 1; throw System.Exception(); } try { foreach(_ in Run()) (); } catch { | _ => (); }', '1', None),
    ('iterator-consumer-throws', 'Run():System.Collections.Generic.IEnumerable[int] { let x[Owner]:Resource=Resource(); yield 1; yield 2; } try { foreach(_ in Run()) throw System.Exception(); } catch { | _ => (); }', '1', None),
    ('async-while', 'async Run():System.Threading.Tasks.Task { mutable i=0; while(i<3) { i++; let x[Owner]:Resource=Resource(); await System.Threading.Tasks.Task.Delay(5); _=x.Id; } } Run().GetAwaiter().GetResult();', '3', None),
    ('async-loop-without-await', 'async Run():System.Threading.Tasks.Task { foreach(_ in [1,2,3]) { let x[Owner]:Resource=Resource(); _=x.Id; } await System.Threading.Tasks.Task.Delay(5); } Run().GetAwaiter().GetResult();', '3', None),
    ('async-nested-loops', 'async Run():System.Threading.Tasks.Task { foreach(_ in [1,2]) { let x[Owner]:Resource=Resource(); foreach(_ in [1,2]) { let y[Owner]:Resource=Resource(); await System.Threading.Tasks.Task.Delay(5); _=x.Id+y.Id; } } } Run().GetAwaiter().GetResult();', '6', None),
    ('async-loop-break', 'async Run():System.Threading.Tasks.Task { foreach(i in [1,2,3]) { let x[Owner]:Resource=Resource(); await System.Threading.Tasks.Task.Delay(5); when(i==2) break; _=x.Id; } } Run().GetAwaiter().GetResult();', '2', None),
    ('async-loop-continue', 'async Run():System.Threading.Tasks.Task { foreach(i in [1,2,3]) { let x[Owner]:Resource=Resource(); await System.Threading.Tasks.Task.Delay(5); when(i==2) continue; _=x.Id; } } Run().GetAwaiter().GetResult();', '3', None),
    ('async-loop-throw', 'async Run():System.Threading.Tasks.Task { foreach(i in [1,2,3]) { let x[Owner]:Resource=Resource(); await System.Threading.Tasks.Task.Delay(5); when(i==2) throw System.Exception(); _=x.Id; } } try { Run().GetAwaiter().GetResult(); } catch { | _ => (); }', '2', None),
    ('async-loop-lambda', 'async Run():System.Threading.Tasks.Task { foreach(i in [1,2]) { let x[Owner]:Resource=Resource(); def k=i; def f=()=>k+1; await System.Threading.Tasks.Task.Delay(5); _=f()+x.Id; } } Run().GetAwaiter().GetResult();', '2', None),
    ('iterator-loop', 'Run():System.Collections.Generic.IEnumerable[int] { foreach(i in [1,2,3]) { let x[Owner]:Resource=Resource(); yield x.Id+i; } } foreach(_ in Run()) ();', '3', None),
    ('iterator-loop-dispose', 'Run():System.Collections.Generic.IEnumerable[int] { foreach(i in [1,2,3]) { let x[Owner]:Resource=Resource(); yield x.Id+i; } } def iterator=Run().GetEnumerator(); _=iterator.MoveNext(); _=iterator.MoveNext(); iterator.Dispose(); iterator.Dispose();', '2', None),
    ('async-recursive-function', 'async Run():System.Threading.Tasks.Task { def go(n:int):int { let x[Owner]:Resource=Resource(); if(n==0) 0 else x.Id+go(n-1) } await System.Threading.Tasks.Task.Delay(5); _=go(2); } Run().GetAwaiter().GetResult();', '3', None),
    ('async-recursive-finally', 'async Run():System.Threading.Tasks.Task { def go(n:int):int { try { if(n==0) 0 else 1+go(n-1) } finally { Resource.Drops++; } } await System.Threading.Tasks.Task.Delay(5); _=go(2); } Run().GetAwaiter().GetResult();', '3', None),
    ('manual-dispose', 'Run():void { let x[Owner]:Resource=Resource(); x.Dispose(); } Run();', None, 'ownership-consuming contract'),
]
for name, code, expected, error in cases:
    if a.case and name not in a.case:
        continue
    source = prefix + code + '\nSystem.Console.WriteLine(Resource.Drops);\n'
    main = work / 'main.n'
    main.write_text(source)
    compiled = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(main), '-out:' + str(work / 'program.dll'),
                               '-launcher-', '-target-references:' + str(tc / 'references'), '-no-color'],
                              capture_output=True, text=True, timeout=120)
    diagnostic = compiled.stdout + compiled.stderr
    if error:
        assert compiled.returncode != 0 and error in diagnostic, (name, diagnostic)
    else:
        assert compiled.returncode == 0, (name, diagnostic)
        run = subprocess.run(['dotnet', str(work / 'program.dll')], capture_output=True, text=True, timeout=30)
        assert run.returncode == 0 and run.stdout.strip() == expected, (name, run.stdout, run.stderr)
    print('PASS:', name, flush=True)
    if (tc / 'nscript.exe').exists():
        script = work / 'check.ns'
        script.write_text(source)
        run = subprocess.run(['dotnet', str(tc / 'nscript.exe'), '--cache-dir', str(work / 'cache'), 'run', str(script)],
                             capture_output=True, text=True, timeout=120)
        diagnostic = run.stdout + run.stderr
        if error:
            assert run.returncode != 0 and error in diagnostic, (name, 'script', diagnostic)
        else:
            assert run.returncode == 0 and run.stdout.strip() == expected, (name, 'script', diagnostic)
        print('PASS:', name, 'as script', flush=True)
