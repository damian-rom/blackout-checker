import asyncio
from dataclasses import dataclass

from bleak import BleakClient, BleakScanner
from bleak.backends.characteristic import BleakGATTCharacteristic
from bleak.backends.device import BLEDevice
from bleak.exc import BleakError


REPLY_UUID = "0000ff01-0000-1000-8000-00805f9b34fb"
REQUEST_UUID = "0000ff02-0000-1000-8000-00805f9b34fb"
READ_STATUS = bytes.fromhex("DD A5 03 00 FF FD 77")


@dataclass(frozen=True)
class BatteryReading:
    voltage: float
    current: float
    charge_percent: int


@dataclass
class BatteryStatus:
    sample: BatteryReading | None = None
    sampled_at: float = 0.0
    reachable: bool = False


def decode_status(frame: bytes | bytearray) -> BatteryReading:
    if len(frame) < 7 or frame[:2] != b"\xdd\x03" or frame[-1] != 0x77:
        raise ValueError("Invalid JBD status response.")
    checksum = (-sum(frame[2:-3])) & 0xFFFF
    if frame[3] + 7 != len(frame) or checksum != int.from_bytes(frame[-3:-1], "big"):
        raise ValueError("Invalid JBD status length or checksum.")
    if frame[2] != 0:
        raise ValueError(f"JBD status request rejected (0x{frame[2]:02x}).")

    payload = frame[4:-3]
    if len(payload) < 23:
        raise ValueError("Incomplete JBD status payload.")
    temperature_end = 23 + 2 * payload[22]
    if len(payload) < temperature_end:
        raise ValueError("Incomplete JBD temperature data.")

    high_range = bool(payload[20] & 0x80) or payload[temperature_end:temperature_end + 1] == b"\x88"
    return BatteryReading(
        voltage=int.from_bytes(payload[:2], "big") / 100,
        current=int.from_bytes(payload[2:4], "big", signed=True) / (10 if high_range else 100),
        charge_percent=payload[19],
    )


async def find_battery(address: str, name: str) -> BLEDevice:
    devices = await BleakScanner.discover(timeout=25, return_adv=True)
    for device, advertisement in devices.values():
        if name and name in (device.name, advertisement.local_name):
            return device
    for device, _advertisement in devices.values():
        if address and device.address.upper() == address.upper():
            return device
    raise BleakError("Battery not found. Check range and disconnect the phone app.")


class BatteryConnection:
    def __init__(self, client: BleakClient) -> None:
        self.client = client
        self.chunks: asyncio.Queue[bytearray] = asyncio.Queue()

    def receive(self, _characteristic: BleakGATTCharacteristic, data: bytearray) -> None:
        self.chunks.put_nowait(data)

    async def subscribe(self) -> None:
        await asyncio.wait_for(self.client.start_notify(REPLY_UUID, self.receive), timeout=12)

    async def read(self) -> BatteryReading:
        while not self.chunks.empty():
            self.chunks.get_nowait()

        async with asyncio.timeout(12):
            await self.client.write_gatt_char(REQUEST_UUID, READ_STATUS, response=False)
            frame = bytearray()
            while len(frame) < 4 or len(frame) < frame[3] + 7:
                frame.extend(await self.chunks.get())
            return decode_status(frame[:frame[3] + 7])
