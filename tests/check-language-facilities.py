#!/usr/bin/env python3
"""Run the language facilities against one paired toolchain, retaining every suite result."""
import argparse
import json
import pathlib
import subprocess
import sys
import time

repo = pathlib.Path(__file__).resolve().parents[1]
suites = {
    'runtime': ('check-language-runtime.py', []),
    'type-flow': ('check-type-flow.py', []),
    'access-discovery': ('check-generic-access-discovery.py', []),
    'pseudo': ('check-pseudo-declarations.py', []),
    'kind-boundaries': ('check-kind-boundaries.py', []),
    'kind-incremental': ('check-kinds-incremental.py', []),
    'higher-kind-access': ('check-pseudo-declarations.py', [
        '--case', 'constructor-property', '--case', 'constructor-set',
        '--case', 'constructor-method', '--case', 'constructor-forward',
        '--case', 'constructor-polymorphic', '--case', 'constructor-key-profile',
        '--case', 'constructor-source-fields', '--case', 'constructor-recursive-growing',
        '--case', 'constructor-recursive-abstract']),
    'higher-kind-dll': ('check-pseudo-declarations.py', ['--case', 'dll-access']),
    'ownership': ('check-ownership.py', []),
    'resources': ('check-ownership-resources.py', []),
    'partial-moves': ('check-ownership-resources.py', [
        '--case', 'tuple-cleanup', '--case', 'tuple-partial-move',
        '--case', 'tuple-partial-siblings', '--case', 'tuple-partial-repeat',
        '--case', 'tuple-partial-whole']),
    'policy-fields': ('check-ownership-resources.py', [
        '--case', 'field-cleanup', '--case', 'field-partial-move',
        '--case', 'field-replace', '--case', 'field-reinitialize',
        '--case', 'field-partial-repeat', '--case', 'field-partial-whole']),
    'field-boundaries': ('check-ownership-fields.py', []),
    'field-access': ('check-field-access.py', []),
    'ownership-contracts': ('check-ownership-contracts.py', []),
    'result-origins': ('check-result-origins.py', []),
    'borrowed-projections': ('check-borrowed-projections.py', []),
    'ownership-dispatch': ('check-ownership-dispatch.py', []),
    'immutable': ('check-immutable-policies.py', []),
    'snapshots': ('check-snapshots.py', []),
    'snapshot-incremental': ('check-snapshot-incremental.py', []),
    'cells': ('check-cell-references.py', []),
    'nonlocal-cells': ('check-nonlocal-references.py', []),
    'thread-contracts': ('check-thread-contracts.py', []),
    'synchronization': ('check-synchronization.py', []),
    'effects': ('check-effects.py', []),
    'source-effects-dll': ('check-source-effects-dll.py', []),
    'source-callables': ('check-source-callables.py', []),
    'native-effect-boundaries': ('check-native-effect-boundaries.py', []),
    'resumable-references': ('check-resumable-references.py', []),
    'effect-coroutines': ('check-effect-coroutines.py', []),
    'debugger': ('check-debugger.py', []),
    'resumable-references-serial': ('check-resumable-references.py', [
        '--mode', 'source', '--source-option=-parallel-', '--case', 'shared-cell',
        '--case', 'aliased-parameters', '--case', 'generic', '--case', 'local-function',
        '--case', 'saved-multishot', '--case', 'virtual-dispatch', '--case', 'interface-dispatch']),
    'resumable-references-parallel': ('check-resumable-references.py', [
        '--mode', 'source', '--source-option=-parallel', '--case', 'shared-cell',
        '--case', 'aliased-parameters', '--case', 'generic', '--case', 'local-function',
        '--case', 'saved-multishot', '--case', 'virtual-dispatch', '--case', 'interface-dispatch']),
    'resumable-dispatch': ('check-resumable-dispatch.py', []),
    'resumable-dispatch-dll': ('check-resumable-dispatch.py', ['--dll']),
    'resumable-dispatch-external': ('check-resumable-dispatch.py', ['--dll', '--external-implementation']),
    'composition': ('check-facilities-composition.py', []),
    'effect-formulas': ('check-effect-formulas.py', []),
    'effect-diagnostics': ('check-effect-diagnostics.py', []),
    'effect-incremental': ('check-effects-incremental.py', []),
    'freshness-incremental': ('check-freshness-incremental.py', []),
    'freshness-field-incremental': ('check-freshness-incremental.py', ['--field-initializer']),
    'effect-types': ('check-effect-types.py', []),
    'macro-zones': ('check-macro-zones.py', []),
    'scripting': ('check-scripting.py', []),
}
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--toolchain', type=pathlib.Path, required=True)
parser.add_argument('--suite', action='append', choices=suites, help='select suites; default: all')
parser.add_argument('--output', type=pathlib.Path, required=True)
parser.add_argument('--timeout', type=int, default=7200, help='maximum seconds per suite')
args = parser.parse_args()
tc = args.toolchain.resolve()
output = args.output.resolve()
output.mkdir(parents=True, exist_ok=True)
results = []
for name in args.suite or suites:
    filename, extra = suites[name]
    command = [sys.executable, str(repo / 'tests' / filename), '--toolchain', str(tc), *extra]
    if name == 'scripting':
        command.extend(['--references', str(tc / 'references')])
    log = output / (name + '.log')
    started = time.monotonic()
    print('RUN:', name, flush=True)
    with log.open('w') as stream:
        try:
            code = subprocess.run(command, cwd=repo, stdout=stream, stderr=subprocess.STDOUT,
                                  timeout=args.timeout).returncode
        except subprocess.TimeoutExpired:
            stream.write('\nSuite exceeded its time limit.\n')
            code = 124
    results.append({'suite': name, 'command': command, 'exit_code': code,
                    'seconds': round(time.monotonic() - started, 2), 'log': str(log)})
    (output / 'results.json').write_text(json.dumps({'toolchain': str(tc), 'suites': results}, indent=2) + '\n')
    print(('PASS:' if code == 0 else 'FAIL:'), name, '(' + str(log) + ')', flush=True)
raise SystemExit(1 if any(result['exit_code'] for result in results) else 0)
