# Modbus RTU Installation

One of the two ways to connect a Huawei SUN2000 to a Victron GX device (the other is
Modbus TCP via the SDongle, see the [README](../README.md)): an
RS485-USB adapter at the inverter's COM port, read by Victron's own `dbus-modbus-client`
with the `huawei.py` plugin from this repo.

## Why RTU was "unreliable" before

v2.0.0 moved this project to Modbus TCP after RS485 looked unreliable — intermittent
"no response" errors, hangs, and disturbances that also affected an ABB Terra AC wallbox
on the same cable. The cause was the documented wiring: Pin 7/9 instead of Pin 1/3.
Pin 7/9 most likely belong to RS485_2 (Huawei power meter port), where the inverter is
the bus **master** and transmits on its own. With RS485_1 (Pin 1/3) the inverter is a
plain slave and answers reliably.

## Hardware Connection

### Wiring
```
Huawei SUN2000 (COM Port)          RS485-USB Adapter
┌─────────────────────┐           ┌──────────────┐
│ Pin 1: 485A1 (A, +) ───────────→│ A / DATA+    │
│ Pin 3: 485B1 (B, -) ───────────→│ B / DATA-    │
│ Pin 13: GND ───────────────────→│ GND          │
└─────────────────────┘           └──────────────┘
                                         │ USB
                                  Cerbo GX USB Port
```

Confirmed working on a SUN2000-8KTL-M1 with Cerbo GX (Venus OS v3.85).

⚠️ **Pin 1 and Pin 2 are both A** (485A1-1 / 485A1-2), and Pin 3 and Pin 4 are both B
(485B1-1 / 485B1-2) — the second terminal of each pair is only for daisy-chaining.
Wiring to Pin 1 + Pin 2 connects A twice and B not at all: the bus stays completely
silent. Earlier versions of this document listed Pin 7/9, which is wrong for RS485_1.
Always cross-check against the COM port table in your inverter's manual.

⚠️ If you still get no response at all, try swapping A and B — some installations have
these reversed relative to what the inverter label suggests.

### Inverter Configuration (SUN2000 App)
Connect to the inverter's own WLAN hotspot (active ~3 min after power-on).
Login as **Installer** (default password: `00000a`).

Navigate to: `Settings → Communication → RS485_1`

| Parameter | Value |
|-----------|-------|
| Mode | Slave |
| Baud Rate | 9600 |
| Data Bits | 8 |
| Parity | None |
| Stop Bits | 1 |
| Address | 1 |

## ⚠️ SDongle and RS485 are mutually exclusive

The Huawei SDongle (WLAN) and RS485 **cannot be used simultaneously**. When the
SDongle is plugged in, it interferes with external RS485 communication even if
it isn't actively being polled over TCP. **Unplug the SDongle before using RTU.**

After unplugging, power-cycle the inverter (AC breaker off, wait 2 minutes, back
on) to reinitialize the RS485 stack.

## Installation

```bash
wget -O /tmp/install-rtu.sh https://raw.githubusercontent.com/FoxTech-e-U/helios-victron/master/install-rtu.sh
bash /tmp/install-rtu.sh ttyUSB0
```

### What the installer does
1. Downloads `huawei.py` from GitHub (or uses local copy if present)
2. Installs to `/data/helios-victron/` (survives firmware updates)
3. Creates a symlink in `/opt/victronenergy/dbus-modbus-client/`
4. Patches `import huawei` into `dbus-modbus-client.py` (required since
   `dbus-modbus-client` v1.80 no longer auto-discovers plugins)
5. Adds `rc.local` entries to restore the symlink and import after firmware updates
6. Removes the Modbus TCP daemon (`helios-huawei-tcp`) if installed — both register
   the same D-Bus service
7. Configures auto-scan on the specified USB device

### Position (AC input vs. AC output)
The RTU plugin registers with Position **0 = AC input** by default. If the inverter is
connected to the AC output of the Multiplus (no external grid meter), switch it to
**1 = AC output** — either in the GX UI (Settings → Devices → Huawei SUN2000 → Position)
or via D-Bus:
```bash
dbus -y com.victronenergy.settings /Settings/Devices/huawei_sun2000/Position SetValue 1
```

### Feed-in limiting (ESS / DESS)
The plugin offers the inverter to Victron ESS as a limitable PV inverter (register `40125`,
experimental). Set the limit under ESS → *Grid feed-in* → *Limit system feed-in*. The log
shows `Feed-in limiting available (Pmax … W)` when the probe write succeeded. Details in the
[README](../README.md#️-feed-in-limiting-ess--dess--experimental).

## Register Mapping

Based on **SUN2000MA Modbus Interface Definitions, Issue 09 (2025-12-19)**.
See [REGISTERS.md](REGISTERS.md) for the complete reference — it applies
identically to both RTU and TCP, only the transport differs.

## Troubleshooting

### No response / intermittent failures
1. Confirm the SDongle is unplugged
2. Power-cycle the inverter (AC breaker off, 2 min, back on)
3. Try swapping A/B
4. Check the connection at the inverter's COM terminal is firmly seated
5. Verify you're on RS485_1 (Pin 1/3), not RS485_2 (Pin 7/9) — RS485_2 is a master
   port and produces exactly these intermittent, pattern-less failures

### After any Huawei firmware update
The RS485 stack can hang after a firmware update even with correct settings.
Power-cycle the inverter to restore communication.

### Device not found on shared RS485 bus
If another device (e.g. ABB Terra AC) also shares the bus, ensure both are listed
in the Modbus device config:
```bash
dbus -y com.victronenergy.settings /Settings/ModbusClient/ttyUSB1/Devices \
    SetValue "rtu:ttyUSB1:9600:1,rtu:ttyUSB1:9600:2"
svc -t /service/dbus-modbus-client.serial.ttyUSB1
```

## Migrating from TCP to RTU

Just run `install-rtu.sh` — it stops and removes the `helios-huawei-tcp` service and its
`rc.local` entry. You can unplug the SDongle afterwards (see above).

## Migrating to TCP

See the main [README](../README.md) for the TCP installation. Both methods register the same D-Bus service name
(`com.victronenergy.pvinverter.huawei_sun2000`) — running both at once creates a
conflict. The TCP installer detects and automatically removes the RTU plugin;
if migrating manually, remove the RTU plugin first:

```bash
mount -o remount,rw /
sed -i '/^import huawei$/d' /opt/victronenergy/dbus-modbus-client/dbus-modbus-client.py
rm -f /opt/victronenergy/dbus-modbus-client/huawei.py
mount -o remount,ro /
dbus -y com.victronenergy.settings /Settings/ModbusClient/ttyUSB1/Devices \
    SetValue ""   # or leave only other devices, e.g. "rtu:ttyUSB1:9600:2" for an ABB Terra
svc -t /service/dbus-modbus-client.serial.ttyUSB1
```
