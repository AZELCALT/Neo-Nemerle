#!/usr/bin/env python3
"""Exercise pseudo binding through the real compiler, including scope and errors."""
import argparse
import pathlib
import shutil
import subprocess
import tempfile

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--toolchain', type=pathlib.Path, required=True)
p.add_argument('--case', action='append', default=[], help='run only the named case (repeatable)')
a = p.parse_args()
tc = a.toolchain.resolve()
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-pseudo-'))
print('Pseudo artifacts:', work, flush=True)
shutil.copy2(tc / 'Nemerle.dll', work / 'Nemerle.dll')
shutil.copy2(tc / 'ncc.runtimeconfig.json', work / 'program.runtimeconfig.json')

cases = [
    ('function', 'pseudo T;\nIdentity(x:T):T { x }\nSystem.Console.WriteLine(Identity(42));', '42', None),
    ('type', 'pseudo T;\nclass Box { public value:T; public this(x:T) { value=x; } }\n'
     'System.Console.WriteLine(Box.[int](42).value);', '42', None),
    ('multiple', 'pseudo A,B;\nFirst(a:A,b:B):A { _=b; a }\nSystem.Console.WriteLine(First(42,"x"));', '42', None),
    ('local', 'Run():void { pseudo T; def identity(x:T):T { x } System.Console.WriteLine(identity(42)); }\nRun();', '42', None),
    ('concrete-name', 'class T {}\npseudo T; Identity(x:T):T { x }\n'
     'Concrete(x:T):T { x }\nSystem.Console.WriteLine(Identity(42));\n_=Concrete(T());', '42', None),
    ('duplicate', 'pseudo T,T; Identity(x:T):T { x }', None, 'duplicate pseudo parameter'),
    ('dangling', 'pseudo T;', None, 'pseudo must precede'),
    ('trailing-comma', 'pseudo T,; Identity(x:T):T { x }', None, 'expected a pseudo parameter'),
    ('double-binding', 'pseudo T; Identity[T](x:T):T { x }', None, 'cannot be combined'),
    ('next-only', 'pseudo T; Identity(x:T):T { x }\nOther(x:T):T { x }', None, 'T'),
    ('identifier', 'pseudo(x:int):int { x+1 }\nSystem.Console.WriteLine(pseudo(41));', '42', None),
    ('constructor-identity',
     'using System.Collections.Generic;\n'
     'pseudo F,T; Retain(value:F[T]):F[T] { value }\n'
     'Show(value:List[int]):void { System.Console.WriteLine(value.Count); }\n'
     'Show(Retain(List.[int]()));', '0', None),
    ('constructor-prefix',
     'using System.Collections.Generic;\n'
     'pseudo F,T; Retain(value:F[T]):F[T] { value }\n'
     'Show(value:Dictionary[int,string]):void { System.Console.WriteLine(value.Count); }\n'
     'Show(Retain(Dictionary.[int,string]()));', '0', None),
    ('constructor-array',
     'pseudo F,T; Retain(value:F[T]):F[T] { value }\n'
     'Show(value:array[int]):void { System.Console.WriteLine(value.Length); }\n'
     'Show(Retain(array[1,2,3]));', '3', None),
    ('constructor-get',
     'using System.Collections.Generic;\n'
     'pseudo F,T; First(values:F[T]):T { values[0] }\n'
     'def values=List.[int]();values.Add(42);\n'
     'System.Console.WriteLine(First(values));', '42', None),
    ('constructor-property',
     'using System.Collections.Generic;\n'
     'pseudo F,T; Count(values:F[T]):int { values.Count }\n'
     'def values=List.[int]();values.Add(42);\n'
     'System.Console.WriteLine(Count(values));', '1', None),
    ('constructor-set',
     'using System.Collections.Generic;\n'
     'pseudo F,T; Set(values:F[T],slot:int,value:T):void { values[slot]=value; }\n'
     'def values=List.[int]();values.Add(0);Set(values,0,42);\n'
     'System.Console.WriteLine(values[0]);', '42', None),
    ('constructor-method',
     'using System.Collections.Generic;\n'
     'pseudo F,T; Append(values:F[T],value:T):void { values.Add(value) }\n'
     'def values=List.[int]();Append(values,42);\n'
     'System.Console.WriteLine(values[0]);', '42', None),
    ('constructor-forward',
     'using System.Collections.Generic;\n'
     'pseudo F,T; First(values:F[T]):T { values[0] }\n'
     'pseudo G,U; Forward(values:G[U]):U { First(values) }\n'
     'def values=List.[int]();values.Add(42);\n'
     'System.Console.WriteLine(Forward(values));', '42', None),
    ('constructor-polymorphic',
     'using System.Collections.Generic;\n'
     'pseudo F,T; First(values:F[T]):T { values[0] }\n'
     'def values=List.[int]();values.Add(40);\n'
     'System.Console.WriteLine(First(values)+First(array[2]));', '42', None),
    ('constructor-key-profile',
     'using System.Collections.Generic;\n'
     'pseudo F,T; Read(values:F[T],key:string):T { values[key] }\n'
     'pseudo F,T; Write(values:F[T],key:string,value:T):void { values[key]=value; }\n'
     'def values=Dictionary.[string,int]();Write(values,"answer",42);\n'
     'System.Console.WriteLine(Read(values,"answer"));', '42', None),
    ('constructor-source-fields',
     'class Box[T] {public mutable Value:T;public this(value:T){Value=value;}}\n'
     'pseudo F,T; Read(value:F[T]):T { value.Value }\n'
     'pseudo F,T; Write(box:F[T],value:T):void { box.Value=value; }\n'
     'def box=Box.[int](0);Write(box,42);System.Console.WriteLine(Read(box));', '42', None),
    ('constructor-recursive-growing',
     'using Nemerle.Imperative;using System.Collections.Generic;'
     'pseudo F,T;Read(values:F[T]):T {values[0]}'
     'pseudo F,T;Walk(values:F[T],depth:int):void {'
     '_=Read.[F,T](values);when(depth>0) {'
     'def nested=List.[F[T]]();nested.Add(values);Walk.[List,F[T]](nested,depth-1);}}'
     'def values=List.[int]();values.Add(42);Walk.[List,int](values,2);'
     'System.Console.WriteLine(42);', '42', None),
    ('constructor-recursive-abstract',
     'using Nemerle.Imperative;using System.Collections.Generic;'
     'pseudo F,T;Read(values:F[T]):T {values[0]}'
     'pseudo F,T;Walk(values:F[T],next:F[List[T]],depth:int):void {'
     '_=Read.[F,T](values);when(depth>0) Walk.[F,List[T]](next,null,depth-1);}'
     'def values=List.[int]();values.Add(42);'
     'def nested=List.[List[int]]();nested.Add(values);'
     'Walk.[List,int](values,nested,1);System.Console.WriteLine(42);', '42', None),
    ('constructor-covariant-native',
     'using System.Collections.Generic;'
     'pseudo F,T;First(values:F[T]):T {values[0]}'
     'Run():void {def list=List.[int]();list.Add(42);'
     'mutable values:IReadOnlyList[int]=list;'
     'System.Console.WriteLine(First.[IReadOnlyList,int](values));}Run();', '42', None),
    ('constructor-conversion-profile',
     'using System.Collections.Generic;'
     'pseudo F,T;Read(values:F[T],slot:System.Int16):T {values[slot]}'
     'def values=List.[int]();values.Add(42);'
     'System.Console.WriteLine(Read(values,(0:System.Int16)));', '42', None),
    ('constructor-boxing-profile',
     'using System.Collections.Generic;'
     'pseudo F,T;Read(values:F[T]):object {values[0]}'
     'def values=List.[int]();values.Add(42);'
     'System.Console.WriteLine(Read(values));', '42', None),
]
for name, source, expected, error in cases:
    if a.case and name not in a.case:
        continue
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

