"""Read a continuous MJPEG stream from Raspberry Pi camera tools.
Atomically replace only the latest frame in a systemd-managed RAM directory.
"""
from pathlib import Path
import subprocess


def frames(stream):
    buffer = bytearray()
    while True:
        chunk = stream.read1(65536)
        if not chunk:
            break
        buffer.extend(chunk)
        while True:
            end = buffer.find(b'\xff\xd9')
            if end == -1:
                break
            if not buffer.startswith(b'\xff\xd8'):
                raise ValueError('Invalid camera frame')
            yield bytes(buffer[:end+2])
            del buffer[:end+2]
        if len(buffer) > 4000000:
            raise ValueError('Missing JPEG boundary')


def main():
    directory = Path('/run/greenhouse-camera')
    temp = directory / 'frame.tmp'
    command = ['rpicam-vid', '-n', '-t', '0', '--codec', 'mjpeg', '--width', '960',
               '--height', '540', '--framerate', '6', '--quality', '80', '-o', '-']
    with subprocess.Popen(command, stdout=subprocess.PIPE) as camera:
        try:
            for frame in frames(camera.stdout):
                temp.write_bytes(frame)
                temp.replace(directory / 'frame.jpg')
        finally:
            camera.terminate()


if __name__ == '__main__':
    main()
