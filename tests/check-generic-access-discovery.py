#!/usr/bin/env python3
"""Load an adapter provider after an initial miss, without a static reference to it."""
import argparse
import pathlib
import shutil
import subprocess
import tempfile

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--toolchain', type=pathlib.Path, required=True)
args = parser.parse_args()
tc = args.toolchain.resolve()
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-access-discovery-'))
print('Dynamic access artifacts:', work, flush=True)
shutil.copy2(tc / 'Nemerle.dll', work / 'Nemerle.dll')
shutil.copy2(tc / 'ncc.runtimeconfig.json', work / 'program.runtimeconfig.json')
provider = work / 'provider.n'
provider.write_text('''using Nemerle.generic_access_runtime;
[Nemerle.Internal.GenericAccessRegistration("late.first","late-first-v1")]
public class Provider[T] : GenericAccessAdapter {
  public static _N_Profile(receiver:System.Collections.Generic.List[T],slot:int):T { receiver[slot] }
  public override Invoke(receiver:object,arguments:array[object]):object {
    (((receiver:>System.Collections.Generic.List[T])[arguments[0]:>int]):object)
  }
}
''')
common = ['dotnet', str(tc / 'ncc.exe'), '-launcher-', '-no-color',
          '-target-references:' + str(tc / 'references')]
built = subprocess.run([*common, str(provider), '-target:library', '-out:' + str(work / 'Provider.dll')],
                       capture_output=True, text=True, timeout=120)
assert built.returncode == 0, built.stdout + built.stderr
provider.rename(work / 'provider.source')
program = work / 'main.n'
program.write_text('''using Nemerle.generic_access_runtime;
using Nemerle.Imperative;
def native=typeof(System.Collections.Generic.List[int]);
mutable missing=false;
try { _=GenericAccessRegistry.Resolve(native,"late.first",array[typeof(int)],typeof(int)); }
catch { | _ is System.InvalidOperationException => missing=true; }
unless(missing) throw System.Exception("the provider was loaded before the first lookup");
_=System.Reflection.Assembly.LoadFrom(System.Environment.GetCommandLineArgs()[1]);
def adapter=GenericAccessRegistry.Resolve(native,"late.first",array[typeof(int)],typeof(int));
def values=System.Collections.Generic.List.[int]();values.Add(42);
unless((adapter.Invoke(values,array[0]):>int)==42) throw System.Exception("the late provider failed dispatch");
unless(System.Object.ReferenceEquals(adapter,GenericAccessRegistry.Resolve(native,"late.first",array[typeof(int)],typeof(int))))
  throw System.Exception("a late profile did not retain its resolved adapter");
System.Console.WriteLine(42);
''')
built = subprocess.run([*common, str(program), '-out:' + str(work / 'program.dll')],
                       capture_output=True, text=True, timeout=120)
assert built.returncode == 0, built.stdout + built.stderr
ran = subprocess.run(['dotnet', str(work / 'program.dll'), str(work / 'Provider.dll')],
                     capture_output=True, text=True, timeout=30)
assert ran.returncode == 0 and ran.stdout.strip() == '42', ran.stdout + ran.stderr
print('PASS: generic adapter discovery after a miss and a dynamic assembly load', flush=True)
