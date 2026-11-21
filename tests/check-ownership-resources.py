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
    ('closure-cleanup', 'Run():void { decl x[Owner]:Resource=Resource(); decl action[Owner]:(void->string)=()=>x.ToString(); } Run();', '1', None),
    ('closure-repeat', 'Run():void { decl x[Owner]:Resource=Resource(); decl action[Owner]:(void->string)=()=>x.ToString(); _=action(); _=action(); } Run();', '1', None),
    ('closure-rebind-source', 'Run():void { decl x[Owner]:Resource=Resource(); decl action[Owner]:(void->int)=()=>x.Id; x=Resource(); unless(action()==1) throw System.Exception("capture followed source rebinding"); } Run();', '2', None),
    ('closure-consuming-capture', 'Take(decl x[Owner]:Resource):void {} Run():void { decl x[Owner]:Resource=Resource(); decl action[Owner]:(void->void)=()=>Take(x); action(); } Run();', '1', None),
    ('closure-once-guard', 'Take(decl x[Owner]:Resource):void {} Run():void { decl x[Owner]:Resource=Resource(); decl action[Owner]:(void->void)=()=>Take(x); action(); mutable rejected=false; try { action(); } catch { | _ is System.InvalidOperationException => rejected=true; } unless(rejected) throw System.Exception("consumed capture reused"); } Run();', '1', None),
    ('closure-partial-capture', 'Run():void { decl pair[Owner]:(Resource*Resource)=(Resource(),Resource()); decl action[Owner]:(void->void)=()=>{ decl first[Owner]:Resource=pair[0]; }; action(); } Run();', '2', None),
    ('closure-delegate', 'Run():void { decl x[Owner]:Resource=Resource(); decl action[Owner]:System.Func[int]=System.Func.[int](()=>x.Id); unless(action()==1) throw System.Exception("delegate capture changed"); } Run();', '1', None),
    ('closure-ref-delegate', 'delegate Add(value:ref int):void; Run():void { decl x[Owner]:Resource=Resource(); decl action[Owner]:Add=Add(fun(value:ref int) { value+=x.Id; }); mutable value=41; action(ref value); unless(value==42) throw System.Exception("ref delegate capture changed"); } Run();', '1', None),
    ('closure-owned-return', '[Nemerle.Internal.OwnedResult] Make():void->int { decl x[Owner]:Resource=Resource(); ()=>x.Id } Run():void { decl action[Owner]:(void->int)=Make(); unless(action()==1) throw System.Exception("returned closure changed"); } Run();', '1', None),
    ('tuple-owned-return', '[Nemerle.Internal.OwnedResult] Make():Resource*Resource {(Resource(),Resource())} Run():void {decl pair[Owner]:(Resource*Resource)=Make();} Run();', '2', None),
    ('tuple-cleanup', 'Run():void { decl pair[Owner]:(Resource*Resource)=(Resource(),Resource()); } Run();', '2', None),
    ('tuple-partial-move', 'Run():void { decl pair[Owner]:(Resource*Resource)=(Resource(),Resource()); decl first[Owner]:Resource=pair[0]; } Run();', '2', None),
    ('tuple-partial-siblings', 'Run():void { decl pair[Owner]:(Resource*Resource)=(Resource(),Resource()); decl first[Owner]:Resource=pair[0]; decl second[Owner]:Resource=pair[1]; } Run();', '2', None),
    ('tuple-partial-repeat', 'Run():void { decl pair[Owner]:(Resource*Resource)=(Resource(),Resource()); decl first[Owner]:Resource=pair[0]; decl again[Owner]:Resource=pair[0]; } Run();', None, 'moved'),
    ('tuple-partial-whole', 'Run():void { decl pair[Owner]:(Resource*Resource)=(Resource(),Resource()); decl first[Owner]:Resource=pair[0]; decl whole[Owner]:(Resource*Resource)=pair; } Run();', None, 'partially moved'),
    ('field-cleanup', 'class Bundle { public decl Item[Owner]:Resource=Resource(); } Run():void { decl bundle[Owner]:Bundle=Bundle(); } Run();', '1', None),
    ('field-partial-move', 'class Bundle { public decl Item[Owner]:Resource=Resource(); } Run():void { decl bundle[Owner]:Bundle=Bundle(); decl item[Owner]:Resource=bundle.Item; } Run();', '1', None),
    ('field-replace', 'class Bundle { public decl Item[Owner]:Resource=Resource(); } Run():void { decl bundle[Owner]:Bundle=Bundle(); bundle.Item=Resource(); } Run();', '2', None),
    ('field-reinitialize', 'class Bundle { public decl Item[Owner]:Resource=Resource(); } Run():void { decl bundle[Owner]:Bundle=Bundle(); decl item[Owner]:Resource=bundle.Item; bundle.Item=Resource(); } Run();', '2', None),
    ('field-partial-repeat', 'class Bundle { public decl Item[Owner]:Resource=Resource(); } Run():void {decl bundle[Owner]:Bundle=Bundle(); decl first[Owner]:Resource=bundle.Item; decl second[Owner]:Resource=bundle.Item;} Run();', None, 'moved'),
    ('field-partial-whole', 'class Bundle { public decl Item[Owner]:Resource=Resource(); } Run():void {decl bundle[Owner]:Bundle=Bundle(); decl first[Owner]:Resource=bundle.Item; decl whole[Owner]:Bundle=bundle;} Run();', None, 'partially moved'),
    ('scope', 'Run():void { decl x[Owner]:Resource=Resource(); } Run();', '1', None),
    ('move', 'Run():void { decl x[Owner]:Resource=Resource(); decl y[Owner]:Resource=x; } Run();', '1', None),
    ('nested-move', 'Run():void { decl x[Owner]:Resource=Resource(); { decl y[Owner]:Resource=x; } } Run();', '1', None),
    ('replace', 'Run():void { decl x[Owner]:Resource=Resource(); x=Resource(); } Run();', '2', None),
    ('replace-move', 'Run():void { decl x[Owner]:Resource=Resource(); decl y[Owner]:Resource=Resource(); x=y; } Run();', '2', None),
    ('self-move', 'Run():void { decl x[Owner]:Resource=Resource(); x=x; } Run();', '1', None),
    ('exception', 'Run():void { decl x[Owner]:Resource=Resource(); throw System.Exception(); } try { Run(); } catch { | _ => (); }', '1', None),
    ('drop-throws', 'Run():void { decl x[Owner]:Resource=Resource(); } Resource.Fail=true; try { Run(); } catch { | _ => (); }', '1', None),
    ('uninitialized', 'Run():void { decl x[Owner]:Resource; } Run();', '0', None),
    ('initialize', 'Run():void { decl x[Owner]:Resource; x=Resource(); } Run();', '1', None),
    ('local-function', 'Run():void { def Local():void { decl x[Owner]:Resource=Resource(); } Local(); } Run();', '1', None),
    ('loop-resources', 'Run():void { mutable i=0; while(i<3) { decl x[Owner]:Resource=Resource(); i++; } } Run();', '3', None),
    ('loop-owner-replace', 'Run():void { decl x[Owner]:Resource=Resource(); mutable i=0; while(i<3) { decl y[Owner]:Resource=x; x=Resource(); i++; } } Run();', '4', None),
    ('early-return', 'Run():int { decl x[Owner]:Resource=Resource(); return 42; 0 } _=Run();', '1', None),
    ('return-through-finally', 'Run():int { decl x[Owner]:Resource=Resource(); try { return 42; } finally { System.Console.Write(""); } 0 } _=Run();', '1', None),
    ('loop-break-finally', 'Run():void { decl x[Owner]:Resource=Resource(); while(true) { try { break; } finally { System.Console.Write(""); } } } Run();', '1', None),
    ('two-drops-throw', 'Run():void { decl x[Owner]:Resource=Resource(); decl y[Owner]:Resource=Resource(); Resource.Fail=true; } try { Run(); } catch { | _ => (); }', '2', None),
    ('replace-drop-throws', 'Run():void { decl x[Owner]:Resource=Resource(); Resource.Fail=true; x=Resource(); } try { Run(); } catch { | _ => (); }', '2', None),
    ('async', 'async Run():System.Threading.Tasks.Task { decl x[Owner]:Resource=Resource(); await System.Threading.Tasks.Task.Yield(); } Run().GetAwaiter().GetResult();', '1', None),
    ('async-exception', 'async Run():System.Threading.Tasks.Task { decl x[Owner]:Resource=Resource(); await System.Threading.Tasks.Task.Yield(); throw System.Exception(); } try { Run().GetAwaiter().GetResult(); } catch { | _ => (); }', '1', None),
    ('async-move', 'async Run():System.Threading.Tasks.Task { decl x[Owner]:Resource=Resource(); await System.Threading.Tasks.Task.Yield(); decl y[Owner]:Resource=x; } Run().GetAwaiter().GetResult();', '1', None),
    ('async-moved-read', 'async Run():System.Threading.Tasks.Task { decl x[Owner]:Resource=Resource(); decl y[Owner]:Resource=x; await System.Threading.Tasks.Task.Yield(); _=x.ToString(); } Run().GetAwaiter().GetResult();', None, 'moved'),
    ('async-uninitialized', 'async Run():System.Threading.Tasks.Task { decl x[Owner]:Resource; await System.Threading.Tasks.Task.Yield(); _=x.ToString(); } Run().GetAwaiter().GetResult();', None, 'not initialized'),
    ('iterator', 'Run():System.Collections.Generic.IEnumerable[int] { decl x[Owner]:Resource=Resource(); yield 1; yield 2; } foreach (_ in Run()) ();', '1', None),
    ('iterator-dispose', 'Run():System.Collections.Generic.IEnumerable[int] { decl x[Owner]:Resource=Resource(); yield 1; yield 2; } def iterator=Run().GetEnumerator(); _=iterator.MoveNext(); iterator.Dispose(); iterator.Dispose();', '1', None),
    ('iterator-not-started', 'Run():System.Collections.Generic.IEnumerable[int] { decl x[Owner]:Resource=Resource(); yield 1; } def iterator=Run().GetEnumerator(); iterator.Dispose();', '0', None),
    ('manual-dispose', 'Run():void { decl x[Owner]:Resource=Resource(); x.Dispose(); } Run();', None, 'ownership-consuming contract'),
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
