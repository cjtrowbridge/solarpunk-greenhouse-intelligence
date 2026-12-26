"""Update the checked-out Pi monitor and verify its HTTP surface.
Requires Raspberry Pi OS, sudo, enabled interfaces and a dedicated service instance.
"""
from getpass import getuser
import json
from pathlib import Path
import subprocess
import sys
import time
from urllib.request import urlopen

sys.path.insert(0, str(Path('src').resolve()))
from telemetry import verify


def run(*args):
    subprocess.run(args, check=True)


def sudo(*args):
    run('sudo', '-n', *args)


def fetch(path, mime):
    with urlopen('http://127.0.0.1/' + path, timeout=4) as response:
        if response.headers.get_content_type() != mime or 'Apache' not in response.headers['Server']:
            raise ValueError('unexpected server or content type')
        return response.read()


def check_camera():
    frames = []
    for attempt in range(2):
        frame = fetch('camera.jpg', 'image/jpeg')
        if not frame.startswith(b'\xff\xd8') or not frame.endswith(b'\xff\xd9'):
            raise ValueError('invalid camera frame')
        frames.append(frame)
        time.sleep(0.4)
    if frames[0] == frames[1]:
        raise ValueError('camera frame unchanged')


def smoke(unit, args):
    for service in ('apache2', unit):
        for check in ('is-active', 'is-enabled'):
            run('systemctl', check, '--quiet', service)
    dashboard = Path('src/dashboard.html').read_bytes()
    for path in ('', 'index.html', 'dashboard/', 'dashboard'):
        if fetch(path, 'text/html') != dashboard:
            raise ValueError(f'wrong dashboard version at /{path}')
    first = None
    error = 'waiting for new sample'
    deadline = time.monotonic() + 105
    while time.monotonic() < deadline:
        try:
            raw = fetch('telemetry.json', 'application/json')
            stamp = verify(json.loads(raw), args)
            if first and stamp > first:
                if '--camera' in args and not Path('latest.jpg').is_file():
                    raise ValueError('camera unavailable')
                if '--live-camera' in args:
                    check_camera()
                print('PASS Apache dashboard and advancing telemetry for all configured sensors')
                return
            first = stamp
            error = 'telemetry stopped advancing'
        except (OSError, KeyError, ValueError, TypeError) as exc:
            error = str(exc)
        time.sleep(2)
    raise SystemExit('Live verification failed: ' + error)


def main(args):
    unit = f'greenhouse@{getuser()}.service'
    sudo('apt-get', 'install', '-y', 'apache2', 'python3-venv', 'python3-gpiozero')
    run('python3', '-m', 'venv', '--system-site-packages', '.venv')
    run('.venv/bin/python', '-m', 'pip', 'install', '-r', 'requirements.txt')
    run('.venv/bin/python', '-m', 'unittest', 'discover', '-s', 'src')
    sudo('install', '-m', '644', 'greenhouse@.service', '/etc/systemd/system/')
    sudo('install', '-D', '-m', '644', 'src/dashboard.html', '/usr/local/share/greenhouse/dashboard.html')
    sudo('install', '-m', '644', 'scripts/greenhouse.conf', '/etc/apache2/conf-available/')
    sudo('install', '-m', '644', 'greenhouse-camera@.service', '/etc/systemd/system/')
    sudo('a2enmod', 'headers')
    sudo('a2enconf', 'greenhouse')
    sudo('apache2ctl', 'configtest')
    sudo('systemctl', 'daemon-reload')
    sudo('systemctl', 'enable', '--now', 'apache2')
    sudo('systemctl', 'reload', 'apache2')
    for flag, device in (('--weather', '/dev/i2c-1'), ('--lcd', '/dev/i2c-1'),
                         ('--uart', '/dev/serial0')):
        if flag in args and not Path(device).exists():
            raise SystemExit('Enable the interface in raspi-config and reboot: ' + device)
    camera = f'greenhouse-camera@{getuser()}.service'
    if '--live-camera' in args:
        sudo('systemctl', 'enable', camera)
        sudo('systemctl', 'restart', camera)
    else:
        sudo('systemctl', 'disable', '--now', camera)
    env = Path('hub.env')
    env.write_text('HUB_ARGS=' + ' '.join(args) + '\n')
    sudo('systemctl', 'enable', unit)
    sudo('systemctl', 'restart', unit)
    smoke(unit, args)


if __name__ == '__main__':
    main(sys.argv[1:])
