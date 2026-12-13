# Blackout checker

Runs near the Jiabaida battery, reads pack current over Bluetooth Low Energy, and sends Telegram alerts for sustained changes. The sample configuration already identifies your battery. Positive current means charging.

The default rules are **−1 A or lower for 20 seconds** for a possible blackout and **+1 A or higher for 20 seconds** for possible restoration. The band between the thresholds cancels an unconfirmed change and preserves the last confirmed state. The first confirmed reading sets a baseline without an alert. A Bluetooth read failure cancels an unconfirmed change and triggers a reconnect. Confirmed changes and unsent messages are saved in SQLite so the monitor can retry after a restart or internet outage. A Telegram timeout after Telegram accepts a message can lead to a duplicate on retry.

**Battery current is an indirect signal.** Solar can keep the battery charging during a blackout, and a full battery may stay idle after power returns. Compare the readings during real outages before relying on the estimates. If the battery reliably drops to zero rather than discharging, try setting `outage_current_amps` to `0`. This can also flag normal idle periods.

## How to run it

Use a nearby Linux host with a BLE adapter, BlueZ 5.55 or newer, and an active `bluetooth` service. The container speaks to the host's BlueZ over its [system D-Bus socket](https://bleak.readthedocs.io/en/latest/backends/linux.html). It does not require a privileged container or exposed ports.

Put your filled-in `config.json` next to `compose.yaml` on the server, then run:

```sh
docker compose build
docker compose run --rm checker --config /config.json --once
docker compose up -d
docker compose logs -f checker
```

The container restarts automatically and stores the database in a named volume. Run only one monitor for the battery. Keep the server and your router on backup power. If internet access drops, alerts are queued locally and sent after connectivity returns.


## Code layout

The entry point is `blackout_checker/__main__.py`. The tasks in `app.py` connect the Bluetooth reader in `battery.py`, the outage rules in `detector.py`, the SQLite queue in `storage.py`, and the Telegram API in `telegram.py`. Message replies and alerts are in `messages.py` and config defaults in `config.py`.
