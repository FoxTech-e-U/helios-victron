# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [2.3.0] - 2026-12-01

### Added
- **Optional feed-in limiting for Victron ESS/DESS, off by default** — enable with the
  installer option `--feed-in-limit`. Exposes `/Ac/MaxPower` and a writable `/Ac/PowerLimit`
  and writes the limit to register `40125` (0.1 % of Pmax).
  - **RTU: works** (write, read-back, D-Bus path, 100 W deadband and 5-min fallback tested on
    a SUN2000-8KTL-M1)
  - **TCP: not possible with the SDongle-A** — it rejects writes to `40125` with
    `IllegalFunction` even in "Unrestricted" mode and doesn't support Huawei's login (FC 0x41)
  - `40126` (W) is read-only on the SUN2000-8KTL-M1; `47415`–`47418` need a Huawei power meter
  - Only offered after a successful probe write; falls back to 100 % after 5 min without
    updates, on start-up and (TCP) on shutdown
- TCP daemon: after 15 min without data, live values become invalid (`--`) and `/Connected` = 0

### Fixed
- `install-rtu.sh` cleared the Modbus device list and relied on auto-scan alone, which can
  take minutes; it now adds `rtu:<tty>:9600:1` to the list and keeps other devices
- `install-rtu.sh`: status shown as `40960.0` without its description

### Changed
- TCP daemon: "connect failed" is logged once per outage instead of every cycle

## [2.2.0] - 2026-12-01

### Fixed
- **TCP daemon slow / no live values:** the SDongle needs ~1 s after connecting before it
  answers, the daemon waited 0.1 s and opened a new connection for each of 14 registers.
  A poll cycle took ~30 s with most registers failing. Now: one persistent connection,
  1 s settle time, three block reads (~0.2 s), poll interval 3 s.
- TCP daemon: a failed cycle drops the connection and reconnects (incl. settle time) on the
  next cycle; the last values stay on D-Bus meanwhile and a warning is logged after 5 cycles
- TCP daemon: D-Bus values were written from the poll thread; now applied in the GLib main loop
- TCP daemon: model and serial number are read from the inverter instead of hardcoded
- `install.sh`: an update never restarted the running daemon (old code kept running)
- `install.sh`: connectivity test failed on updates because the SDongle accepts only one
  client and the old daemon was still connected; the daemon is paused for the test
- `install.sh`: with `set -e` the connectivity error message was never shown
- `install.sh`: RTU `rc.local` entries were only removed if the plugin was active at install
  time, so they re-installed the RTU plugin after the next firmware update. Also removes the
  legacy "add huawei and abb_terra imports" block and a dangling `import abb_terra`, which
  crashed `dbus-modbus-client`
- `install.sh`: creates `/data/rc.local` with a shebang if missing

### Changed
- README: RTU and TCP are documented as two equal options (v2.1.0 called RTU "recommended")

## [2.1.0] - 2026-12-01

### Changed
- **Modbus RTU is the recommended integration again.** The RS485 instability that led
  to the switch to TCP in v2.0.0 was caused by the documented wiring (Pin 7/9, most
  likely the inverter's RS485_2 master port for the Huawei power meter), not by the
  Huawei COM port. Correct wiring: **RS485_1, Pin 1 = A, Pin 3 = B, Pin 13 = GND**.
  Confirmed on SUN2000-8KTL-M1, Cerbo GX, Venus OS v3.85, 9600 8N1, address 1.
- README restructured: Option A RTU (recommended), Option B TCP (alternative)
- `docs/RTU-LEGACY.md` renamed to `docs/RTU.md`
- Wiring docs corrected everywhere (README, `docs/RTU.md`, `docs/INSTALLATION.md`,
  installer hints); warning that Pin 1+2 / 3+4 are the same signal pair
- Position setting (AC input vs. AC output) documented for the RTU plugin

### Fixed
- `install-rtu.sh` removes the TCP daemon (`helios-huawei-tcp`) and its `rc.local`
  entry — both register the same D-Bus service
- `install-rtu.sh` matched its `rc.local` marker as a substring, so updating could
  partially delete other `# helios-victron…` blocks and break `rc.local`; now matches
  the exact line
- `install-rtu.sh` creates `/data/rc.local` with a `#!/bin/sh` shebang if missing
- `install-rtu.sh` header and update hint pointed to the TCP installer

## [1.1.0] - 2026-01-18

### Added
- **Automated installation script** (`install.sh`) for easy setup
  - Interactive USB device identification
  - Automatic plugin installation and configuration
  - Service restart and verification
  - Colored output and progress indicators
  - Comprehensive error handling

### Fixed
- **Register 32080** (AC Total Power) - Corrected gain calculation
  - Changed from `gain=1000` (incorrect kW) to `gain=1` (correct W)
  - Now displays proper Watt values (e.g., 2500 W instead of 2.5 W)

- **Phase Power calculation** (L1/L2/L3)
  - Implemented automatic division of total power across 3 phases
  - Uses same register (32080) with `gain=3` to calculate per-phase power
  - Each phase now shows: Total Power / 3 (in Watts)

- **Register 32064** (DC Input Power) - Corrected gain calculation
  - Changed from `gain=1000` to `gain=1` for proper Watt display

- **Energy registers** (32114, 32106) - Verified correct kWh conversion
  - Maintained `gain=100` for proper kWh display
  - Daily yield and lifetime total now display correctly

### Changed
- Updated documentation to prioritize automated installation script
- Improved README.md with quick installation section
- Enhanced register documentation with accurate gain calculations

### Technical Details
- Register 32080 (I32, unit=kW in hardware):
  - Hardware stores value with gain=1000 (e.g., 2500 = 2.5 kW)
  - Plugin uses `gain=1` to read as Watt: 2500/1 = 2500 W ✓
  - Phase power uses `gain=3`: 2500/3 = 833 W per phase ✓

## [1.0.0] - 2026-01-18

### Added
- Initial release
- Full support for Huawei SUN2000-8KTL-M1 (Model ID 428)
- Modbus RTU integration via RS485
- 3-phase AC monitoring (voltage, current, power per phase)
- DC input monitoring (voltage, current, power)
- Energy tracking (daily yield and lifetime total)
- Status and error code reporting
- Automatic position detection (AC Output)
- Integration with Victron VRM portal
- Comprehensive documentation

### Tested
- Hardware: SUN2000-8KTL-M1 with Cerbo GX
- Venus OS: v3.x
- Baud rate: 9600
- Device address: 1

## [Unreleased]

---

## Version Format

- **MAJOR**: Breaking changes
- **MINOR**: New features, backwards compatible
- **PATCH**: Bug fixes, backwards compatible

## [2.0.1] - 2026-09-07
### Fixed
- **Position** falsch auf `0` (AC Input) gesetzt, obwohl der Huawei laut
  aktueller Anlagentopologie auf der AC-Output-Seite (im Haus, hinter den
  3x Multiplus) hängt. Führte ohne externen Netzzähler zu einer falschen
  Grid-Berechnung in Venus OS/VRM (PV-Leistung wurde fälschlich der
  Netzseite zugerechnet statt der Hausseite).
