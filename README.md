# Solarpunk greenhouse intelligence

**Runtime and design** · Raspberry Pi greenhouse monitor

Someone walking past the greenhouse should be able to tell at a glance whether the plants need attention. Someone across town should see the same answer and be able to find out why. Another device should be able to read it without scraping a web page.

The hub should keep working without internet access. A grower can start with a single sensor, repair or replace individual parts and add more beds over time. The [existing Python prototype](src/hub.py) explores sensor readings and display output. The behavior below describes the proposed system.

[Assembled hub][front] · [Side view][side] · [LCD wiring][screen] · [Pi pinout][pins] · [Printable plate][plate]

## Build and deploy

Use a Linux workstation with Bash, Git, Python 3.11+, pip 23+, venv and OpenSSH.
Clone your public GitHub fork with `--recurse-submodules`. Copy
[`api.sample.yaml`](api.sample.yaml) to ignored `api.yaml`. Add one entry per Pi.
Use SSH aliases for usernames, ports and keys. Verify each SSH host key first.
The SSH account needs sudo for packages, systemd and Apache. Run in a terminal
for a sudo prompt or provision noninteractive access for unattended builds.

On Raspberry Pi OS, use `sudo raspi-config` to enable I²C for weather or LCD,
disable the serial login shell and enable serial hardware for the PMS5003.
Reboot after interface changes. Verify wiring and set the actual addresses.
Remove absent devices. Select at least one of `--weather` (use bme280 for automatic humidity sensor detection, or quote 0x76 or 0x77 for a fixed address),
`--uart /dev/serial0` and `--geiger`. Optional `--camera latest.jpg` stores a
local image only. For live video, use `--live-camera` instead. Add
`--lcd "0x27"` with your actual LCD address to mirror the physical 20×4 display.
Without hardware the dashboard previews the same four lines.

Live mode runs a separate camera service capturing 960×540 JPEG frames at
six frames per second. It keeps only the latest frame in RAM. Anyone with
LAN access to the dashboard can also view `/camera.jpg`. Enable this only
on a trusted network. The dashboard pauses image requests in background tabs.

Use a dedicated account with a standard /home directory
and hardware access. The installer manages its checkout's ignored hub.env.

Run `python3 scripts/bootstrap.py --check` for a read-only readiness report.
Normal bootstrap initializes the pinned framework, installs test dependencies
in .venv and installs the staged source check. Use `bash scripts/build.sh --test`
for local checks. Review and commit your changes on main before deploying.

**Run `bash scripts/build.sh` or use the VS Code play button to deploy.**
After local checks, this pushes clean main to origin. Each Pi fetches that
exact commit into ~/solarpunk-greenhouse-intelligence and updates by fast-forward.
The installer runs tests, enables Apache and the greenhouse service, and checks
the served dashboard and two advancing snapshots. A failure stops the rollout.
Inspect `journalctl -u "greenhouse@$USER"` on the Pi and retry after repairs.
Local build reports are under ignored .runs/ after the governance gate.

Open `http://pi-example/` (also available at `/dashboard/`) or GET `http://pi-example/telemetry.json`
using your Pi address. The read-only API returns schema version 2, UTC generation
and expiry times, daemon status and sensor groups with values and units.
Weather readings use Fahrenheit (`f`, °F) and millimeters of mercury (`mmhg`, mmHg)
in place of the version 1 fields `c` and `hpa`. Relative humidity remains a percentage.
Apache permits loopback and private networks. Keep the Pi on a trusted LAN
without public port forwarding or a public reverse proxy. The dashboard flags
expired data after 60 seconds. A sensor exception restarts the daemon and leaves
the last sample to expire. The richer alerts, calibration and soil data below
are design goals.


## A face in the greenhouse

A little ASCII garden companion always lives in the **upper-right corner** of the 20×4 LCD. Reserve the last five cells of the first row for its face, including during startup, page changes and faults. The other rows can rotate through measurements. When something needs attention, keep the reason visible.

```text
North bed 2    (o_o)
Soil moisture    24%
Below target     30%
Check drip line
```

In this example the grower set a 30% minimum for that bed. Each bed can have its own target. A dry reading prompts a check of the soil and irrigation before anyone decides to water.

