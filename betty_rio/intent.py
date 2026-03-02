"""Intent router: classify user input into actionable categories."""

import re
from dataclasses import dataclass
from enum import Enum


class IntentType(Enum):
    SENSOR_QUERY = "sensor_query"     # "What's my coolant temp?"
    COMMAND = "command"               # "Read fault codes"
    DIAGNOSTIC = "diagnostic"         # "Why is my idle rough?"
    KNOWLEDGE = "knowledge"           # "What's the FSM spec for..."
    CONTROL = "control"               # "Turn on the fan"
    GREETING = "greeting"             # "Hey Betty"
    UNKNOWN = "unknown"


@dataclass
class ParsedIntent:
    intent: IntentType
    raw_text: str
    sensor_id: str | None = None      # for SENSOR_QUERY
    command_name: str | None = None    # for COMMAND / CONTROL
    command_args: dict | None = None


# Keyword patterns for fast classification (LLM fallback for ambiguous)
_SENSOR_PATTERNS = [
    (r"\b(coolant|temp|temperature)\b", "coolant_temp"),
    (r"\brpm\b", "rpm"),
    (r"\b(battery|voltage|charging)\b", "battery_voltage"),
    (r"\b(tps|throttle)\b", "tps_voltage"),
    (r"\b(speed|mph|km)\b", "vehicle_speed"),
    (r"\b(maf|airflow|air flow)\b", "maf_voltage"),
    (r"\b(timing|advance)\b", "ignition_timing"),
    (r"\b(o2|oxygen|lambda)\b", "o2_lh"),
    (r"\b(injector|pulse width)\b", "injector_lh"),
    (r"\b(idle|aac|iac)\b", "aac_valve"),
    (r"\b(alpha|fuel trim|a/?f)\b", "af_alpha_lh"),
    (r"\b(intake air)\b", "intake_air_temp"),
    (r"\b(fuel temp)\b", "fuel_temp"),
]

_COMMAND_PATTERNS = [
    (r"\b(read|check|get).{0,10}(fault|code|dtc)", "read_fault_codes"),
    (r"\b(clear|erase|reset).{0,10}(fault|code|dtc)", "clear_fault_codes"),
    (r"\b(part number|ecu info|ecu number)", "read_ecu_info"),
]

_CONTROL_PATTERNS = [
    (r"\b(fan|cooling).{0,10}(on|off|low|high)", "fan_control"),
    (r"\bpower balance\b", "power_balance"),
    (r"\b(clear|reset).{0,10}self.?learn", "clear_self_learn"),
]

_DIAGNOSTIC_KEYWORDS = [
    "why", "diagnose", "problem", "issue", "wrong", "rough", "stall",
    "misfire", "lean", "rich", "hunt", "surge", "won't start", "no start",
]

_GREETING_KEYWORDS = ["hey betty", "hello betty", "hi betty", "yo betty"]


def classify(text: str) -> ParsedIntent:
    """Classify user input into an intent using keyword matching."""
    lower = text.lower().strip()

    for kw in _GREETING_KEYWORDS:
        if kw in lower:
            return ParsedIntent(IntentType.GREETING, text)

    for pattern, cmd in _COMMAND_PATTERNS:
        if re.search(pattern, lower):
            return ParsedIntent(IntentType.COMMAND, text, command_name=cmd)

    for pattern, cmd in _CONTROL_PATTERNS:
        if re.search(pattern, lower):
            return ParsedIntent(IntentType.CONTROL, text, command_name=cmd)

    for kw in _DIAGNOSTIC_KEYWORDS:
        if kw in lower:
            return ParsedIntent(IntentType.DIAGNOSTIC, text)

    if any(q in lower for q in ["what's", "what is", "how's", "how is", "show me"]):
        for pattern, sid in _SENSOR_PATTERNS:
            if re.search(pattern, lower):
                return ParsedIntent(IntentType.SENSOR_QUERY, text, sensor_id=sid)

    if any(q in lower for q in ["spec", "fsm", "manual", "factory", "torque", "resistance"]):
        return ParsedIntent(IntentType.KNOWLEDGE, text)

    return ParsedIntent(IntentType.UNKNOWN, text)
