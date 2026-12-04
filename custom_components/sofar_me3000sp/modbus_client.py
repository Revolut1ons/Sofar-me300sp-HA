"""Pure asyncio Modbus RTU-over-TCP client for Sofar ME3000SP / ZCS Azzurro 3000SP."""

from __future__ import annotations

import asyncio
import logging
import struct
from datetime import datetime
from typing import Any

from .const import (
    BATTERY_TYPES,
    PASSIVE_ACK_CODES,
    PASSIVE_CMD_AUTO,
    PASSIVE_CMD_CHARGE,
    PASSIVE_CMD_DISCHARGE,
    PASSIVE_CMD_STANDBY,
    PASSIVE_PARAM_AUTO,
    PASSIVE_PARAM_STANDBY,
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


class SofarModbusError(Exception):
    """Error communicating with Sofar ME3000SP inverter."""


class SofarModbusClient:
    """Async Modbus RTU-over-TCP client for Sofar ME3000SP."""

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

    async def _transact(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        pdu: bytes,
        expected_len: int,
    ) -> bytes:
        """Send one Modbus RTU frame and read the matching response."""
        await self._drain_stale(reader)
        frame = pdu + crc16_modbus(pdu)
        writer.write(frame)
        await writer.drain()

        buf = bytearray()
        deadline = asyncio.get_running_loop().time() + self.timeout
        while len(buf) < expected_len:
            remaining = deadline - asyncio.get_running_loop().time()
            if remaining <= 0:
                break
            try:
                chunk = await asyncio.wait_for(reader.read(256), timeout=remaining)
            except asyncio.TimeoutError:
                break
            if not chunk:
                break
            buf.extend(chunk)
            # Only stop early on a real Modbus exception matching our slave & func
            if (
                len(buf) >= 5
                and buf[0] == self.slave_id
                and buf[1] == (pdu[1] | 0x80)
                and crc16_modbus(bytes(buf[:3])) == bytes(buf[3:5])
            ):
                break
        return bytes(buf)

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

        for attempt in range(retries):
            if attempt > 0:
                await asyncio.sleep(0.35)
            resp = await self._transact(reader, writer, pdu, expected_len)
            if len(resp) < 5:
                _LOGGER.debug(
                    "Attempt %d: short response reading 0x%04X (func 0x%02X): %s",
                    attempt + 1,
                    start,
                    func,
                    resp.hex(),
                )
                continue

            # Check genuine Modbus exception
            if (
                resp[0] == self.slave_id
                and resp[1] == (func | 0x80)
                and crc16_modbus(resp[:3]) == resp[3:5]
            ):
                _LOGGER.debug("Modbus exception reading 0x%04X: code 0x%02X", start, resp[2])
                return None

            # Search for a valid matching frame inside resp (handles stray prefix bytes)
            header = bytes([self.slave_id, func, expected_bytes])
            idx = resp.find(header)
            if idx != -1 and len(resp) >= idx + expected_len:
                candidate = resp[idx : idx + expected_len]
                if crc16_modbus(candidate[:-2]) == candidate[-2:]:
                    return struct.unpack(f">{count}H", candidate[3 : 3 + expected_bytes])

            _LOGGER.debug(
                "Attempt %d: frame mismatch/CRC reading 0x%04X: %s",
                attempt + 1,
                start,
                resp.hex(),
            )
        return None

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
                # 0x2000..0x200F (Func 0x04): Serial, FW Master, HW, FW Slave, FW ARM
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

                # 0x10B0..0x10BA (Func 0x04): Battery settings
                bregs = await self._read_registers(reader, writer, 0x04, 0x10B0, 11)
                if bregs and len(bregs) >= 11:
                    info["battery_type"] = BATTERY_TYPES.get(bregs[0], f"0x{bregs[0]:04X}")
                    info["battery_capacity_ah"] = bregs[1]
                    info["battery_max_charge_v"] = round(bregs[3] * 0.1, 1)
                    info["battery_max_charge_a"] = round(bregs[4] * 0.01, 2)
                    info["battery_min_discharge_v"] = round(bregs[6] * 0.1, 1)
                    info["battery_max_discharge_a"] = round(bregs[7] * 0.01, 2)
                    info["battery_dod_pct"] = bregs[9]
                    info["battery_eps_dod_pct"] = bregs[10]
            finally:
                writer.close()
                try:
                    await writer.wait_closed()
                except Exception:
                    pass

            if not info.get("serial_number"):
                raise SofarModbusError("Nessuna risposta valida dai registri 0x2000")
            return info

    async def poll_and_control(
        self,
        passive_action: tuple[str, int] | None = None,
    ) -> dict[str, Any]:
        """Read all live telemetry and optionally send Passive Mode heartbeat + 0x42 command."""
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

                # Derived human-readable live activity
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

                # 3) Work Mode register 0x1200 (1 reg)
                r3 = await self._read_registers(reader, writer, 0x03, 0x1200, 1)
                if r3:
                    data["hw_work_mode_code"] = r3[0]
                    data["hw_work_mode"] = WORK_MODES.get(r3[0], f"Codice {r3[0]}")

                # 4) Optional Passive Mode control (Heartbeat 0x49 + Command 0x42)
                if passive_action is not None:
                    action_type, watts = passive_action
                    ack_text = await self._send_passive_sequence(reader, writer, action_type, watts)
                    data["last_command_ack"] = ack_text
            finally:
                writer.close()
                try:
                    await writer.wait_closed()
                except Exception:
                    pass

            return data

    async def send_passive_command_only(self, action_type: str, watts: int = 0) -> str:
        """Send only Heartbeat 0x49 + Passive Command 0x42 immediately."""
        async with self._lock:
            try:
                reader, writer = await asyncio.wait_for(
                    asyncio.open_connection(self.host, self.port),
                    timeout=self.timeout,
                )
            except Exception as err:
                now = datetime.now().strftime("%H:%M:%S")
                return f"ERR connessione: {err} ({now})"

            try:
                return await self._send_passive_sequence(reader, writer, action_type, watts)
            finally:
                writer.close()
                try:
                    await writer.wait_closed()
                except Exception:
                    pass

    async def _send_passive_sequence(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        action_type: str,
        watts: int,
    ) -> str:
        """Execute Sofar 0x49 heartbeat followed by 0x42 passive command."""
        now = datetime.now().strftime("%H:%M:%S")
        watts = max(0, min(3000, int(watts)))

        cmd_map = {
            "standby": (PASSIVE_CMD_STANDBY, PASSIVE_PARAM_STANDBY, "Standby"),
            "auto": (PASSIVE_CMD_AUTO, PASSIVE_PARAM_AUTO, "Auto"),
            "charge": (PASSIVE_CMD_CHARGE, watts, f"Carica {watts}W"),
            "discharge": (PASSIVE_CMD_DISCHARGE, watts, f"Scarica {watts}W"),
        }
        if action_type not in cmd_map:
            return f"ERR: Azione sconosciuta ({action_type}) ({now})"

        cmd, param, label = cmd_map[action_type]

        await asyncio.sleep(self.spacing)
        # Send Heartbeat (0x49)
        hb_pdu = bytes([self.slave_id, 0x49, 0x22, 0x01, 0x22, 0x02])
        await self._transact(reader, writer, hb_pdu, 8)

        # Send Passive Command (0x42) with up to 2 retries on collision
        cmd_pdu = struct.pack(">BBHH", self.slave_id, 0x42, cmd, param)
        last_resp = b""
        for attempt in range(2):
            await asyncio.sleep(self.spacing if attempt == 0 else 0.35)
            resp = await self._transact(reader, writer, cmd_pdu, 8)
            last_resp = resp
            # Look for valid 0x42 response frame (slave, 0x42, status_hi, status_lo, crc_lo, crc_hi)
            # Some firmware versions return 6 bytes (slave, 0x42, hi, lo, crc_l, crc_h)
            # or 8 bytes (slave, 0x42, cmd_hi, cmd_lo, hi, lo, crc_l, crc_h)
            marker = bytes([self.slave_id, 0x42])
            idx = resp.find(marker)
            if idx != -1:
                sub = resp[idx:]
                if len(sub) >= 6 and crc16_modbus(sub[:4]) == sub[4:6]:
                    code = (sub[2] << 8) | sub[3]
                    status = PASSIVE_ACK_CODES.get(code, f"Codice 0x{code:04X}")
                    return f"{status} -> {label} ({now})"
                if len(sub) >= 8 and crc16_modbus(sub[:6]) == sub[6:8]:
                    code = (sub[4] << 8) | sub[5]
                    status = PASSIVE_ACK_CODES.get(code, f"Codice 0x{code:04X}")
                    return f"{status} -> {label} ({now})"

        if not last_resp:
            return f"Inviato -> {label} (nessun ACK) ({now})"
        return f"Risposta {last_resp.hex()} -> {label} ({now})"
