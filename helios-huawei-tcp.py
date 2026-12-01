#!/usr/bin/env python3
"""
Helios Huawei SUN2000 TCP Daemon
==================================

Publishes Huawei SUN2000 inverter data to Victron D-Bus via Modbus TCP
(through the Huawei SDongle), independent of dbus-modbus-client.

Modbus RTU (huawei.py plugin) is the recommended integration since v2.1.0 -
this daemon is the alternative for installations without an RS485
connection to the inverter.

SDongle behaviour (measured on SDongle-A, SUN2000-8KTL-M1):
  - The dongle needs ~1s after a TCP connect before it answers requests.
    Requests sent earlier time out. (Versions up to 2.0.1 waited only 0.1s
    and opened a new connection per register, which made every poll cycle
    take ~30s with most registers failing.)
  - Once settled, a single connection handles consecutive requests fine,
    so this daemon keeps one persistent connection and reads three
    contiguous register blocks per cycle (~0.2s total).
  - Only one Modbus TCP client at a time is accepted - stop this daemon
    before testing the dongle with another tool.

This daemon registers its own D-Bus service (com.victronenergy.pvinverter.
huawei_sun2000) using Victron's VeDbusService, replacing the RTU-based
huawei.py plugin for dbus-modbus-client entirely - do not run both at once.

Author: FoxTech e.U.
Repository: https://github.com/FoxTech-e-U/helios-victron
License: GPL-3.0
"""

import sys
import time
import logging
import signal
import threading
from pymodbus.client.sync import ModbusTcpClient

sys.path.insert(0, '/opt/victronenergy/dbus-modbus-client')
sys.path.insert(0, '/opt/victronenergy/velib_python')

from vedbus import VeDbusService
import dbus
import dbus.mainloop.glib
from gi.repository import GLib

# =============================================================================
# Configuration
# =============================================================================
DONGLE_IP        = '172.20.0.186'
DONGLE_PORT      = 502
MODBUS_UNIT      = 1

POLL_INTERVAL    = 3         # seconds between poll cycles
CONNECT_TIMEOUT  = 3         # seconds per request
CONNECT_SETTLE   = 1.0       # seconds the SDongle needs after connect before answering
MAX_FAILED_POLLS = 5         # consecutive failed cycles before values are cleared

DEVICE_INSTANCE  = 20

LOG_LEVEL        = logging.INFO

log = logging.getLogger(__name__)

# Contiguous register blocks (SUN2000MA Modbus Interface Definitions, Issue 09)
BLOCK_PV    = (32016, 2)     # PV1 voltage, PV1 current
BLOCK_AC    = (32064, 27)    # input power ... fault code (32064-32090)
BLOCK_YIELD = (32106, 10)    # accumulated yield ... daily yield (32106-32115)

DATA_PATHS = [
    '/StatusCode', '/ErrorCode',
    '/Ac/Power', '/Ac/L1/Power', '/Ac/L2/Power', '/Ac/L3/Power',
    '/Ac/Energy/Forward', '/Yield/Power', '/Ac/Frequency', '/Efficiency', '/Temperature',
    '/Ac/L1/Voltage', '/Ac/L2/Voltage', '/Ac/L3/Voltage',
    '/Ac/L1/Current', '/Ac/L2/Current', '/Ac/L3/Current',
    '/Dc/0/Power', '/Dc/0/Voltage', '/Dc/0/Current',
]


def setup_logging():
    logging.basicConfig(
        level=LOG_LEVEL,
        format='%(asctime)s [%(levelname)s] %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S',
        handlers=[logging.StreamHandler(sys.stdout)]
    )


def u32(regs, idx, signed=False):
    val = (regs[idx] << 16) | regs[idx + 1]
    if signed and val > 0x7FFFFFFF:
        val -= 0x100000000
    return val


def i16(val):
    if val > 0x7FFF:
        val -= 0x10000
    return val


def text(regs):
    raw = b''.join(r.to_bytes(2, 'big') for r in regs)
    return raw.split(b'\x00')[0].decode('ascii', errors='ignore').strip()