if not a.case or 'dll-access' in a.case:
    library = work / 'access_library.n'
    library.write_text('pseudo F,T; public First(values:F[T]):T { values[0] }\n'
                       'public Mask(values:System.Collections.Generic.List[int]):int { First(values) }\n')
    result = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(library), '-target:library',
                             '-out:' + str(work / 'access_library.dll'), '-launcher-',
                             '-target-references:' + str(tc / 'references'), '-no-color'],
                            capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, ('dll-access', 'library', result.stdout, result.stderr)
    library.rename(work / 'access_library.source')
    consumer = work / 'consumer.n'
    consumer.write_text('using access_library;using System.Collections.Generic;\n'
                        'def values=List.[int]();values.Add(42);System.Console.WriteLine(First(values));\n')
    result = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(consumer),
                             '-r:' + str(work / 'access_library.dll'),
                             '-out:' + str(work / 'program.dll'), '-launcher-',
                             '-target-references:' + str(tc / 'references'), '-no-color'],
                            capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, ('dll-access', 'consumer', result.stdout, result.stderr)
    result = subprocess.run(['dotnet', str(work / 'program.dll')], capture_output=True, text=True, timeout=30)
    assert result.returncode == 0 and result.stdout.strip() == '42', ('dll-access', result.stdout, result.stderr)
    print('PASS: dll-access with producer source removed', flush=True)

    # Ordinary masks expose native CLR signatures. Direct calls of the
    # constructor-qualified API must carry the compiler feature diagnostic.
    sdk = subprocess.check_output(['dotnet', '--list-sdks'], text=True).splitlines()[-1]
    version, sdk_root = sdk.split(' ', 1)
    csc = pathlib.Path(sdk_root.strip('[]')) / version / 'Roslyn/bincore/csc.dll'
    caller = work / 'Caller.cs'
    common = ['dotnet', str(csc), '-nologo', '-target:exe', '-out:' + str(work / 'Caller.dll'),
              *['-r:' + str(reference) for reference in sorted((tc / 'references').glob('*.dll'))],
              '-r:' + str(tc / 'Nemerle.dll'), '-r:' + str(work / 'access_library.dll'), str(caller)]
    caller.write_text('using System;using System.Collections.Generic;\n'
                      'class Caller { static void Main() { Console.WriteLine(access_library.Mask(new List<int>{42})); } }\n')
    result = subprocess.run(common, capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, ('dll-access', 'C# mask compile', result.stdout, result.stderr)
    shutil.copy2(tc / 'ncc.runtimeconfig.json', work / 'Caller.runtimeconfig.json')
    result = subprocess.run(['dotnet', str(work / 'Caller.dll')], capture_output=True, text=True, timeout=30)
    assert result.returncode == 0 and result.stdout.strip() == '42', ('dll-access', 'C# mask run', result.stdout, result.stderr)
    print('PASS: ordinary higher-kind library mask called from C#', flush=True)
    caller.write_text('using System.Collections.Generic;using static Nemerle.generic_access_runtime;\n'
                      '[Nemerle.Internal.HigherKindConstructor(typeof(List<>),0)] class ListConstructor {}\n'
                      'class Caller { static void Main() { var value=new Application<ListConstructor,int>(new List<int>{42});'
                      'access_library.First<ListConstructor,int>(value); } }\n')
    result = subprocess.run(common, capture_output=True, text=True, timeout=120)
    assert result.returncode != 0 and 'NemerleHigherKinds' in result.stdout + result.stderr, (
        'dll-access', 'C# direct feature boundary', result.stdout, result.stderr)
    print('PASS: direct higher-kind C# boundary requires a library mask', flush=True)
