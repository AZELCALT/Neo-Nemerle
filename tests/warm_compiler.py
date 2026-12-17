"""Compiles the suites' small programs in compilers that stay open (`ncc --worker').

Scripts that use nothing but the script itself run the same way (`nscript --worker').

Starting a compiler costs seconds and compiling a test a fraction of one. install() makes subprocess.run send a command
`dotnet .../ncc.exe ...' to a worker of this process when nothing of it can outlive the compilation: no library or macro
of the test is loaded (an assembly is loaded once for a process, also when the file changes), the environment is the
process's own, and it asks for no option that concerns the compiler's process. Everything else, and a compilation whose
worker ends or is late, runs as written.

NEMERLE_WARM_COMPILER=1 turns it on (bootstrap.py does). NEMERLE_WARM_COMPILER=check runs every such command both ways
and fails when the exit code, the messages or the files written differ.
"""
import atexit
import base64
import os
import pathlib
import queue
import re
import subprocess
import sys
import threading

plain_run = subprocess.run
mode = os.environ.get('NEMERLE_WARM_COMPILER', '')
PER_WORKER = 150      # compilations before a worker is replaced: its assemblies and caches are never freed
idle = {}             # toolchain -> workers waiting
guard = threading.Lock()
counts = {'warm': 0, 'fallback': 0}
# what a suite leaves beside its scripts that no script loads
OWN = {'Nemerle.dll', 'main.dll', 'program.dll'}
OPTIONS = ('-parallel', '-out:', '-target-references:', '-no-color', '-launcher', '-nowarn', '-warn', '-target:', '-define:', '-d:',
           '-source-root:', '-debug', '-no-continuation-section', '-g+', '-g-')


class Worker:
    def __init__(self, compiler):
        self.process = subprocess.Popen(['dotnet', compiler, '--worker'], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.DEVNULL, text=True)
        self.used = 0
        self.answers = queue.Queue()
        threading.Thread(target=self.read, daemon=True).start()

    def read(self):
        for line in self.process.stdout: self.answers.put(line)
        self.answers.put(None)

    def compile(self, folder, arguments, timeout):
        """(exit code, output, errors), or None when the worker ended or is late."""
        self.used += 1
        fields = ['.' + base64.b64encode(x.encode()).decode() for x in [folder, *arguments]]
        try:
            self.process.stdin.write(' '.join(fields) + '\n')
            self.process.stdin.flush()
            line = self.answers.get(timeout=timeout)
        except (OSError, queue.Empty): line = None
        parts = line.split() if line else []
        if len(parts) != 3 or not all(p.startswith('.') for p in parts[1:]): return None
        return int(parts[0]), *(base64.b64decode(p[1:]).decode() for p in parts[1:])

    def stop(self):
        self.process.kill()
        self.process.wait()


def suits(command, options):
    if not isinstance(command, (list, tuple)) or len(command) < 3: return False
    if any(not isinstance(c, (str, os.PathLike)) for c in command): return False
    tool = pathlib.Path(command[1]).name
    if command[0] != 'dotnet' or tool not in ('ncc.exe', 'nscript.exe'): return False
    if set(options) - {'capture_output', 'text', 'timeout', 'cwd', 'check', 'stdout', 'stderr', 'env'}: return False
    if not options.get('text') or options.get('env') not in (None, dict(os.environ)): return False
    if not options.get('capture_output') and not (options.get('stdout') == subprocess.PIPE
                                                  and options.get('stderr') in (subprocess.PIPE, subprocess.STDOUT)): return False
    if tool == 'nscript.exe': return suits_script(command, options)
    for argument in map(os.fspath, command[2:]):
        if argument.startswith('-'):
            if not argument.startswith(OPTIONS): return False
        elif not argument.endswith(('.n', '.ns')): return False
    return True


def suits_script(command, options):
    """`run one.ns', with a cache of its own or none, and no library in reach: beside it or named in it."""
    arguments = list(map(os.fspath, command[2:]))
    if arguments[:1] == ['--cache-dir']: arguments = arguments[2:]
    if len(arguments) not in (2, 3) or arguments[0] != 'run' or arguments[2:] not in ([], ['--no-cache']): return False
    if 'NEMERLE_SCRIPT_PATH' in os.environ: return False
    script = pathlib.Path(options.get('cwd') or '.') / arguments[1]
    if script.name.count('.') != 1 or not script.is_file(): return False
    if any(line.lstrip().startswith(('#', 'package ', 'reference ')) for line in script.read_text(errors='replace').splitlines()): return False
    return {f.name for f in script.parent.resolve().glob('*.dll')} <= OWN


def warm(command, options):
    compiler = str(pathlib.Path(command[1]).resolve())
    with guard:
        waiting = idle.setdefault(compiler, [])
        worker = waiting.pop() if waiting else None
    if worker is None: worker = Worker(compiler)
    answer = worker.compile(os.path.abspath(options.get('cwd') or os.getcwd()), list(map(os.fspath, command[2:])), options.get('timeout') or 600)
    if answer is None or worker.used >= PER_WORKER: worker.stop()
    else:
        with guard: idle[compiler].append(worker)
    if answer is None: return None
    code, out, err = answer
    if options.get('stderr') == subprocess.STDOUT: out, err = out + err, None
    return subprocess.CompletedProcess(command, code, out, err)


def named(result):
    """Without the numbers in made-up names (the compiler's threads take them in the order they come, and a script's are
    random) and the runtime's own lines of a stack trace."""
    text = re.sub(r'(_N_\w*?_)\d+', r'\1', repr(result))
    return re.sub(r'(\\n)   at System\.(?:(?!\\n).)*', '', re.sub(r'(__script_)[0-9a-f]{32}', r'\1', text))


def written(command, options):
    """The files a command writes: those named as its output."""
    out = next((os.fspath(c)[5:] for c in command if os.fspath(c).startswith('-out:')), None)
    if out is None: return {}
    out = pathlib.Path(options.get('cwd') or '.') / out
    return {p.name: p.stat().st_size for p in (out, out.with_suffix('.pdb'), out.with_suffix('')) if p.is_file()}


def run(*arguments, **options):
    if len(arguments) != 1 or not suits(arguments[0], options): return plain_run(*arguments, **options)
    command = arguments[0]
    result = warm(command, options)
    counts['warm' if result else 'fallback'] += 1
    if result is None: return plain_run(command, **options)
    if mode == 'check':
        got = result.returncode, result.stdout, result.stderr, written(command, options)
        fresh = plain_run(command, **{**options, 'check': False})
        want = fresh.returncode, fresh.stdout, fresh.stderr, written(command, options)
        if named(got) != named(want):
            print('WARM COMPILER DIFFERS:', ' '.join(map(os.fspath, command)), '\n  worker:', got, '\n  fresh: ', want, file=sys.stderr, flush=True)
            os._exit(99)
    if options.get('check') and result.returncode != 0:
        raise subprocess.CalledProcessError(result.returncode, command, result.stdout, result.stderr)
    return result


def stop_all():
    for workers in idle.values():
        for worker in workers: worker.stop()
    if os.environ.get('NEMERLE_WARM_COMPILER_REPORT'):
        print('warm compiler:', counts, file=sys.stderr, flush=True)


def install():
    if mode not in ('1', 'check') or subprocess.run is run: return
    subprocess.run = run
    atexit.register(stop_all)
