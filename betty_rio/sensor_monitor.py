"""Always-on sensor monitor that evaluates red-flag rules against live data."""

import asyncio
import logging
import time
from dataclasses import dataclass, field
from typing import Callable

logger = logging.getLogger(__name__)


@dataclass
class AlertRule:
    sensor_id: str
    label: str
    condition: str      # "above" or "below"
    threshold: float
    message: str        # TTS message template, e.g. "Coolant temp is {value}°C"
    severity: str = "warning"  # "warning" or "critical"


@dataclass
class SensorSnapshot:
    """Latest sensor readings from the Dash Pi."""
    readings: dict[str, float] = field(default_factory=dict)
    timestamp: float = 0.0
    available: dict[str, bool] = field(default_factory=dict)


class SensorMonitor:
    """Evaluates sensor data against alert rules continuously."""

    def __init__(
        self,
        rules: list[AlertRule],
        on_alert: Callable[[AlertRule, float], None] | None = None,
        cooldown: float = 30.0,
    ):
        self._rules = rules
        self._on_alert = on_alert
        self._cooldown = cooldown
        self._last_fired: dict[str, float] = {}
        self._latest = SensorSnapshot()

    @property
    def latest(self) -> SensorSnapshot:
        return self._latest

    def update(self, readings: dict[str, float], available: dict[str, bool] | None = None) -> None:
        """Push new sensor data into the monitor."""
        self._latest = SensorSnapshot(
            readings=readings,
            timestamp=time.time(),
            available=available or {k: True for k in readings},
        )
        self._evaluate()

    def _evaluate(self) -> None:
        now = time.time()
        for rule in self._rules:
            value = self._latest.readings.get(rule.sensor_id)
            if value is None:
                continue
            if not self._latest.available.get(rule.sensor_id, True):
                continue

            triggered = False
            if rule.condition == "above" and value > rule.threshold:
                triggered = True
            elif rule.condition == "below" and value < rule.threshold:
                triggered = True

            if not triggered:
                continue

            last = self._last_fired.get(rule.sensor_id, 0)
            if now - last < self._cooldown:
                continue

            self._last_fired[rule.sensor_id] = now
            logger.warning("ALERT [%s]: %s (value=%.1f, threshold=%.1f)",
                           rule.severity, rule.label, value, rule.threshold)

            if self._on_alert:
                self._on_alert(rule, value)


# Default Z32 alert rules (from knowledge base red flags)
DEFAULT_RULES = [
    AlertRule("coolant_temp", "High Coolant Temp", "above", 105,
             "Coolant temperature is {value:.0f} degrees. Pull over soon.", "critical"),
    AlertRule("coolant_temp", "Overheating", "above", 115,
             "Engine is overheating at {value:.0f} degrees! Shut it down.", "critical"),
    AlertRule("battery_voltage", "Low Battery", "below", 11.5,
             "Battery voltage is {value:.1f} volts. Charging system may have a problem.", "warning"),
    AlertRule("battery_voltage", "Very Low Battery", "below", 10.0,
             "Battery voltage is critically low at {value:.1f} volts.", "critical"),
    AlertRule("rpm", "High RPM", "above", 6800,
             "RPM is at {value:.0f}. Redline is 7000.", "warning"),
    AlertRule("rpm", "Over Redline", "above", 7200,
             "You are over redline at {value:.0f} RPM!", "critical"),
]
