# Solarpunk greenhouse intelligence

Build a Raspberry Pi monitor on a hanging backplate. A 20×4 LCD shows temperature, pressure, particle concentrations and optional radiation counts. A **BME280** adds humidity. A **BMP280** has no humidity sensor. The [Python monitor](hub.py) prints JSON to the terminal or system journal and can retain the latest camera photo locally. No cloud account is required.

This guide targets a Pi 5, Raspberry Pi OS Lite 64-bit and [rev_0004 hardware][cad]. Pi 4 UART and camera differences are included. Software tests use simulated inputs. The photos show a physical assembly, not electrical or environmental certification. Commission one device at a time on a dry bench.

[Assembled front][front] · [Cable routing][side] · [LCD connector][screen] · [40-pin header][pins] · [Troubleshooting](#troubleshooting)

## 1. Gather parts

| Quantity | Item and selection criteria |
|---|---|
| 1 | Raspberry Pi 5 with 40-pin header, active cooler, official 27 W USB-C supply and 32 GB or larger microSD. For Pi 4 use its recommended supply and cooling. |
| 1 | Raspberry Pi OS supported CSI camera, e.g. Camera Module 3, and matching cable. Pi 5 uses a mini 22-pin host connector, Pi 4 a standard 15-pin. Check the camera end too. Choose a mount matching the hole spans below or use an adapter. |
| 1 each | 400-point breadboard about 100 × 60 mm, 40-pin GPIO T-cobbler with keyed ribbon, jumper wires and strain relief. A multimeter is essential. |
| 1 | BMP280 or BME280 breakout explicitly supporting 3.3 V power and I²C, with headers. |
| 1 | 5 V HD44780-compatible LCD 2004 with PCF8574T I²C backpack, conventional P0 RS, P1 RW, P2 E, P3 light, P4–7 data mapping. Check mounting dimensions before ordering. |
| 1 | Bidirectional BSS138 I²C converter with LV, HV, ground and pull-ups on both sides. Use two channels. |
| 1 | Plantower PMS5003, matching 8-pin cable, labeled breakout and a separate strap or cradle. |
| Optional | Enclosed Geiger instrument with documented low-voltage pulse output, suitable tube and supply. See [pulse input](#optional-pulse-input) before connecting. |
| Hardware | Printed plate, two narrow nylon ties roughly 250 mm long (≤5 mm wide, ≤1.5 mm thick), hanging straps ≤20 mm wide, insulated spacers, screws, washers and nuts matching each PCB. Allow four mounting points per board. |
| Tools | Printer or print service, calipers, straightedge, cutters, screwdriver, microSD reader, computer and network or local keyboard/display. Solder loose breakout headers before wiring. |

## 2. Print and assemble

**[Download the printable STL][plate]** · [View in GitHub][model] · [Front][layout] · [Rear][rear] · [Reference mockup STL, do not print][mock] · [Build manifest][manifest]

All CAD links above are pinned to the same [vibe-modeling revision][cad]. For a command-line download on Linux:

```sh
curl -fL https://raw.githubusercontent.com/cjtrowbridge/vibe-modeling/7bce99db718746075c4f6bd412f420d3d329ac37/output/solarpunk_intelligence_hub/solarpunk_intelligence_hub_rev_0004.stl -o hub.stl
echo 'b80413c30819d505d673d7dc3bdf4bab15c215dcec921259f1f7090aa9518e9c  hub.stl' | sha256sum -c -
```

1. Confirm 169 × 194 × 7 mm at 100% scale. Put the flat component face against the bed, rear recesses open upward. A 220 mm square bed allows room for a brim. Start with PETG, your printer's validated profile, 0.2 mm layers, four walls, five top and bottom layers and 25% infill. These are starting settings. Inspect the slicer preview for open holes and channels. Let the plate cool fully and check for bow.
2. Turn it over left to right. Looking at the component face, the portrait Pi is lower left with USB/Ethernet downward, camera directly above it, screen upper right and breadboard below the screen. Compare [the photo][front]. The real LCD can overhang the right edge. Check clearance from the greenhouse frame and hanging straps.
3. Measure center-to-center spans before fitting. Pi 48 × 58 mm in portrait, camera 21 × 12 mm, display 93 × 54 mm. The Ø3.2 mm plate holes take smaller screws too. Use M2.5 where the Pi requires it, smaller hardware for small camera holes and M3 only where it fits. Never force or enlarge PCB holes. For a mismatch use a separate insulating adapter or a compatible module. The [CAD source][cad] contains the dimensions.
4. Insert screws from behind. Flat-bottom Ø7 × 3.5 mm recesses allow heads up to Ø6 × 3 mm. There are no printed standoffs. Use removable insulating spacers tall enough to clear solder tails, the LCD backpack, plugs and camera cable. Start by checking 3 mm under the Pi and 15 mm under the screen and camera. Select under-head screw length from 3.5 mm plate floor + spacer + PCB + washer + nut + two threads. Check each stack before tightening.
5. Route ties through the four Ø10 mm holes and along the recessed rear channels. Keep locks on the front and avoid occupied breadboard contacts. Secure the particle sensor separately above the breadboard, with inlet and outlet clear. Keep its airflow and Pi exhaust away from the weather sensor. Secure the ribbon away from the fan and avoid sharp folds.
6. Check the rear with a straightedge. Nothing should project toward the clear greenhouse wall. Thread the upper hanging slots onto secure supports and use lower slots to stabilize. Keep electronics dry, away from spray and condensation, with drip loops and a ventilated shield. Keep mains equipment outside the wet area. Leave sensor air paths open.

## 3. Wire with all power disconnected

Use [physical pin numbers][pins] on the Pi and BCM labels on the red extender. Align the ribbon's pin 1 stripe with **pin 1 on both ends**. Check continuity end to end because extension boards can reverse orientation. Separate 3.3 V and 5 V rails. Check for existing rail feeds and split rails before adding jumpers. Never join the two positive rails. All low-voltage devices share ground.

| Physical pin | BCM / rail | Connect to |
|---|---|---|
| 1 | 3.3 V | Weather VCC and level converter LV |
| 2 | 5 V | LCD VCC and converter HV |
| 4 | 5 V | PMS5003 pin 1 VCC |
| 6, 9, 14, 20 | GND | Both ground rails, converter ground(s), LCD, weather, PMS pin 2 and optional pulse ground |
| 3 | GPIO2 SDA1 | Weather SDA/SDI and converter LV1 |
| 5 | GPIO3 SCL1 | Weather SCL/SCK and converter LV2 |
| 8 | GPIO14 TX | Optional to PMS pin 4 RX for commands. Leave disconnected for this monitor. |
| 10 | GPIO15 RX | PMS pin 5 TX, 3.3 V serial |
| 11 | GPIO17 | Optional conditioned active-low pulse only |

**Never feed 5 V into Pi GPIO.** Before plugging in modules, check for shorts unpowered. Then power the unloaded extender to measure the rails relative to ground. Shut down and unplug before every wiring change. Do not power the Pi through the breadboard.

### Weather and screen share I²C

```text
Pi GPIO2 ─┬─ weather SDA
          └─ LV1   [converter]   HV1 ─ LCD SDA
Pi GPIO3 ─┬─ weather SCL
          └─ LV2   [converter]   HV2 ─ LCD SCL
3.3 V ────── LV                  HV ── 5 V
GND ──────── GND ─────────────── GND
```

On a six-pin weather breakout, tie CS/CSB high to 3.3 V for I²C. Tie SDO to GND for 0x76 or 3.3 V for 0x77 if the board has no fixed strap. Check its schematic before overriding onboard straps. On four-pin versions scan for the address.

The [pictured LCD][screen] uses white GND, purple VCC, blue SDA and green SCL. Follow printed labels on your own cable. This setup uses a 5 V LCD with translation even if the backlight lights at 3.3 V. Verify the disconnected Pi-side signal lines idle near 3.3 V before attaching GPIO2/3. Keep jumpers short and use 100 kHz I²C.

### Particle sensor and camera

Use the [PMS5003 connector drawing][pms] to identify pin 1. Cable colors and breakout orientation vary. Leave pins 3 SET and 6 RESET open for normal operation and pins 7–8 unused. New modules normally stream at 9600 baud, 8N1. Give the fan at least 30 seconds after startup before using readings. The monitor reads atmospheric PM1, PM2.5 and PM10 in µg/m³.

With power disconnected, open the camera latch, insert the ribbon straight with exposed pads facing connector contacts and close the latch. Use a CAM/DISP socket on Pi 5 or CSI camera socket on Pi 4. Connect the cooler to its designated fan connector if fitted. The camera uses no pins in the table.

### Optional pulse input

Use a keyed, labeled connector for GND and a **3.3 V active-low pulse**, with a third pin reserved for 5 V only if the enclosed instrument explicitly accepts it and the supply has sufficient capacity. Leave that pin disconnected for separately powered instruments. A bare RadiationD-style board can generate hundreds of volts. Keep it out of the greenhouse and off the breadboard. Never connect the tube circuit to the Pi. The pictured listing may omit the tube.

Check the exact board schematic. Some versions label the signal VIN and pull it up to 5 V. Do not infer direction from this name. For a verified 0–5 V digital output use a [5 V tolerant SN74LVC1G17 buffer][buffer] breakout powered from 3.3 V with common ground, signal to A and Y to GPIO17. Use 100 nF local bypass from VCC to ground. For a documented bare open collector with **no** other pull-up, use a 10 kΩ pull-up to 3.3 V. If the interface is unknown, leave it disconnected. Check high and low levels with suitable test equipment before attaching the Pi.

The monitor counts falling edges in a rolling 60-second window. Bench-test the disconnected input using a 10 kΩ pull-up to 3.3 V and momentarily grounding GPIO17 through 1 kΩ. Remove this test circuit before connecting an instrument. Switch bounce can add counts. Linux may miss short pulses. This is experimental telemetry, unsuitable for dose or safety decisions.

## 4. Install Raspberry Pi OS

1. In [Raspberry Pi Imager][imager] select your Pi, Raspberry Pi OS Lite 64-bit (Bookworm or later) and the correct microSD. Writing erases the card. Set hostname `greenhouse`, username `grower`, SSH public key, timezone and Wi-Fi or use Ethernet. Boot and log in locally or with `ssh grower@greenhouse.local`. Use the router's IP listing if local names fail.
2. Install tools as the normal user. The service assumes the repository is directly under that user's home in /home.

```sh
sudo apt update
sudo apt install -y git python3-venv python3-gpiozero python3-lgpio i2c-tools rpicam-apps
sudo usermod -aG i2c,dialout,gpio,video "$USER"
cat /proc/device-tree/model; echo
sudo raspi-config
```

3. Under Interface Options enable I2C. For Serial Port disable the login shell and enable serial hardware. Exit and defer reboot. On Pi 5, edit `sudo nano /boot/firmware/config.txt` and add the following once under an active all-model section. Skip this overlay on Pi 4. Keep camera auto-detection enabled.

```ini
[all]
dtoverlay=uart0-pi5
```

4. Run `sudo reboot`, reconnect and install the monitor. The virtual environment uses system packages for GPIO access.

```sh
cd ~
git clone https://github.com/cjtrowbridge/solarpunk-greenhouse-intelligence.git
cd solarpunk-greenhouse-intelligence
python3 -m venv --system-site-packages .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest -v
.venv/bin/python hub.py --help
```

The [Pi configuration guide][config] and [overlay list][overlays] explain why Pi 5's default serial alias can lead to the debug connector. Use /dev/ttyAMA0 on Pi 5 with the overlay above. Use /dev/serial0 on Pi 4 after disabling the serial console.

## 5. Commission each device

Run from the repository directory. Connect one device at a time with power off. Skip commands for absent devices. Here 0x76 and 0x27 are examples. Substitute the addresses you actually detect everywhere below.

```sh
i2cdetect -y 1
i2cget -y 1 0x76 0xd0
.venv/bin/python hub.py --weather 0x76 --once
.venv/bin/python hub.py --lcd 0x27 --once
```

Look for 0x76 or 0x77 and usually 0x27 (PCF8574 range 0x20–27, A variant 0x38–3F). Read register 0xD0 only on the weather device. ID 0x58 is [BMP280][bmp] and 0x60 is [BME280][bme]. Expect Celsius and hPa, plus RH percent only on BME. The screen test writes “Solarpunk hub”. Adjust the blue contrast screw gently.

```sh
ls -l /dev/ttyAMA0 /dev/serial0
.venv/bin/python hub.py --uart /dev/ttyAMA0 --once
rpicam-hello --list-cameras
.venv/bin/python hub.py --camera latest.jpg --once
file latest.jpg
```

Only the selected UART needs to exist. Expect three particle concentrations and a readable JPEG. For the optional input run `.venv/bin/python hub.py --geiger` for over a minute. CPM starts as null. Verify pulses increment the count. Press Ctrl+C to stop.

## 6. Run continuously

Edit the following line for your addresses and UART. Remove any missing device and its value. Append `--geiger` inside the quotes only after testing the pulse input.

```sh
cd ~/solarpunk-greenhouse-intelligence
echo 'HUB_ARGS="--weather 0x76 --lcd 0x27 --uart /dev/ttyAMA0 --camera latest.jpg"' > hub.env
. ./hub.env
.venv/bin/python hub.py $HUB_ARGS
```

Expect UTC-stamped JSON every five seconds plus sensor read time. The LCD's third row shows PM2.5 and PM10. The camera replaces latest.jpg roughly every five minutes. Copy it from another computer with `scp grower@greenhouse.local:solarpunk-greenhouse-intelligence/latest.jpg .`. Keep camera images private. No automatic uploads or historical database are configured.

Stop the foreground monitor with Ctrl+C before enabling autostart.

```sh
sudo install -m 644 greenhouse@.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now "greenhouse@$USER.service"
sudo systemctl status "greenhouse@$USER.service" --no-pager
sudo journalctl -u "greenhouse@$USER.service" -n 10 --no-pager
```

Reboot once and repeat the last two checks. After changing hub.env run `sudo systemctl restart "greenhouse@$USER.service"`. To disable, run `sudo systemctl disable --now "greenhouse@$USER.service"`. Stop it before using a device from another program. A failed device stops the loop and systemd retries after 15 seconds. Check timestamps before trusting the last LCD reading.

## Troubleshooting

| Symptom | First checks |
|---|---|
| Pi repeatedly resets | Disconnect peripherals with power off. Check PSU, rail polarity, shorts and `vcgencmd get_throttled`. |
| Permission denied | Reboot after group changes. Verify `id` and the device files. |
| No I²C devices | Verify pin 1 orientation, common ground, rail breaks, SDA/SCL and converter sides. Try the weather sensor alone. |
| LCD lights but stays blank | Check contrast, address, backpack mapping and 5 V power. |
| No UART frames | Verify PMS TX reaches physical 10, fan runs, no serial login or second reader, and correct Pi-specific device. Check `pinctrl get 14-15` for UART functions. |
| Camera missing | Shut down, unplug and reseat both ends. Confirm the exact module has [camera driver support][camera]. |
| Temperature reads high | Move the sensor into shaded ambient airflow away from Pi and display heat. |
| No humidity | Read chip ID. Replace a BMP280 with BME280 to obtain humidity. |
| CPM stays zero | Check with the isolated bench test first. Verify the instrument has a compatible tube and documented output. Never probe its high-voltage circuit. |

## License

[CC BY-NC-SA 4.0 International](LICENSE), copied from vibe-modeling.

[plate]: https://github.com/cjtrowbridge/vibe-modeling/raw/7bce99db718746075c4f6bd412f420d3d329ac37/output/solarpunk_intelligence_hub/solarpunk_intelligence_hub_rev_0004.stl
[model]: https://github.com/cjtrowbridge/vibe-modeling/blob/7bce99db718746075c4f6bd412f420d3d329ac37/output/solarpunk_intelligence_hub/solarpunk_intelligence_hub_rev_0004.stl
[mock]: https://github.com/cjtrowbridge/vibe-modeling/raw/7bce99db718746075c4f6bd412f420d3d329ac37/output/solarpunk_intelligence_hub/backplane_blockout_mockup_rev_0004.stl
[manifest]: https://github.com/cjtrowbridge/vibe-modeling/blob/7bce99db718746075c4f6bd412f420d3d329ac37/output/solarpunk_intelligence_hub/build_manifest.json
[layout]: https://github.com/cjtrowbridge/vibe-modeling/blob/7bce99db718746075c4f6bd412f420d3d329ac37/output/solarpunk_intelligence_hub/product_assembly_front.png
[rear]: https://github.com/cjtrowbridge/vibe-modeling/blob/7bce99db718746075c4f6bd412f420d3d329ac37/output/solarpunk_intelligence_hub/product_assembly_rear.png
[cad]: https://github.com/cjtrowbridge/vibe-modeling/tree/7bce99db718746075c4f6bd412f420d3d329ac37/designs/solarpunk_intelligence_hub
[front]: https://github.com/cjtrowbridge/vibe-modeling/blob/main/designs/solarpunk_intelligence_hub/front.jpg
[side]: https://github.com/cjtrowbridge/vibe-modeling/blob/main/designs/solarpunk_intelligence_hub/side.jpg
[screen]: https://github.com/cjtrowbridge/vibe-modeling/blob/main/designs/solarpunk_intelligence_hub/screen.jpg
[pins]: https://github.com/cjtrowbridge/vibe-modeling/blob/main/docs/pi-pinout.png
[pms]: https://www.aqmd.gov/docs/default-source/aq-spec/resources-page/plantower-pms5003-manual_v2-3.pdf#page=4
[buffer]: https://www.ti.com/product/SN74LVC1G17
[imager]: https://www.raspberrypi.com/software/
[config]: https://www.raspberrypi.com/documentation/computers/configuration.html
[overlays]: https://github.com/raspberrypi/firmware/blob/master/boot/overlays/README
[camera]: https://www.raspberrypi.com/documentation/computers/camera_software.html
[bmp]: https://www.bosch-sensortec.com/media/boschsensortec/downloads/datasheets/bst-bmp280-ds001.pdf
[bme]: https://www.bosch-sensortec.com/media/boschsensortec/downloads/datasheets/bst-bme280-ds002.pdf