class HuaweiTcpDaemon:
    def __init__(self):
        self.running = True
        self.client = None
        self.failed_polls = 0
        signal.signal(signal.SIGTERM, self._shutdown)
        signal.signal(signal.SIGINT, self._shutdown)

        self.service = self._create_service()
        self.mainloop = GLib.MainLoop()

    def _shutdown(self, *_):
        log.info("Shutdown signal received")
        self.running = False
        self.mainloop.quit()

    def _create_service(self):
        svc = VeDbusService('com.victronenergy.pvinverter.huawei_sun2000', register=False)

        svc.add_path('/Mgmt/ProcessName', __file__)
        svc.add_path('/Mgmt/ProcessVersion', '2.2.0-tcp')
        svc.add_path('/Mgmt/Connection', f'Modbus TCP {DONGLE_IP}:{DONGLE_PORT}')
        svc.add_path('/DeviceInstance', DEVICE_INSTANCE)
        svc.add_path('/ProductId', 0xB042)
        svc.add_path('/ProductName', 'Huawei SUN2000')
        svc.add_path('/Model', 'SUN2000')
        svc.add_path('/Connected', 0)
        svc.add_path('/AllowedRoles', ['pvinverter'])
        svc.add_path('/Role', 'pvinverter')
        svc.add_path('/Position', 1)
        svc.add_path('/NrOfPhases', 3)
        svc.add_path('/Serial', None)

        # Data paths
        svc.add_path('/StatusCode', None)
        svc.add_path('/ErrorCode', None)
        svc.add_path('/Ac/Power', None, gettextcallback=lambda p, v: f"{v:.0f} W" if v is not None else None)
        svc.add_path('/Ac/L1/Power', None)
        svc.add_path('/Ac/L2/Power', None)
        svc.add_path('/Ac/L3/Power', None)
        svc.add_path('/Ac/Energy/Forward', None, gettextcallback=lambda p, v: f"{v:.2f} kWh" if v is not None else None)
        svc.add_path('/Yield/Power', None, gettextcallback=lambda p, v: f"{v:.2f} kWh" if v is not None else None)
        svc.add_path('/Ac/Frequency', None, gettextcallback=lambda p, v: f"{v:.2f} Hz" if v is not None else None)
        svc.add_path('/Efficiency', None, gettextcallback=lambda p, v: f"{v:.2f} %" if v is not None else None)
        svc.add_path('/Temperature', None, gettextcallback=lambda p, v: f"{v:.1f} °C" if v is not None else None)
        svc.add_path('/Ac/L1/Voltage', None)
        svc.add_path('/Ac/L2/Voltage', None)
        svc.add_path('/Ac/L3/Voltage', None)
        svc.add_path('/Ac/L1/Current', None)
        svc.add_path('/Ac/L2/Current', None)
        svc.add_path('/Ac/L3/Current', None)
        svc.add_path('/Dc/0/Power', None)
        svc.add_path('/Dc/0/Voltage', None)
        svc.add_path('/Dc/0/Current', None)

        svc.register()
        log.info("D-Bus service registered: com.victronenergy.pvinverter.huawei_sun2000")
        return svc

    # -------------------------------------------------------------------------
    # Modbus
    # -------------------------------------------------------------------------
    def _connect(self):
        client = ModbusTcpClient(DONGLE_IP, port=DONGLE_PORT, timeout=CONNECT_TIMEOUT)
        if not client.connect():
            log.warning(f"Connect to {DONGLE_IP}:{DONGLE_PORT} failed")
            return None
        time.sleep(CONNECT_SETTLE)
        self.client = client
        log.info(f"Connected to {DONGLE_IP}:{DONGLE_PORT}")

        info = {}
        model = self._read(30000, 15)
        if model:
            info['/Model'] = text(model)
        serial = self._read(30015, 10)
        if serial:
            info['/Serial'] = text(serial)
        if info:
            GLib.idle_add(self._apply, info)
        return client

    def _disconnect(self):
        if self.client is not None:
            try:
                self.client.close()
            except Exception:
                pass
        self.client = None

    def _read(self, start, count):
        """Read one block on the persistent connection. Returns registers or None."""
        try:
            r = self.client.read_holding_registers(start, count, unit=MODBUS_UNIT)
        except Exception as e:
            log.debug(f"read {start}/{count}: {e}")
            return None
        if hasattr(r, 'registers'):
            return r.registers
        log.debug(f"read {start}/{count}: {r}")
        return None

    # -------------------------------------------------------------------------
    # Polling
    # -------------------------------------------------------------------------
    def poll_once(self):
        """Read all blocks. Returns a dict of D-Bus updates, or None on failure."""
        pv = self._read(*BLOCK_PV)
        ac = self._read(*BLOCK_AC)
        yld = self._read(*BLOCK_YIELD)
        if ac is None:
            return None

        def r(reg):   # index into the AC block by register address
            return reg - BLOCK_AC[0]

        power_w = u32(ac, r(32080), signed=True)
        values = {
            '/StatusCode':    ac[r(32089)],
            '/ErrorCode':     ac[r(32090)],
            '/Ac/Power':      power_w,
            '/Ac/L1/Power':   round(power_w / 3),
            '/Ac/L2/Power':   round(power_w / 3),
            '/Ac/L3/Power':   round(power_w / 3),
            '/Ac/Frequency':  round(ac[r(32085)] / 100, 2),
            '/Efficiency':    round(ac[r(32086)] / 100, 2),
            '/Temperature':   round(i16(ac[r(32087)]) / 10, 1),
            '/Ac/L1/Voltage': round(ac[r(32069)] / 10, 1),
            '/Ac/L2/Voltage': round(ac[r(32070)] / 10, 1),
            '/Ac/L3/Voltage': round(ac[r(32071)] / 10, 1),
            '/Ac/L1/Current': round(u32(ac, r(32072), signed=True) / 1000, 3),
            '/Ac/L2/Current': round(u32(ac, r(32074), signed=True) / 1000, 3),
            '/Ac/L3/Current': round(u32(ac, r(32076), signed=True) / 1000, 3),
            '/Dc/0/Power':    u32(ac, r(32064), signed=True),
        }
        if pv:
            values['/Dc/0/Voltage'] = round(i16(pv[0]) / 10, 1)
            values['/Dc/0/Current'] = round(i16(pv[1]) / 100, 2)
        if yld:
            values['/Yield/Power'] = round(u32(yld, 0) / 100, 2)
            values['/Ac/Energy/Forward'] = round(u32(yld, 8) / 100, 2)
        return values

    def _apply(self, values):
        """Runs in the GLib main loop - D-Bus objects are only touched from there."""
        for path, value in values.items():
            self.service[path] = value
        return False

    def poll_loop(self):
        """Runs in a background thread. GLib mainloop stays free for D-Bus/signals."""
        log.info("Poll thread started")
        while self.running:
            start = time.time()
            try:
                if self.client is None:
                    self._connect()
                values = self.poll_once() if self.client is not None else None
            except Exception as e:
                log.error(f"Poll cycle error: {e}", exc_info=True)
                values = None

            if values is not None:
                if self.failed_polls:
                    log.info(f"Inverter responding again after {self.failed_polls} failed cycle(s)")
                self.failed_polls = 0
                values['/Connected'] = 1
                GLib.idle_add(self._apply, values)
            else:
                self.failed_polls += 1
                self._disconnect()   # fresh connection (incl. settle time) next cycle
                if self.failed_polls == MAX_FAILED_POLLS:
                    log.warning(f"No data for {MAX_FAILED_POLLS} cycles - marking disconnected")
                    GLib.idle_add(self._apply, dict({p: None for p in DATA_PATHS}, **{'/Connected': 0}))

            remaining = POLL_INTERVAL - (time.time() - start)
            # Sleep in small steps so shutdown is responsive
            while remaining > 0 and self.running:
                step = min(0.5, remaining)
                time.sleep(step)
                remaining -= step

        self._disconnect()

    def run(self):
        log.info("=" * 60)
        log.info("Helios Huawei SUN2000 TCP Daemon starting")
        log.info(f"  Dongle:        {DONGLE_IP}:{DONGLE_PORT}")
        log.info(f"  Poll interval: {POLL_INTERVAL}s")
        log.info("=" * 60)

        poll_thread = threading.Thread(target=self.poll_loop, daemon=True)
        poll_thread.start()

        self.mainloop.run()
        log.info("Daemon stopped")


if __name__ == '__main__':
    dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
    setup_logging()
    daemon = HuaweiTcpDaemon()
    daemon.run()