| Face | State | What the grower sees |
|---|---|---|
| `(^_^)` | Content | Current readings are within the grower’s targets. |
| `(o_o)` | Watch | A measurement needs attention, such as a bed starting to dry out. |
| `(>_<)` | Alert | A configured critical limit has been crossed. Show the most urgent issue first. |
| `(?_?)` | Unsure | Starting up, or a needed reading is missing, stale or unreliable. Name the sensor. |

A known alert stays visible even if another sensor goes offline. Otherwise, uncertainty takes precedence over watch and content. Keep all reasons available on the dashboard. A sensor that was never fitted should have no effect on the face.

## What the installer should handle

The grower should be able to run one install script on Raspberry Pi OS. It should identify the Pi, discover connected devices where possible and ask only for details it cannot infer, such as the greenhouse name, bed labels and which probes belong to each bed.

The installer should prepare the software and hardware interfaces, set up permissions, arrange for the daemon and local dashboard to start at boot, and check that the configured devices respond. It should finish by showing the dashboard and JSON addresses, any faults and whether a reboot is needed. Running it again should preserve local settings and calibration.

## What the daemon should do

The daemon owns the readings. It should sample each device at an appropriate interval, timestamp observations, apply calibration and decide which conditions need attention. It should recover from a failed sensor independently so the rest of the greenhouse stays visible.

- Track air temperature, pressure, humidity when available, and PM1, PM2.5 and PM10. Record optional radiation counts over a rolling minute. Keep a timestamp for the latest camera image.
- Support multiple soil moisture probes with stable IDs, bed names, individual dry and wet calibration points, and grower-defined targets. Keep the raw reading available. Show an uncalibrated probe as such instead of inventing a percentage.
- Distinguish a real zero from a missing reading. Retain the last good observation and its time separately when a sensor fails. Avoid flickering between expressions near a threshold.
- Publish one consistent snapshot for the LCD, dashboard and other devices. Keep monitoring through network outages. A browser refresh should never trigger a sensor read.

## Local dashboard

Follow the compact, expandable cards on Steam Machine and the local camera and telemetry views on CJ Chromebase. The proposed home page for this hub is **`http://example-hub.local/`**.

Lead with the greenhouse name, the same face as the LCD, a plain-language reason and the time of the last update. Show a camera view alongside cards for air, particles, individual growing beds and any additional sensors. Let a grower open a card to see recent trends, targets, calibration and sensor health. Make it usable on a phone in the greenhouse and a wall display elsewhere.

Show the age of each reading. If the daemon stops publishing, the page should mark the snapshot stale on its own, even if the last face was happy. Keep camera images separate from telemetry so a device can read the sensors without downloading a photo.

## Telemetry for agents and other devices

**Proposed read-only endpoint** — `GET /telemetry.json` on the same host. Serve a complete snapshot as one JSON object, including all configured devices and readings, even those outside the current LCD page. Replace the snapshot atomically so readers always receive a coherent observation.

Include a schema version, hub identity, generation and expiry times, daemon health, overall state, face and reasons. For each sensor include a stable ID, location, device type, connection health, readings with units and observation times, freshness, relevant targets, calibration status and errors. Include camera availability, capture time and a local image link when enabled. Keep credentials out of the response.

Here is an illustrative snapshot for a hub with one calibrated moisture probe. The actual greenhouse can add sensors and beds under their own IDs.

```json
{
  "schema_version": 2,
  "hub": "example-hub",
  "generated_at": "2026-12-26T14:00:00Z",
  "expires_at": "2026-12-26T14:01:00Z",
  "daemon": {"status": "running", "uptime_s": 3600},
  "state": "watch",
  "face": "(o_o)",
  "reasons": [
    {"sensor": "soil-02", "code": "below_target", "message": "North bed 2 is dry. Check drip line."}
  ],
  "sensors": {
    "soil-02": {
      "location": "North bed 2",
      "type": "soil_moisture",
      "health": "online",
      "observed_at": "2026-12-26T13:59:54Z",
      "fresh": true,
      "readings": {"moisture": {"value": 24, "unit": "%", "target_min": 30}},
      "raw": 2520,
      "calibration": {"status": "calibrated", "dry": 3000, "wet": 1000},
      "error": null
    }
  },
  "camera": {"enabled": false, "captured_at": null, "url": null}
}
```

