"""On PYTHONPATH of a suite, gives it the compilers that stay open (../warm_compiler.py)."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import warm_compiler
sys.path.pop(0)
warm_compiler.install()
