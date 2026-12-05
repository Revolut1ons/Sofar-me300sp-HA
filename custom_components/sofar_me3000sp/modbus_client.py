"""Pure asyncio Modbus RTU-over-TCP client for Sofar ME3000SP / ZCS Azzurro 3000SP.

Uses standard Modbus Function 0x03/0x04 for telemetry and Function 0x10
(Write Multiple Registers) on 0x1200..0x120F for full mode/power/schedule control
over the Wi-Fi logger stick (port 8899), where proprietary 0x42 is filtered.
"""

from __future__ import annotations

import asyncio
import logging
import struct
from datetime import datetime, time
from typing import Any

from .const import (
    BATTERY_TYPES,
    RUN_MODES,
    WORK_MODES,
)

_LOGGER = logging.getLogger(__name__)


def crc16_modbus(data: bytes) -> bytes:
    """Compute Modbus RTU CRC-16 (little-endian)."""
    crc = 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            if crc & 1:
                crc = (crc >> 1) ^ 0xA001
            else:
                crc >>= 1
    return struct.pack("<H", crc)


def to_int16(val: int) -> int:
    """Convert unsigned 16-bit integer to signed 16-bit integer."""
    return val - 65536 if val >= 32768 else val


def encode_hhmm(t: time) -> int:
    """Encode time(H, M) into Sofar 16-bit HHMM register (high byte=H, low byte=M)."""
    return ((t.hour & 0xFF) << 8) | (t.minute & 0xFF)


def decode_hhmm(val: int) -> str:
    """Decode Sofar 16-bit HHMM register to 'HH:MM'."""
    h = (val >> 8) & 0xFF
    m = val & 0xFF
    return f"{h:02d}:{m:02d}"


class SofarModbusError(Exception):
    """Error communicating with Sofar ME3000SP inverter."""


