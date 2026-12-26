"""Translate hub samples to the public API and verify live device coverage.
Write on the same filesystem as Apache's read-only snapshot alias.
"""
from datetime import datetime, timedelta, timezone
import json
import math
import os
import time

GROUPS = {
    'weather': {'f': '°F', 'mmhg': 'mmHg', 'rh': '%'},
    'particles': {'pm1': 'µg/m³', 'pm25': 'µg/m³', 'pm10': 'µg/m³'},
    'geiger': {'cpm': 'CPM'},
}


def publish(path, data, started, rows, connected=False, live=False):
    observed = datetime.fromisoformat(data['utc'])
    sensors = {}
    for name, units in GROUPS.items():
        readings = {key: {'value': data[key], 'unit': unit}
                    for key, unit in units.items() if key in data}
        if readings:
            ready = all(item['value'] is not None for item in readings.values())
            sensors[name] = dict(health='online' if ready else 'warming',
                                 observed_at=data['utc'], readings=readings)
    snapshot = dict(schema_version=2, generated_at=data['utc'],
                    expires_at=(observed + timedelta(seconds=60)).isoformat(),
                    daemon=dict(status='running', uptime_s=int(time.monotonic()-started)),
                    lcd=dict(rows=rows, connected=connected),
                    camera=dict(live=live, url='/camera.jpg' if live else None),
                    sensors=sensors)
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(snapshot, allow_nan=False))
    os.chmod(temp, 0o644)
    temp.replace(path)


def verify(snapshot, args):
    now = datetime.now(timezone.utc)
    generated = datetime.fromisoformat(snapshot['generated_at'])
    expires = datetime.fromisoformat(snapshot['expires_at'])
    if not generated <= now < expires == generated + timedelta(seconds=60):
        raise ValueError('invalid observation time')
    if snapshot['schema_version'] != 2 or snapshot['daemon']['status'] != 'running':
        raise ValueError('invalid daemon status')
    rows = snapshot['lcd']['rows']
    if len(rows) != 4 or any(len(row) != 20 for row in rows):
        raise ValueError('invalid LCD geometry')
    if snapshot['lcd']['connected'] != ('--lcd' in args):
        raise ValueError('LCD configuration mismatch')
    if snapshot['camera']['live'] != ('--live-camera' in args):
        raise ValueError('camera configuration mismatch')
    expected = {'--weather': 'weather', '--uart': 'particles', '--geiger': 'geiger'}
    required = {name for flag, name in expected.items() if flag in args}
    if not required or set(snapshot['sensors']) != required:
        raise ValueError('sensor inventory mismatch')
    for name in required:
        device = snapshot['sensors'][name]
        if device['health'] != 'online' or device['observed_at'] != snapshot['generated_at']:
            raise ValueError(name + ' unavailable')
        for key, unit in GROUPS[name].items():
            if key == 'rh' and 'bme280' not in args and key not in device['readings']:
                continue
            reading = device['readings'][key]
            value = reading['value']
            if reading['unit'] != unit or type(value) not in (int, float) or not math.isfinite(value):
                raise ValueError('invalid ' + key)
            if key == 'rh' and value > 100:
                raise ValueError('humidity out of range')
            if key != 'f' and value < 0:
                raise ValueError('negative ' + key)
    return generated
