from datetime import datetime
from zoneinfo import ZoneInfo

from .battery import BatteryReading, BatteryStatus
from .config import Config
from .detector import CurrentDetector, GridStatus


def status_text(config: Config, detector: CurrentDetector, battery_status: BatteryStatus, now: float) -> str:
    statuses: dict[GridStatus | None, str] = {
        None: "No disponible",
        "outage": "Apagón",
        "restored": "Hay luz",
    }
    sample = battery_status.sample
    age = int(now - battery_status.sampled_at)
    live = sample is not None and battery_status.reachable and age <= config.poll_seconds + 12
    status = statuses[detector.confirmed]
    if live:
        lines = [f"Estado actual: {status}"]
        if detector.pending is not None:
            lines.append(f"Revisando: {statuses[detector.pending]}")
    else:
        lines = ["Estado de la batería no disponible."]
        if detector.confirmed is not None:
            lines.append(f"Último estado confirmado: {status}")

    if sample is not None:
        label = "Batería" if live else "Última lectura de la batería"
        lines.append(f"{label}: {sample.current:+.2f} A, {sample.voltage:.2f} V, {sample.charge_percent}% restante")
        watts = sample.voltage * sample.current
        if watts > 0:
            power = f"{watts:.1f} W (cargando)"
        elif watts < 0:
            power = f"{-watts:.1f} W (dando a la casa)"
        else:
            power = "0.0 W (cargada)"
        power_label = "Corriente" if live else "Última lectura de corriente"
        lines.append(f"{power_label}: {power}")
        lines.append(f"Leído hace {age} segundos.")
    return "\n".join(lines)


def alert_text(status: GridStatus, sample: BatteryReading, alert_timezone: str) -> str:
    title = "Se fue la luz" if status == "outage" else "Vino la luz"
    timestamp = datetime.now(ZoneInfo(alert_timezone)).strftime("%Y-%m-%d %I:%M:%S %p")
    return (
        f"{title}\n"
        f"Corriente: {sample.current:+.2f} A, {sample.charge_percent}% de carga\n"
        f"Detectado a las {timestamp}"
    )
