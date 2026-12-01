# ☀️ Helios-Victron

**Huawei SUN2000 Modbus RTU / TCP Integration for Victron Energy GX Devices**

[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](https://www.gnu.org/licenses/gpl-3.0)
[![Victron Venus OS](https://img.shields.io/badge/Victron-Venus%20OS%203.70+-blue)](https://www.victronenergy.com/)
[![Huawei SUN2000](https://img.shields.io/badge/Huawei-SUN2000-red)](https://solar.huawei.com/)
[!["Buy Me A Coffee"](https://www.buymeacoffee.com/assets/img/custom_images/orange_img.png)](https://buymeacoffee.com/olli_foxtech)

Integration for connecting Huawei SUN2000 series inverters to Victron Energy GX devices
(Cerbo GX, Venus GX, etc.) — via **Modbus RTU (RS485)** directly at the inverter's COM port,
or via **Modbus TCP** through the Huawei SDongle. Both work reliably — pick whichever fits
your installation.

## 🔀 RTU or TCP — both work

In v2.0.0 this project switched to Modbus TCP because RS485 communication with the Huawei
looked unreliable: inconsistent responses, hangs, and errors on the shared bus that also
affected an ABB Terra AC wallbox on the same cable.

**The root cause was the wiring, not the Huawei COM port.** Earlier versions of this
documentation listed Pin 7/9 for A/B. Those pins most likely belong to the inverter's
second RS485 port (RS485_2, used for the Huawei power meter), where the inverter acts as
**master** and keeps transmitting on its own — which explains both the unreliable
responses and the disturbances on a shared bus. The correct port for an external
Modbus master like the Cerbo GX is **RS485_1: Pin 1 = A, Pin 3 = B, Pin 13 = GND**.

With the corrected wiring RTU is confirmed working (SUN2000-8KTL-M1, Cerbo GX,
Venus OS v3.85, 9600 8N1, address 1). TCP had its own problem — too short a wait after
connecting to the SDongle made it slow (fixed in v2.2.0, see below). Both are now
equally good options:

| | **RTU (RS485)** | **TCP (SDongle)** |
|---|---|---|
| Connection | RS485-USB adapter at the COM port | SDongle (WLAN/LAN) |
| Software | `huawei.py` plugin for Victron's `dbus-modbus-client` | standalone daemon `helios-huawei-tcp.py` |
| Depends on | RS485 cable to the inverter | dongle IP, WLAN/LAN, Modbus TCP enabled in the dongle |
| Installer | `install-rtu.sh` | `install.sh` |

Both register the same D-Bus service (`com.victronenergy.pvinverter.huawei_sun2000`), so
only one of them may be installed. Each installer removes the other one automatically.

## 🌟 Features

- ✅ Full 3-phase AC data — voltage, current, power per phase
- ✅ DC input monitoring — PV string voltage, current, power
- ✅ Energy monitoring — daily yield and lifetime total
- ✅ Temperature & efficiency
- ✅ Native Victron dashboard and VRM Portal integration
- ✅ Venus OS 3.70+ compatible (read-only filesystem via `/data/` + rc.local)

## 📋 Compatibility

### Tested Hardware
- **Inverter**: Huawei SUN2000-8KTL-M1 (Model ID: 428)
- **GX Device**: Cerbo GX (Venus OS v3.70, v3.85)
- **RTU**: FTDI FT232R RS485-USB adapter, 9600 8N1, address 1
- **TCP**: Huawei SDongle-A (WLAN), fixed IP via DHCP reservation

## 🔌 Option A: Modbus RTU (RS485)

### Wiring (COM port, RS485_1)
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

- ⚠️ **Pin 1 and Pin 2 are both A** (Pin 3 and Pin 4 both B) — the second terminal is only
  for daisy-chaining. Pin 1 + Pin 2 leaves the bus completely silent.
- ⚠️ **Do not use Pin 7/9** (RS485_2) — see above.
- Always cross-check against the COM port table in your inverter's manual.

### Inverter settings (SUN2000 App → Settings → Communication → RS485_1)
Mode **Slave**, **9600** baud, **8N1**, address **1**.

### Install
```bash
wget -O /tmp/install-rtu.sh https://raw.githubusercontent.com/FoxTech-e-U/helios-victron/master/install-rtu.sh
bash /tmp/install-rtu.sh ttyUSB0
```

The installer copies `huawei.py` to `/data/helios-victron/`, links it into
`dbus-modbus-client`, patches the `import huawei` line, persists everything via
`rc.local`, removes a TCP daemon if one is installed, and waits for the inverter to
appear. Details and troubleshooting: [docs/RTU.md](docs/RTU.md).

### Position
The plugin registers with Position **0 = AC input** by default. If the inverter is
connected to the AC output of the Multiplus, switch it to **1 = AC output** (GX UI:
Settings → Devices → Huawei SUN2000 → Position, or):
```bash
dbus -y com.victronenergy.settings /Settings/Devices/huawei_sun2000/Position SetValue 1
```

## 📡 Option B: Modbus TCP (via SDongle)

### Network Setup
1. Give the SDongle a **fixed/reserved IP** on your network (DHCP reservation recommended)
2. Enable Modbus TCP on the inverter (SUN2000 App → Installer login → Communication → Modbus TCP)
   - Default port: **502**
   - Modbus unit/slave ID: **1**
3. Confirm the Cerbo GX and the dongle are on the same network/VLAN

### Verify connectivity
```bash
python3 -c "
from pymodbus.client.sync import ModbusTcpClient
c = ModbusTcpClient('<dongle-ip>', port=502, timeout=5)
print('Connected:', c.connect())
r = c.read_holding_registers(30070, 1, unit=1)
print('Model ID:', r.registers[0] if hasattr(r,'registers') else 'no response')
c.close()"
```

### Install
```bash
wget -O /tmp/install.sh https://raw.githubusercontent.com/FoxTech-e-U/helios-victron/master/install.sh
bash /tmp/install.sh <dongle-ip>
```

### What the installer does
1. Downloads `helios-huawei-tcp.py` from GitHub (or uses local copy if present)
2. Installs to `/data/helios-victron/` (survives firmware updates)
3. Sets the dongle IP in the daemon config
4. Installs and starts a runit service (`/service/helios-huawei-tcp`)
5. Adds `rc.local` entries to restore the service after firmware updates
6. If the RTU `huawei.py` plugin is installed, removes it and its
   `dbus-modbus-client.py` import to avoid a duplicate/conflicting D-Bus service

### How the TCP daemon works
- Runs as an **independent Python daemon** (`helios-huawei-tcp.py`), not a `dbus-modbus-client` plugin
- Registers its own D-Bus service directly using Victron's `VeDbusService`
- Keeps **one persistent TCP connection** and reads three contiguous register blocks per
  cycle (~0.2 s), every 3 s
- The SDongle needs **~1 s after connecting** before it answers — earlier versions (≤ 2.0.1)
  waited only 0.1 s and reconnected for every register, so a cycle took ~30 s with most
  registers failing
- The SDongle accepts **only one Modbus TCP client at a time** — stop the daemon
  (`svc -d /service/helios-huawei-tcp`) before testing the dongle with another tool
- Model and serial number are read from the inverter; position is fixed to AC output (1)

### Connection loss
- Short outages: the last values stay on D-Bus, the daemon reconnects every cycle
- After **15 minutes** without data: live values become invalid (shown as `--`),
  `/Connected` = 0, so it's obvious there is no communication. Energy counters are kept.
  Everything comes back automatically once the dongle answers again.

### Manual installation
```bash
mkdir -p /data/helios-victron
cp helios-huawei-tcp.py /data/helios-victron/
chmod 755 /data/helios-victron/helios-huawei-tcp.py

# Edit DONGLE_IP at the top of the file to match your setup

mkdir -p /service/helios-huawei-tcp/log
cat > /service/helios-huawei-tcp/run << 'RUNEOF'
#!/bin/sh
exec /usr/bin/python3 -u /data/helios-victron/helios-huawei-tcp.py 2>&1
RUNEOF
cat > /service/helios-huawei-tcp/log/run << 'LOGEOF'
#!/bin/sh
exec multilog t s25000 n4 /var/log/helios-huawei-tcp
LOGEOF
chmod 755 /service/helios-huawei-tcp/run
chmod 755 /service/helios-huawei-tcp/log/run
```

### Configuration

Edit the top of `helios-huawei-tcp.py`:

```python
DONGLE_IP        = '172.20.0.186'   # your SDongle's fixed IP
DONGLE_PORT      = 502
MODBUS_UNIT      = 1
POLL_INTERVAL    = 3                 # seconds between poll cycles
STALE_AFTER_S    = 900               # no data -> values invalid, /Connected = 0
POWER_LIMIT_ENABLED = False          # feed-in limiting, set via install.sh --feed-in-limit
CONNECT_TIMEOUT  = 3                 # seconds per request
CONNECT_SETTLE   = 1.0               # SDongle needs ~1s after connect before answering
WARN_AFTER_POLLS = 5                 # failed cycles before a warning is logged
DEVICE_INSTANCE  = 20
```

## 🎚️ Feed-in limiting (ESS / DESS) — optional, off by default

| | Status |
|---|---|
| **RTU** | ✅ works — limit written, read back and reset; tested on a SUN2000-8KTL-M1 |
| **TCP (SDongle-A)** | ❌ not possible — the dongle rejects the write (see below) |

When enabled, the integration offers the inverter to Victron's ESS as a **limitable PV
inverter**: it exposes `/Ac/MaxPower` (Pmax, register `30075`) and a writable
`/Ac/PowerLimit`. Victron's `hub4control` writes the allowed PV power there whenever the
configured feed-in limit would be exceeded, and the integration passes it on to register
**`40125`** (active power percentage derating, 0.1 % of Pmax). The inverter then produces
less — the surplus is **not generated**.

**It is off by default.** Leave it off unless you need a feed-in limit: with it on, a feed-in
limit in ESS or a DESS schedule (e.g. no feed-in at negative prices) throttles the inverter.

**Enable** with the installer option (survives updates as long as you pass it again):
```bash
bash /tmp/install-rtu.sh ttyUSB0 --feed-in-limit       # RTU
bash /tmp/install.sh <dongle-ip> --feed-in-limit       # TCP (currently no effect, see below)
```
**Disable** by re-running the installer without `--feed-in-limit`.

Then set the limit in Victron: Remote Console → Settings → ESS → *Grid feed-in* →
*Limit system feed-in* → *Maximum feed-in* (W). DESS sets it automatically.

**What happens without limiting:** the inverter on the Multiplus AC output always runs at
full power. Whatever the house and the battery don't take flows back through the Multiplus
into the grid — Victron can't throttle it, so a feed-in limit set in ESS cannot be held.
Nothing is "burnt off".

**Register test results** (SUN2000-8KTL-M1, firmware V100R001):

| Register | Meaning | Write via RTU | Write via SDongle-A (Unrestricted) |
|---|---|---|---|
| `40125` | active power derating, 0.1 % | ✅ | ❌ `IllegalFunction` (FC06 and FC16) |
| `40126` | active power derating, W | ❌ `IllegalFunction` | ❌ |
| `47418` | Huawei export limit, % | ✅ | ✅ |

- `47415`–`47418` are Huawei's own export limitation, which regulates against a **Huawei
  power meter** — in a Victron system the grid is measured by Victron, so they're not used.
- **TCP:** the SDongle-A rejects writes to `40125` even with Modbus TCP set to "Enable
  (Unrestricted)"; it doesn't support Huawei's installer login (function code `0x41`) either,
  and unit ID 100 (the dongle itself) has no derating register. Not yet cross-checked on the
  *same* inverter via RTU, so an inverter-side cause can't be fully ruled out. The daemon
  probes on every connect and enables limiting automatically if a write is ever accepted.

**Safety**
- Limiting is only offered after a **probe write** to `40125` succeeds. Otherwise the paths
  stay empty (TCP) or absent (RTU) and the log says `Feed-in limiting unavailable`, so ESS
  never relies on a limit that can't be applied.
- Writes only when the limit changes by ≥ 100 W
- Falls back to 100 % when ESS stops updating the limit for 5 min, on start-up, and (TCP)
  when the daemon stops. RTU: if `dbus-modbus-client` itself stops, the inverter keeps the
  last limit until the plugin starts again.

**Not yet verified:** the actual power reduction with a live ESS limit and real feed-in, how
often `hub4control` refreshes the limit (the 5-min fallback assumes it does so regularly),
and systems with several PV inverters (inverters without a limit keep running at full power).

## 📊 Available D-Bus Data Points

Service: `com.victronenergy.pvinverter.huawei_sun2000`

| Path | Unit | Description |
|------|------|-------------|
| `/Ac/Power` | W | Total AC output power |
| `/Ac/Frequency` | Hz | Grid frequency |
| `/Ac/Energy/Forward` | kWh | Daily energy yield |
| `/Yield/Power` | kWh | Lifetime total energy |
| `/Ac/L1/Voltage`, `L2`, `L3` | V | Phase voltages |
| `/Ac/L1/Current` | A | Phase A current |
| `/Ac/L1/Power`, `L2`, `L3` | W | Per-phase power (Total/3 estimate) |
| `/Dc/0/Voltage` | V | PV string voltage |
| `/Dc/0/Current` | A | PV string current |
| `/Dc/0/Power` | W | PV input power |
| `/StatusCode` | - | Device status (see below) |
| `/ErrorCode` | - | Fault code (0 = no fault) |
| `/Temperature` | °C | Internal temperature |
| `/Efficiency` | % | Inverter efficiency |
| `/Ac/MaxPower` | W | Pmax — only with feed-in limiting enabled and available |
| `/Ac/PowerLimit` | W | Feed-in limit (writable, set by ESS/DESS) |

### StatusCode values
| Value | Hex | Description |
|-------|-----|-------------|
| 512 | 0x0200 | On-grid (running normally) |
| 256 | 0x0100 | Starting |
| 768 | 0x0300 | Fault shutdown |
| 40960 | 0xA000 | Standby: no irradiation (night) |

Note: many registers return no value (`[]` on D-Bus) at night/standby — this is expected,
not an error. The inverter simply doesn't respond to those registers outside normal operation.

## 🔧 Monitoring & Troubleshooting

```bash
# Live data (RTU and TCP)
dbus -y com.victronenergy.pvinverter.huawei_sun2000 / GetValue

# RTU: dbus-modbus-client log (adjust ttyUSB0)
tail -f /var/log/dbus-modbus-client.ttyUSB0/current | tai64nlocal

# TCP: daemon status and log
svstat /service/helios-huawei-tcp
tail -f /var/log/helios-huawei-tcp/current | tai64nlocal
```

### RTU: inverter not detected
1. Check the wiring: **Pin 1 = A, Pin 3 = B, Pin 13 = GND** — not Pin 1+2, not Pin 7/9
2. Try swapping A/B
3. Inverter RS485_1 set to Slave, 9600 8N1, address 1
4. Power-cycle the inverter after changing settings or after a Huawei firmware update
5. Unknown model? The log shows the Model ID read from register 30070 — add it to
   `models` in `huawei.py`

More in [docs/RTU.md](docs/RTU.md).

### TCP: values update slowly (versions ≤ 2.0.1)
Update to v2.2.0 or later — see "How the TCP daemon works" above.

### TCP: no registers responding at all
```bash
# Test the dongle directly (stop the daemon first - one client at a time)
svc -d /service/helios-huawei-tcp
python3 -c "
from pymodbus.client.sync import ModbusTcpClient
c = ModbusTcpClient('<dongle-ip>', port=502, timeout=5)
print('Connected:', c.connect())
c.close()"
svc -u /service/helios-huawei-tcp
```
If this fails: check the dongle's IP hasn't changed, and that Modbus TCP is still enabled
in the SUN2000 App.

### After Venus OS update
`rc.local` restores the plugin (RTU) or service (TCP) automatically on boot. If it doesn't
come back, re-run the installer you used.

## 🤝 Contributing

Contributions welcome, especially:
- Testing with other SUN2000 models
- Testing with other Venus OS versions
- Reports on RTU vs TCP reliability on different hardware
- Confirmed COM port pinouts for other SUN2000 series (M0, M2, MAP0, …)

## 📜 License

GPL-3.0 — see [LICENSE](LICENSE)

## 🙏 Acknowledgments

- Victron Energy for the open GX platform
- Community contributors and testers

## ⚠️ Disclaimer

Provided "as-is" without warranty. Use at your own risk.

## 📧 Support

- **Issues**: [GitHub Issues](https://github.com/FoxTech-e-U/helios-victron/issues)
- **Buy Me a Coffee**: [!["Buy Me A Coffee"](https://www.buymeacoffee.com/assets/img/custom_images/orange_img.png)](https://buymeacoffee.com/olli_foxtech)

---

**Named after Helios** ☀️ — the Greek god of the Sun.
Sister project: [helios-ev](https://github.com/FoxTech-e-U/helios-ev) — ABB Terra AC wallbox integration
