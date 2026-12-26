"""Sample configured Pi sensors with optional LCD and camera output.
Emit JSON records on stdout and optionally publish an atomic web snapshot.
"""
import argparse
from collections import deque
from datetime import datetime, timezone
import json
from pathlib import Path
import struct
import subprocess
from threading import Lock
import time
import telemetry


def particles(port):
    """Find the next valid 32-byte PMS5003 active-mode atmospheric frame."""
    data = bytearray()
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        data.extend(port.read(1))
        while len(data) >= 32:
            if (data[:4] == b'BM\x00\x1c'
                    and sum(data[:30]) == int.from_bytes(data[30:], 'big')):
                if data[29]:
                    raise RuntimeError(f'PMS5003 error {data[29]}')
                return dict(zip(('pm1', 'pm25', 'pm10'),
                                struct.unpack_from('>HHH', data, 10)))
            del data[0]
    raise TimeoutError('No valid PMS5003 frame in 8 s. Check UART, TX and power.')


def weather_address(value):
    if value == 'bme280':
        return value
    return int(value, 0)


def detect_bme(bus):
    for address in (0x76, 0x77):
        try:
            if bus.read_byte_data(address, 0xD0) == 0x60:
                return address
        except OSError:
            continue
    raise RuntimeError('BME280 not detected at 0x76 or 0x77')


def weather_reader(address):
    from smbus2 import SMBus
    bus = SMBus(1)
    if address == 'bme280':
        address = detect_bme(bus)
    chip = bus.read_byte_data(address, 0xD0)
    if chip == 0x60:
        import bme280
        calibration = bme280.load_calibration_params(bus, address)

        def read():
            sample = bme280.sample(bus, address, calibration)
            return dict(c=sample.temperature, hpa=sample.pressure, rh=sample.humidity)
    elif chip == 0x58:
        from bmp280 import BMP280
        sensor = BMP280(i2c_addr=address, i2c_dev=bus)

        def read():
            sensor.update_sensor()
            return dict(c=sensor.temperature, hpa=sensor.pressure)
    else:
        raise ValueError(f'Unexpected ID {chip:#x} at {address:#x}')
    return read


class Counter:
    """Count active-low edges over the last complete minute."""
    def __init__(self):
        self.events = deque()
        self.lock = Lock()
        self.start = time.monotonic()

    def pulse(self):
        with self.lock:
            self.events.append(time.monotonic())

    def cpm(self):
        with self.lock:
            now = time.monotonic()
            while self.events and self.events[0] <= now - 60:
                self.events.popleft()
            return len(self.events) if now - self.start >= 60 else None


def convert_weather(raw):
    """Convert sensor-native Celsius and hPa before rounding for publication."""
    readings = dict(f=round(raw['c'] * 9 / 5 + 32, 2),
                    mmhg=round(raw['hpa'] * 100 / 133.322387415, 2))
    if 'rh' in raw:
        readings['rh'] = round(raw['rh'], 2)
    return readings


def lines(data):
    rows = ['Solarpunk hub', '', '', '']
    if 'f' in data:
        rows[0] = f"{data['f']:.1f} F"
        if 'rh' in data:
            rows[0] += f" RH {data['rh']:.1f}%"
        rows[1] = f"{data['mmhg']:.1f} mmHg"
    if 'pm25' in data:
        rows[2] = f"2.5:{data['pm25']} 10:{data['pm10']}"
    if 'cpm' in data:
        rows[3] = 'CPM warming up' if data['cpm'] is None else f"CPM {data['cpm']}"
    return [row[:20].ljust(20) for row in rows]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--weather', metavar='ADDR', type=weather_address, choices=(0x76, 0x77, 'bme280'))
    p.add_argument('--lcd', metavar='ADDR', type=lambda s: int(s, 0),
                   choices=(*range(0x20, 0x28), *range(0x38, 0x40)))
    p.add_argument('--uart', help='PMS5003 serial device')
    p.add_argument('--geiger', action='store_true', help='conditioned GPIO17 pulses')
    p.add_argument('--camera', type=Path, help='replace this JPEG every 5 minutes')
    p.add_argument('--live-camera', action='store_true')
    p.add_argument('--publish', type=Path)
    p.add_argument('--once', action='store_true')
    args = p.parse_args()
    if not any((args.weather, args.lcd, args.uart, args.geiger, args.camera)):
        p.error('Select at least one device')
    if args.weather:
        read = weather_reader(args.weather)
    if args.lcd:
        from RPLCD.i2c import CharLCD
        lcd = CharLCD('PCF8574', args.lcd, port=1, cols=20, rows=4,
                      auto_linebreaks=False)
    if args.geiger:
        from gpiozero import DigitalInputDevice
        pin = DigitalInputDevice(17, pull_up=None, active_state=False)
        counter = Counter()
        pin.when_activated = counter.pulse
    if args.uart:
        import serial
        port = serial.Serial(args.uart, 9600, timeout=0.5)
    started = time.monotonic()
    next_photo = 0
    while True:
        if args.camera and time.monotonic() >= next_photo:
            temp = args.camera.with_suffix('.part.jpg')
            subprocess.run(['rpicam-still', '-n', '-t', '2000', '-o', str(temp)],
                           check=True, timeout=30)
            temp.replace(args.camera)
            next_photo = time.monotonic() + 300
        data = {}
        if args.uart:
            port.reset_input_buffer()
            data.update(particles(port))
        if args.weather:
            data.update(convert_weather(read()))
        if args.geiger:
            data['cpm'] = counter.cpm()
        data['utc'] = datetime.now(timezone.utc).isoformat()
        rows = lines(data)
        if args.lcd:
            for i, row in enumerate(rows):
                lcd.cursor_pos = (i, 0)
                lcd.write_string(row)
        if args.publish:
            telemetry.publish(args.publish, data, started, rows, bool(args.lcd), args.live_camera)
        print(json.dumps(data), flush=True)
        if args.once:
            break
        time.sleep(5)


if __name__ == '__main__':
    main()
