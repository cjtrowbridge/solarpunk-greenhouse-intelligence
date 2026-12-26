"""Exercise device protocols and combined sampling.
Mocks replace external hardware and camera commands.
"""
import io
import unittest
from unittest.mock import patch
import hub


class HubTest(unittest.TestCase):
    def test_resync_and_atmospheric_values(self):
        frame = b'BM\x00\x1c' + bytes(6) + bytes.fromhex('0001 0010 0123') + bytes(14)
        good = frame + sum(frame).to_bytes(2, 'big')
        stream = io.BytesIO(b'junk' + frame + b'xx' + good)
        self.assertEqual(hub.particles(stream), dict(pm1=1, pm25=16, pm10=291))

    def test_counter(self):
        with patch('hub.time.monotonic', side_effect=[0, 1, 50, 59, 60, 61]):
            count = hub.Counter()
            count.pulse()
            count.pulse()
            self.assertIsNone(count.cpm())
            self.assertEqual(count.cpm(), 2)
            self.assertEqual(count.cpm(), 1)

    def test_weather_conversion(self):
        self.assertEqual(hub.convert_weather(dict(c=0, hpa=1013.25)), dict(f=32, mmhg=760))
        self.assertEqual(hub.convert_weather(dict(c=-40, hpa=1000, rh=42.1)),
                         dict(f=-40, mmhg=750.06, rh=42.1))

    def test_display(self):
        rows = hub.lines(dict(f=75.2, mmhg=750.06, pm25=11, pm10=22, cpm=0))
        self.assertEqual(list(map(len, rows)), [20]*4)
        self.assertEqual(rows[0].strip(), '75.2 F')
        self.assertEqual(rows[1].strip(), '750.1 mmHg')
        self.assertNotIn('RH', rows[0])
        self.assertIn('CPM 0', rows[3])
        self.assertIn('RH', hub.lines(dict(f=75.2, mmhg=750.06, rh=69))[0])

    def test_sensor_selection(self):
        with patch('smbus2.SMBus') as bus, patch('bmp280.BMP280') as bmp:
            bus.return_value.read_byte_data.return_value = 0x58
            bmp.return_value.temperature = 22
            bmp.return_value.pressure = 990
            self.assertEqual(hub.weather_reader(0x76)(), dict(c=22, hpa=990))
            bus.return_value.read_byte_data.return_value = 0
            with self.assertRaises(ValueError):
                hub.weather_reader(0x77)

    def test_auto_weather(self):
        with patch("smbus2.SMBus") as bus:
            bus.read_byte_data.side_effect = [OSError(), 0x60, 0x58, 0x58]
            self.assertEqual(hub.detect_bme(bus), 0x77)
            with self.assertRaises(RuntimeError):
                hub.detect_bme(bus)

    def test_humidity(self):
        with patch('smbus2.SMBus') as bus, patch('bme280.load_calibration_params'), \
                patch('bme280.sample') as sample:
            bus.return_value.read_byte_data.return_value = 0x60
            sample.return_value.humidity = 72
            self.assertEqual(hub.weather_reader(0x77)()['rh'], 72)

    def test_combined_run(self):
        import contextlib
        import json
        import sys
        import tempfile
        from pathlib import Path
        from unittest.mock import Mock
        frame = b'BM\x00\x1c' + bytes(26)
        with tempfile.TemporaryDirectory() as tmp:
            image = Path(tmp) / 'latest.jpg'
            args = ['hub.py', '--weather', '0x76', '--lcd', '0x27',
                    '--uart', '/dev/ttyAMA0', '--geiger', '--camera', str(image), '--publish', str(Path(tmp) / 'sample.json'), '--once']
            with contextlib.ExitStack() as stack:
                stack.enter_context(patch.object(sys, 'argv', args))
                stack.enter_context(patch.dict(sys.modules, gpiozero=Mock()))
                lcd = stack.enter_context(patch('RPLCD.i2c.CharLCD'))
                weather = stack.enter_context(patch('hub.weather_reader'))
                weather.return_value.return_value = dict(c=20, hpa=999)
                uart = stack.enter_context(patch('serial.Serial'))
                uart.return_value.read = io.BytesIO(frame + sum(frame).to_bytes(2, 'big')).read
                capture = stack.enter_context(patch('subprocess.run'))
                capture.side_effect = lambda cmd, **kw: Path(cmd[-1]).write_bytes(b'photo')
                out = stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
                hub.main()
                self.assertEqual(image.read_bytes(), b'photo')
                self.assertEqual(lcd.return_value.write_string.call_count, 4)
                sample = json.loads((Path(tmp) / 'sample.json').read_text())
                writes = lcd.return_value.write_string.call_args_list
                self.assertEqual(sample['lcd']['rows'], [call.args[0] for call in writes])
                self.assertTrue(sample['lcd']['connected'])
                record = json.loads(out.getvalue())
                self.assertEqual(record['f'], 68)
                self.assertEqual(record['mmhg'], 749.31)
                weather = sample['sensors']['weather']['readings']
                self.assertEqual(weather['f'], dict(value=68, unit='°F'))
                self.assertEqual(weather['mmhg'], dict(value=749.31, unit='mmHg'))
                self.assertEqual(record['pm25'], 0)
                self.assertIsNone(record['cpm'])


class SnapshotTest(unittest.TestCase):
    def test_live_contract(self):
        from datetime import datetime, timezone, timedelta
        import json
        from pathlib import Path
        import tempfile
        import time
        import telemetry

        now = datetime.now(timezone.utc)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'telemetry.json'
            for stamp in (now - timedelta(minutes=2), now):
                telemetry.publish(path, dict(utc=stamp.isoformat(), f=-2, mmhg=740), time.monotonic(), hub.lines({}))
                sample = json.loads(path.read_text())
                if stamp == now:
                    self.assertEqual(telemetry.verify(sample, ['--weather']), stamp)
                else:
                    with self.assertRaises(ValueError):
                        telemetry.verify(sample, ['--weather'])
            with self.assertRaises(ValueError):
                telemetry.verify(sample, ['--weather', '--uart'])
            sample['sensors']['weather']['readings']['f']['value'] = None
            with self.assertRaises(ValueError):
                telemetry.verify(sample, ['--weather'])

    def test_camera_frames(self):
        from camera import frames
        from unittest.mock import Mock
        stream = Mock()
        jpeg = b'\xff\xd8test\xff\xd9'
        stream.read1.side_effect = [jpeg[:-1], jpeg[-1:] + jpeg + jpeg[:3], b'']
        self.assertEqual(list(frames(stream)), [jpeg, jpeg])
