"""Deploy tested main to a private list of SSH aliases.
Accept only public GitHub repository URLs and constrained device flags.
Record progress by target number without copying private values into reports.
"""
import argparse
import json
from pathlib import Path
import re
import shlex
import subprocess
import sys
from datetime import datetime, timezone

import yaml


def git(*args):
    return subprocess.check_output(['git', *args], text=True).strip()


def targets():
    try:
        config = yaml.safe_load(Path('api.yaml').read_text())
        hosts = config['hosts']
    except (yaml.YAMLError, KeyError, TypeError):
        raise ValueError('Check api.yaml syntax and hosts list') from None
    if not isinstance(hosts, list) or not hosts:
        raise ValueError('Missing hosts')
    result = {}
    for host in hosts:
        if not isinstance(host, dict) or set(host) != {'ssh', 'sensors'}:
            raise ValueError('Each host needs ssh and sensors')
        alias = host['ssh']
        if not isinstance(alias, str) or not re.fullmatch(r'[\w][\w.@-]*', alias) or alias in result:
            raise ValueError('Invalid or duplicate SSH target')
        args = host['sensors']
        if not isinstance(args, list) or not all(isinstance(arg, str) for arg in args):
            raise ValueError('Expected a list of quoted sensor options')
        allowed = {'--weather': ['0x76', '0x77', 'bme280'], '--uart': ['/dev/serial0'],
                   '--lcd': [hex(i) for i in (*range(32, 40), *range(56, 64))],
                   '--camera': ['latest.jpg'], '--geiger': [], '--live-camera': []}
        flags = set()
        values = iter(args)
        for flag in values:
            if flag not in allowed or flag in flags:
                raise ValueError('Invalid sensor flag')
            flags.add(flag)
            if allowed[flag] and next(values, None) not in allowed[flag]:
                raise ValueError('Invalid sensor option')
        if '--live-camera' in flags and '--camera' in flags:
            raise ValueError('Select either live video or periodic stills')
        if not flags.intersection({'--weather', '--uart', '--geiger'}):
            raise ValueError('Select at least one measurement source')
        result[alias] = args
    return result


def remote(repo, revision, args):
    install = shlex.join(['python3', 'scripts/install.py', *args])
    return f"""set -eu
if test -t 0; then sudo -v; else sudo -n true; fi
if ! command -v git >/dev/null || ! command -v apache2ctl >/dev/null; then
    sudo -n apt-get update
    sudo -n apt-get install -y git
fi
dir="$HOME/solarpunk-greenhouse-intelligence"
if ! test -d "$dir/.git"; then git clone --branch main {repo} "$dir"; fi
cd "$dir"
test "$(git remote get-url origin)" = "{repo}"
test "$(git branch --show-current)" = main
test -z "$(git status --porcelain)"
git fetch origin main
test "$(git rev-parse FETCH_HEAD)" = {revision}
git merge --ff-only FETCH_HEAD
test "$(git rev-parse HEAD)" = {revision}
{install}"""


def record(event):
    events.append(event)
    print(event, flush=True)
    report.with_suffix('.json').write_text(json.dumps(events, indent=2))
    report.with_suffix('.md').write_text('# Greenhouse build\n\n' + ''.join('- '+e+'\n' for e in events))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--test', action='store_true')
    options = parser.parse_args()
    record('Running unit tests')
    subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', 'src'], check=True)
    record('Tests passed')
    if options.test:
        return
    hosts = targets()
    revision = git('rev-parse', 'HEAD')
    if git('branch', '--show-current') != 'main' or git('status', '--porcelain'):
        raise ValueError('Commit reviewed changes on main first')
    match = re.fullmatch(r'(?:https://github.com/|git@github.com:)([\w.-]+/[\w.-]+)', git('remote', 'get-url', 'origin'))
    if not match:
        raise ValueError('Expected a public GitHub origin')
    repo = 'https://github.com/' + match[1]
    record('Pushing ' + revision)
    subprocess.run(['git', 'push', 'origin', 'HEAD:main'], check=True)
    for number, (alias, args) in enumerate(hosts.items(), 1):
        record(f'Installing target {number}')
        subprocess.run(['ssh', '-t' if sys.stdin.isatty() else '-T', '-o', 'BatchMode=yes',
                        '-o', 'ConnectTimeout=10', alias, remote(repo, revision, args)],
                       check=True, timeout=1200)
        record(f'Target {number} verified')


if __name__ == '__main__':
    events = []
    report = Path('.runs') / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%f')
    report.parent.mkdir(exist_ok=True)
    try:
        main()
    except KeyboardInterrupt:
        record('Interrupted')
        sys.exit(130)
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        record('Failed during previous step: ' + type(exc).__name__)
        if isinstance(exc, ValueError):
            print(exc, file=sys.stderr)
        sys.exit(1)
    record('Complete')
