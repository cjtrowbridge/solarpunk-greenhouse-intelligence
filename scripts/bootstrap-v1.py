"""Check workstation prerequisites and repair local dependencies.
Use Git submodule metadata, a local venv and the framework hook installer.
"""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys


def run(*args):
    return subprocess.run(args, stdout=subprocess.DEVNULL, check=False).returncode == 0


def pinned():
    state = subprocess.check_output(['git', 'submodule', 'status', 'agentic-pipelines'])
    return state.startswith(b' ') and Path('agentic-pipelines/AGENTS.md').is_file()


def framework():
    return run('git', 'submodule', 'update', '--init', 'agentic-pipelines')


def dependencies():
    return python.exists() and run(python, '-B', '-c', """
from importlib.metadata import version
from pathlib import Path
import yaml
for spec in Path('requirements.txt').read_text().splitlines():
    name, expected = spec.split('==')
    assert version(name) == expected
""")


def install():
    if not python.exists():
        if not run(sys.executable, '-m', 'venv', '--without-pip', '.venv'):
            return False
    return run(sys.executable, '-m', 'pip', '--python', '.venv', 'install',
               '-r', 'requirements.txt', 'PyYAML>=6,<7')


def hook(*args):
    return pinned() and dependencies() and run(
        python, '-B', 'agentic-pipelines/scripts/install_source_governance_hook.py',
        '--repo-root', '.', *args)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', action='store_true')
    options = parser.parse_args()
    checks = [
        ('Git', lambda: shutil.which('git'), None),
        ('SSH', lambda: shutil.which('ssh'), None),
        ('framework pin', pinned, framework),
        ('test dependencies', dependencies, install),
        ('commit hook', lambda: hook('--check'), hook),
        ('private api.yaml', lambda: Path('api.yaml').is_file() and
         run('git', 'check-ignore', '-q', 'api.yaml'), None),
    ]
    failed = 0
    for name, probe, repair in checks:
        try:
            ok = probe()
            if not ok and repair and not options.check:
                print('Repairing', name, flush=True)
                ok = repair() and probe()
        except (OSError, subprocess.SubprocessError):
            ok = False
        print('PASS' if ok else 'FAIL', name, flush=True)
        if not ok:
            failed += 1
    print(len(checks) - failed, 'passed,', failed, 'failed')
    return int(bool(failed))


python = Path('.venv/bin/python')
try:
    sys.exit(main())
except KeyboardInterrupt:
    print('Interrupted')
    sys.exit(130)