class SofarModbusClient:
    """Async Modbus RTU-over-TCP client for Sofar ME3000SP / ZCS 3000SP."""

    def __init__(
        self,
        host: str,
        port: int = 8899,
        slave_id: int = 1,
        timeout: float = 4.0,
        spacing_ms: int = 150,
    ) -> None:
        self.host = host
        self.port = port
        self.slave_id = slave_id
        self.timeout = timeout
        self.spacing = max(0.05, spacing_ms / 1000.0)
        self._lock = asyncio.Lock()

    async def _drain_stale(self, reader: asyncio.StreamReader) -> None:
        """Discard any stale/interleaved bytes already waiting in the socket buffer."""
        while True:
            try:
                stale = await asyncio.wait_for(reader.read(512), timeout=0.05)
                if not stale:
                    break
            except asyncio.TimeoutError:
                break

    async def _transact_match(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        pdu: bytes,
        matcher,
    ) -> bytes | None:
        """Send one Modbus RTU frame and wait until matcher(buf) extracts a valid frame."""
        await self._drain_stale(reader)
        frame = pdu + crc16_modbus(pdu)
        writer.write(frame)
        await writer.drain()

        buf = bytearray()
        deadline = asyncio.get_running_loop().time() + self.timeout
        while True:
            remaining = deadline - asyncio.get_running_loop().time()
            if remaining <= 0:
                return None
            try:
                chunk = await asyncio.wait_for(reader.read(256), timeout=remaining)
            except asyncio.TimeoutError:
                return None
            if not chunk:
                return None
            buf.extend(chunk)
            matched = matcher(bytes(buf))
            if matched is not None:
                return matched

    async def _read_registers(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        func: int,
        start: int,
        count: int,
        retries: int = 3,
    ) -> tuple[int, ...] | None:
        """Read Holding (0x03) or Input (0x04) registers with collision retries."""
        pdu = struct.pack(">BBHH", self.slave_id, func, start, count)
        expected_bytes = count * 2
        expected_len = 3 + expected_bytes + 2
        hdr = bytes([self.slave_id, func, expected_bytes])
        exc_hdr = bytes([self.slave_id, func | 0x80])

        def matcher(data: bytes) -> bytes | None:
            # Check valid data frame
            pos = 0
            while True:
                idx = data.find(hdr, pos)
                if idx == -1 or len(data) < idx + expected_len:
                    break
                cand = data[idx : idx + expected_len]
                if crc16_modbus(cand[:-2]) == cand[-2:]:
                    return cand
                pos = idx + 1
            # Check valid Modbus exception frame
            pos = 0
            while True:
                idx = data.find(exc_hdr, pos)
                if idx == -1 or len(data) < idx + 5:
                    break
                cand = data[idx : idx + 5]
                if crc16_modbus(cand[:3]) == cand[3:5]:
                    return cand
                pos = idx + 1
            return None

        for attempt in range(retries):
            if attempt > 0:
                await asyncio.sleep(0.35)
            frame = await self._transact_match(reader, writer, pdu, matcher)
            if frame is None:
                _LOGGER.debug(
                    "Attempt %d: timeout/no match reading 0x%04X (func 0x%02X)",
                    attempt + 1,
                    start,
                    func,
                )
                continue
            if frame[1] == (func | 0x80):
                _LOGGER.debug("Modbus exception reading 0x%04X: code 0x%02X", start, frame[2])
                return None
            return struct.unpack(f">{count}H", frame[3 : 3 + expected_bytes])
        return None

    async def _write_multiple_registers(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        start: int,
        values: list[int],
        retries: int = 3,
    ) -> tuple[bool, str]:
        """Write one or more Holding Registers using Modbus Function 0x10."""
        count = len(values)
        byte_count = count * 2
        pdu = struct.pack(f">BBHHB{count}H", self.slave_id, 0x10, start, count, byte_count, *values)
        ok_hdr = struct.pack(">BBHH", self.slave_id, 0x10, start, count)
        exc_hdr = bytes([self.slave_id, 0x90])

        def matcher(data: bytes) -> bytes | None:
            pos = 0
            while True:
                idx = data.find(ok_hdr, pos)
                if idx == -1 or len(data) < idx + 8:
                    break
                cand = data[idx : idx + 8]
                if crc16_modbus(cand[:6]) == cand[6:8]:
                    return cand
                pos = idx + 1
            pos = 0
            while True:
                idx = data.find(exc_hdr, pos)
                if idx == -1 or len(data) < idx + 5:
                    break
                cand = data[idx : idx + 5]
                if crc16_modbus(cand[:3]) == cand[3:5]:
                    return cand
                pos = idx + 1
            return None

        for attempt in range(retries):
            if attempt > 0:
                await asyncio.sleep(0.35)
            frame = await self._transact_match(reader, writer, pdu, matcher)
            if frame is None:
                continue
            if frame[1] == 0x90:
                return False, f"Eccezione Modbus 0x{frame[2]:02X} su 0x{start:04X}"
            return True, "OK"

        return False, f"Timeout scrittura 0x{start:04X}"

    async def read_device_info(self) -> dict[str, Any]:
        """Read static inverter info (0x2000) and battery configuration (0x10B0)."""
        async with self._lock:
            try:
                reader, writer = await asyncio.wait_for(
                    asyncio.open_connection(self.host, self.port),
                    timeout=self.timeout,
                )
            except Exception as err:
                raise SofarModbusError(f"Connessione fallita a {self.host}:{self.port}: {err}") from err

            info: dict[str, Any] = {}
            try:
                regs = await self._read_registers(reader, writer, 0x04, 0x2000, 16)
                if regs and len(regs) == 16:
                    raw = b"".join(struct.pack(">H", v) for v in regs)
                    info["product_code"] = regs[0]
                    info["serial_number"] = raw[2:16].decode("ascii", errors="ignore").strip("\x00 ")
                    info["fw_master"] = raw[16:20].decode("ascii", errors="ignore").strip("\x00 ")
                    info["hw_version"] = raw[20:24].decode("ascii", errors="ignore").strip("\x00 ")
                    info["fw_slave"] = raw[24:28].decode("ascii", errors="ignore").strip("\x00 ")
                    info["fw_arm"] = raw[28:32].decode("ascii", errors="ignore").strip("\x00 ")

                await asyncio.sleep(self.spacing)

                bregs = await self._read_registers(reader, writer, 0x04, 0x10B0, 14)
                if bregs and len(bregs) >= 13:
                    info.update(self._parse_battery_params(bregs))
            finally:
                writer.close()
                try:
                    await writer.wait_closed()
                except Exception:
                    pass

            if not info.get("serial_number"):
                raise SofarModbusError("Nessuna risposta valida dai registri 0x2000")
            return info

    @staticmethod
    def _parse_battery_params(bregs: tuple[int, ...]) -> dict[str, Any]:
        """Parse 0x10B0..0x10BC battery configuration input registers."""
        return {
            "battery_type_code": bregs[0],
            "battery_type": BATTERY_TYPES.get(bregs[0], f"0x{bregs[0]:04X}"),
            "battery_capacity_ah": bregs[1],
            "battery_max_charge_v": round(bregs[3] * 0.1, 1),
            "battery_max_charge_a": round(bregs[4] * 0.01, 2),
            "battery_overvoltage_v": round(bregs[5] * 0.1, 1),
            "battery_min_discharge_v": round(bregs[6] * 0.1, 1),
            "battery_max_discharge_a": round(bregs[7] * 0.01, 2),
            "battery_undervoltage_v": round(bregs[8] * 0.1, 1),
            "battery_dod_pct": bregs[9],
            "battery_eps_dod_pct": bregs[10],
            "battery_empty_v": round(bregs[11] * 0.01, 2),
            "battery_full_v": round(bregs[12] * 0.01, 2),
        }

    async def read_battery_params(self) -> dict[str, Any]:
        """Read all 12 hardware battery parameters from 0x10B0..0x10BD (Func 0x04)."""
        async with self._lock:
            try:
                reader, writer = await asyncio.wait_for(
                    asyncio.open_connection(self.host, self.port),
                    timeout=self.timeout,
                )
            except Exception as err:
                raise SofarModbusError(f"Connessione fallita a {self.host}:{self.port}: {err}") from err

            try:
                bregs = await self._read_registers(reader, writer, 0x04, 0x10B0, 14)
                if not bregs or len(bregs) < 13:
                    raise SofarModbusError("Lettura parametri batteria 0x10B0 fallita")
                return self._parse_battery_params(bregs)
            finally:
                writer.close()
                try:
                    await writer.wait_closed()
                except Exception:
                    pass

    async def poll_telemetry(self) -> dict[str, Any]:
        """Read all live telemetry, CT clamps, battery data, and 0x1200..0x120F settings."""
        async with self._lock:
            try:
                reader, writer = await asyncio.wait_for(
                    asyncio.open_connection(self.host, self.port),
                    timeout=self.timeout,
                )
            except Exception as err:
                raise SofarModbusError(f"Connessione fallita a {self.host}:{self.port}: {err}") from err

            data: dict[str, Any] = {}
            try:
                # 1) Block 0x0200..0x022F (48 regs)
                r1 = await self._read_registers(reader, writer, 0x03, 0x0200, 48)
                if not r1 or len(r1) < 45:
                    raise SofarModbusError("Lettura blocco 0x0200 fallita")

                run_mode_code = r1[0]
                faults = [r1[1], r1[2], r1[3], r1[4], r1[5]]
                fault_active = any(f != 0 for f in faults)

                batt_power_w = to_int16(r1[13]) * 10
                grid_power_w = to_int16(r1[18]) * 10
                house_load_w = r1[19] * 10
                inverter_io_w = to_int16(r1[20]) * 10
                pv_power_w = r1[21] * 10

                data.update(
                    {
                        "run_mode_code": run_mode_code,
                        "run_mode": RUN_MODES.get(run_mode_code, f"Sconosciuto ({run_mode_code})"),
                        "fault_status": (
                            f"Allarme ({','.join(hex(f) for f in faults if f)})"
                            if fault_active
                            else "Nessun guasto"
                        ),
                        "grid_voltage_v": round(r1[6] * 0.1, 1),
                        "grid_current_a": round(r1[7] * 0.01, 2),
                        "grid_frequency_hz": round(r1[12] * 0.01, 2),
                        # Battery telemetry
                        "battery_power_w": batt_power_w,
                        "battery_charge_power_w": batt_power_w if batt_power_w > 0 else 0,
                        "battery_discharge_power_w": abs(batt_power_w) if batt_power_w < 0 else 0,
                        "battery_voltage_v": round(r1[14] * 0.01, 2),
                        "battery_current_a": round(to_int16(r1[15]) * 0.01, 2),
                        "battery_soc_pct": r1[16],
                        "battery_temp_c": to_int16(r1[17]),
                        "battery_cycles": r1[44],
                        # CT clamps & grid/house power
                        "ct1_grid_power_w": grid_power_w,
                        "grid_export_w": grid_power_w if grid_power_w > 0 else 0,
                        "grid_import_w": abs(grid_power_w) if grid_power_w < 0 else 0,
                        "house_load_w": house_load_w,
                        "inverter_io_w": inverter_io_w,
                        "ct2_pv_power_w": pv_power_w,
                        # Daily energy counters (kWh)
                        "pv_energy_today_kwh": round(r1[24] * 0.01, 2),
                        "export_energy_today_kwh": round(r1[25] * 0.01, 2),
                        "import_energy_today_kwh": round(r1[26] * 0.01, 2),
                        "load_energy_today_kwh": round(r1[27] * 0.01, 2),
                        "battery_charge_today_kwh": round(r1[40] * 0.01, 2),
                        "battery_discharge_today_kwh": round(r1[41] * 0.01, 2),
                    }
                )

                if batt_power_w > 20:
                    data["live_activity"] = f"In Carica ({batt_power_w} W)"
                elif batt_power_w < -20:
                    data["live_activity"] = f"In Scarica ({abs(batt_power_w)} W)"
                elif fault_active or run_mode_code in (6, 7):
                    data["live_activity"] = f"Guasto ({data['run_mode']})"
                else:
                    data["live_activity"] = "In Attesa / Standby"

                await asyncio.sleep(self.spacing)

                # 2) Block 0x0230..0x023B (12 regs): Grid R & Inverter temperatures
                r2 = await self._read_registers(reader, writer, 0x03, 0x0230, 12)
                if r2 and len(r2) >= 10:
                    data["grid_voltage_r_v"] = round(r2[0] * 0.1, 1)
                    data["grid_current_r_a"] = round(r2[1] * 0.01, 2)
                    data["inverter_inner_temp_c"] = to_int16(r2[8])
                    data["inverter_heatsink_temp_c"] = to_int16(r2[9])

                await asyncio.sleep(self.spacing)

                # 3) Control & Schedule Block 0x1200..0x120F (16 regs)
                r3 = await self._read_registers(reader, writer, 0x03, 0x1200, 16)
                if r3 and len(r3) >= 16:
                    data["hw_work_mode_code"] = r3[0]
                    data["hw_work_mode"] = WORK_MODES.get(r3[0], f"Codice {r3[0]}")
                    data["hw_timing_charge_window"] = f"{decode_hhmm(r3[1])}-{decode_hhmm(r3[2])} ({r3[5]}W)"
                    data["hw_timing_discharge_window"] = f"{decode_hhmm(r3[3])}-{decode_hhmm(r3[4])} ({r3[6]}W)"
                    data["hw_tou_charge_window"] = f"{decode_hhmm(r3[8])}-{decode_hhmm(r3[9])} ({r3[11]}W, {r3[10]}%)"
                    data["hw_tou_start_raw"] = r3[8]
                    data["hw_tou_end_raw"] = r3[9]
                    data["hw_tou_soc_pct"] = r3[10]
                    data["hw_tou_power_w"] = r3[11]
            finally:
                writer.close()
                try:
                    await writer.wait_closed()
                except Exception:
                    pass

            return data

    async def write_work_mode(self, mode_code: int, label: str) -> tuple[bool, str]:
        """Write inverter work mode to 0x1200 (0=Auto, 1=TOU, 2=Timing, 3=Passive/Standby)."""
        now = datetime.now().strftime("%H:%M:%S")
        async with self._lock:
            try:
                reader, writer = await asyncio.wait_for(
                    asyncio.open_connection(self.host, self.port),
                    timeout=self.timeout,
                )
            except Exception as err:
                return False, f"ERR connessione: {err} ({now})"
            try:
                ok, msg = await self._write_multiple_registers(reader, writer, 0x1200, [mode_code])
                return ok, f"{msg} -> {label} ({now})"
            finally:
                writer.close()
                try:
                    await writer.wait_closed()
                except Exception:
                    pass

    async def write_timing_and_activate(
        self,
        charge_start: time,
        charge_end: time,
        discharge_start: time,
        discharge_end: time,
        charge_w: int,
        discharge_w: int,
        label: str,
    ) -> tuple[bool, str]:
        """Write Timing registers 0x1201..0x1206 and activate Timing Mode (0x1200 = 2)."""
        now = datetime.now().strftime("%H:%M:%S")
        charge_w = max(0, min(3000, int(charge_w)))
        discharge_w = max(0, min(3000, int(discharge_w)))
        vals = [
            encode_hhmm(charge_start),
            encode_hhmm(charge_end),
            encode_hhmm(discharge_start),
            encode_hhmm(discharge_end),
            charge_w,
            discharge_w,
        ]
        async with self._lock:
            try:
                reader, writer = await asyncio.wait_for(
                    asyncio.open_connection(self.host, self.port),
                    timeout=self.timeout,
                )
            except Exception as err:
                return False, f"ERR connessione: {err} ({now})"
            try:
                ok1, msg1 = await self._write_multiple_registers(reader, writer, 0x1201, vals)
                if not ok1:
                    return False, f"{msg1} ({now})"
                await asyncio.sleep(self.spacing)
                ok2, msg2 = await self._write_multiple_registers(reader, writer, 0x1200, [2])
                return ok2, f"{msg2} -> {label} ({now})"
            finally:
                writer.close()
                try:
                    await writer.wait_closed()
                except Exception:
                    pass

    async def write_tou_and_activate(
        self,
        tou_start: time,
        tou_end: time,
        target_soc: int,
        charge_w: int,
        label: str,
    ) -> tuple[bool, str]:
        """Write TOU rule 0 at 0x1207..0x120F and activate Time-of-Use Mode (0x1200 = 1)."""
        now = datetime.now().strftime("%H:%M:%S")
        target_soc = max(10, min(100, int(target_soc)))
        charge_w = max(0, min(3000, int(charge_w)))
        vals = [
            0,                       # 0x1207: Rule 0
            encode_hhmm(tou_start),  # 0x1208: Charge start
            encode_hhmm(tou_end),    # 0x1209: Charge end
            target_soc,              # 0x120A: Target SOC %
            charge_w,                # 0x120B: Charge power W
            0x0101,                  # 0x120C: Start date 01/01
            0x0C1F,                  # 0x120D: End date 12/31
            0x007F,                  # 0x120E: Mon-Sun
            1,                       # 0x120F: Enabled
        ]
        async with self._lock:
            try:
                reader, writer = await asyncio.wait_for(
                    asyncio.open_connection(self.host, self.port),
                    timeout=self.timeout,
                )
            except Exception as err:
                return False, f"ERR connessione: {err} ({now})"
            try:
                ok1, msg1 = await self._write_multiple_registers(reader, writer, 0x1207, vals)
                if not ok1:
                    return False, f"{msg1} ({now})"
                await asyncio.sleep(self.spacing)
                ok2, msg2 = await self._write_multiple_registers(reader, writer, 0x1200, [1])
                return ok2, f"{msg2} -> {label} ({now})"
            finally:
                writer.close()
                try:
                    await writer.wait_closed()
                except Exception:
                    pass
