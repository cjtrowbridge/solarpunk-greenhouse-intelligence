"""Select the host bootstrap version.
Forward command arguments and exit status using the current interpreter.
"""
import os
from pathlib import Path
import sys

os.chdir(Path(__file__).resolve().parents[1])
os.execv(sys.executable, [sys.executable, '-B', 'scripts/bootstrap-v1.py', *sys.argv[1:]])
