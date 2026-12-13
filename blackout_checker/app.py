import asyncio
import logging
from pathlib import Path
import sqlite3
import time

from bleak import BleakClient
from bleak.exc import BleakError

from .battery import BatteryConnection, BatteryStatus, find_battery
from .config import Config
from .detector import CurrentDetector
from .messages import alert_text, status_text
from .storage import load_confirmed_status, mark_alert_delivered, next_alert, open_state, save_state
from .telegram import TelegramError, get_bot_username, get_updates, register_telegram_commands, send_telegram


LOGGER = logging.getLogger("blackout-checker")


async def poll_telegram(config: Config, detector: CurrentDetector, battery_status: BatteryStatus) -> None:
    offset = 0
    bot_username = None
    ready = False
    chat_id = int(config.telegram_chat_id)
    while True:
        try:
            if bot_username is None:
                username = await asyncio.to_thread(get_bot_username, config)
                bot_username = username.casefold()
                try:
                    await asyncio.to_thread(register_telegram_commands, config)
                except TelegramError as error:
                    LOGGER.warning("%s Could not register the Telegram command menu.", error)
                else:
                    LOGGER.info("Telegram command menu includes /status for the configured chat.")
            updates = await asyncio.to_thread(get_updates, config, offset, 20 if ready else 0)
        except TelegramError as error:
            LOGGER.warning("%s Status command polling will retry in 15 seconds.", error)
            await asyncio.sleep(15)
            continue

        if not ready:
            LOGGER.info("Telegram is listening for /status.")
            ready = True
        if not updates:
            offset = 0
        for update in updates:
            offset = update["update_id"] + 1
            message = update.get("message")
            if message is None or message["chat"]["id"] != chat_id:
                continue
            words = message.get("text", "").split(maxsplit=1)
            if not words or words[0].casefold() not in {"/status", f"/status@{bot_username}"}:
                continue
            reply = status_text(config, detector, battery_status, time.monotonic())
            try:
                await asyncio.to_thread(send_telegram, config, reply, message["message_id"])
            except TelegramError as error:
                LOGGER.warning("%s Could not send /status reply.", error)
            else:
                LOGGER.info("Replied to /status.")


async def deliver_alerts(config: Config, database: sqlite3.Connection) -> None:
    while True:
        pending = next_alert(database)
        if pending is None:
            await asyncio.sleep(2)
            continue

        alert_id, message = pending
        try:
            await asyncio.to_thread(send_telegram, config, message)
        except TelegramError as error:
            LOGGER.warning("%s Alert %d will retry in 30 seconds.", error, alert_id)
            await asyncio.sleep(30)
        else:
            mark_alert_delivered(database, alert_id)
            LOGGER.info("Delivered Telegram alert %d.", alert_id)


async def poll_battery(
    config: Config,
    detector: CurrentDetector,
    database: sqlite3.Connection | None = None,
    once: bool = False,
    battery_status: BatteryStatus | None = None,
) -> None:
    while True:
        try:
            LOGGER.info("Scanning for the Jiabaida battery.")
            device = await find_battery(config.battery_address, config.battery_name)
            async with BleakClient(device, timeout=25) as client:
                battery = BatteryConnection(client)
                await battery.subscribe()
                LOGGER.info("Connected to %s.", device.address)
                while True:
                    sample = await battery.read()
                    now = time.monotonic()
                    if battery_status is not None:
                        battery_status.sample = sample
                        battery_status.sampled_at = now
                        battery_status.reachable = True
                    if database is None:
                        LOGGER.info(
                            "Battery current %+.2f A, voltage %.2f V, charge %d%%.",
                            sample.current, sample.voltage, sample.charge_percent,
                        )
                    if once:
                        return

                    transition = detector.observe(sample.current, now)
                    if transition is not None:
                        previous, status = transition
                        message = alert_text(status, sample, config.alert_timezone) if previous is not None else None
                        if database is not None:
                            save_state(database, status, message)
                        if message is None:
                            LOGGER.info("Initial battery state is %s at %+.2f A.", status, sample.current)
                        else:
                            LOGGER.info("%s at %+.2f A.", message.splitlines()[0], sample.current)

                    await asyncio.sleep(config.poll_seconds)
        except (BleakError, OSError, ValueError) as error:
            if once:
                raise
            if battery_status is not None:
                battery_status.reachable = False
            detector.reset_pending()
            LOGGER.warning("Battery read failed (%s). Reconnecting: %s", type(error).__name__, error)
            await asyncio.sleep(config.poll_seconds)


async def run_monitor(config: Config, state_path: Path, *, once: bool = False, dry_run: bool = False) -> None:
    if once or dry_run:
        await poll_battery(config, CurrentDetector(config), once=once)
        return

    database = open_state(state_path)
    try:
        detector = CurrentDetector(config, confirmed=load_confirmed_status(database))
        battery_status = BatteryStatus()
        async with asyncio.TaskGroup() as tasks:
            tasks.create_task(poll_battery(config, detector, database, battery_status=battery_status))
            tasks.create_task(deliver_alerts(config, database))
            tasks.create_task(poll_telegram(config, detector, battery_status))
    finally:
        database.close()