Consumers should use IDs and state codes for decisions and check expiry before acting. For a failed probe, publish a null current value, an error and the last good reading with its timestamp. The first design is for monitoring. Watering and other controls are separate future decisions.

## Hardware reference

The [photographed build][front] uses a Pi 4. Choose the parts that support the measurements you want.

| Part | What to look for |
|---|---|
| Computer | Raspberry Pi 4 or greater with headers, active cooler, and power supply. |
| Camera | A Pi-compatible camera and matching ribbon cable. I used an Arducam with a wide angle lens. |
| Wiring | A small breadboard (about 100 × 60 mm), jumper wires and a Pi GPIO breakout with ribbon cable. |
| Weather sensor | BMP280 for temperature and pressure, or BME280 if you also want humidity. Choose a 3.3 V I²C board. |
| Display | A 20×4 LCD with a PCF8574 I²C backpack. Choose a complete display that works at 3.3 V. |
| Air quality | A PMS5003 particle sensor with its cable and breakout board. |
| Mounting | The printed plate, two breadboard zip ties, a strap for the particle sensor, hanging straps, screws, nuts and insulating spacers. |

### Plate and mounting

**[Download the printable STL][plate]** · [View in GitHub][model] · [Front][layout] · [Rear][rear] · [Reference mockup STL, do not print][mock] · [Build manifest][manifest]

Print the 169 × 194 × 7 mm plate flat face down with the recessed side up. Check the hole spacing before buying hardware. The portrait Pi uses 48 × 58 mm centers, the camera 21 × 12 mm and the LCD 93 × 54 mm. Use insulating spacers to clear the electronics. Center the camera above the Pi and keep its ribbon clear of the fan.

Mount the breadboard below the screen with two ties through the four 10 mm holes. Seat the straps and screw heads in the rear recesses so they clear the greenhouse wall. Keep the particle sensor vents clear and the weather sensor away from Pi exhaust. Protect electronics from condensation and spray.

### Connections on this build

Use the [Pi pinout][pins] to distinguish physical pins from GPIO numbers. Disconnect power before wiring. Use common ground, keep 3.3 V and 5 V rails separate and never feed 5 V into a Pi signal pin.

| Physical pin | BCM / rail | Connect to |
|---|---|---|
| 1 | 3.3 V | Weather sensor VCC and LCD VCC |
| 4 | 5 V | PMS5003 pin 1 VCC |
| 6, 9, 14, 20 | GND | Both ground rails, LCD, weather sensor, PMS pin 2 and optional pulse ground |
| 3 | GPIO2 SDA1 | Weather SDA/SDI and LCD SDA |
| 5 | GPIO3 SCL1 | Weather SCL/SCK and LCD SCL |
| 8 | GPIO14 TX | Optional to PMS pin 4 RX for commands. Leave disconnected for this monitor. |
| 10 | GPIO15 RX | PMS pin 5 TX, 3.3 V serial |
| 11 | GPIO17 | Optional 3.3 V active-low pulse only |

- **Weather and LCD** share the 3.3 V I²C bus directly. The [LCD photo][screen] shows white GND, purple VCC, blue SDA and green SCL. Check your own labels and verify the display and pull-ups work at 3.3 V. On a six-pin weather board, select I²C with CSB high and use the board’s SDO strap to select the address. [BMP280][bmp] measures temperature and pressure. [BME280][bme] adds humidity.
- **Particles** use the [PMS5003 connector diagram][pms]. Leave SET and RESET open for normal streaming and pins 7–8 unused. The sensor uses 5 V power and 3.3 V serial.
- **Camera** uses the [CSI connector][camera] and a ribbon matching both ends.
- **Optional radiation counter** connects only through a verified 3.3 V active-low output with common ground. Leave unknown or 5 V outputs disconnected. Keep the high-voltage tube circuit enclosed and away from the Pi and moisture. CPM is experimental telemetry.
- **Future soil probes** need a suitable digital interface or an external ADC for analog probes. Probe type, wiring and connectors are open design choices.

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
[camera]: https://www.raspberrypi.com/documentation/computers/camera_software.html
[bmp]: https://www.bosch-sensortec.com/media/boschsensortec/downloads/datasheets/bst-bmp280-ds001.pdf
[bme]: https://www.bosch-sensortec.com/media/boschsensortec/downloads/datasheets/bst-bme280-ds002.pdf
