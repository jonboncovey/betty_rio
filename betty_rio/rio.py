"""Main orchestrator: ties together LLM, RAG, sensors, intents, and voice."""

import logging

from .brain import BettyBrain
from .config import RioConfig
from .intent import IntentType, ParsedIntent, classify
from .rag import RagPipeline
from .sensor_monitor import SensorMonitor, DEFAULT_RULES

logger = logging.getLogger(__name__)


class BettyRio:
    """Top-level coordinator for the Betty RIO system."""

    def __init__(self, config: RioConfig):
        self._config = config
        self._brain = BettyBrain(config.llm, config.personality)
        self._rag = RagPipeline(config.rag.db_path, config.rag.embedding_model, config.rag.top_k)
        self._monitor = SensorMonitor(
            rules=DEFAULT_RULES,
            on_alert=self._handle_alert,
            cooldown=config.alerts.cooldown_seconds,
        )
        self._conversation: list[dict[str, str]] = []
        self._tts_callback = None  # set by voice layer

    def initialize(self) -> None:
        """Load all models and connect to data sources."""
        logger.info("Initializing Betty RIO...")
        self._rag.initialize()
        self._brain.initialize()
        logger.info("Betty RIO ready.")

    def set_tts_callback(self, callback) -> None:
        """Register a function to call when Betty needs to speak."""
        self._tts_callback = callback

    def process_input(self, text: str) -> str:
        """Process user text input and return Betty's response."""
        intent = classify(text)
        logger.info("Intent: %s (raw: %s)", intent.intent.value, text[:80])

        response = self._handle_intent(intent)

        self._conversation.append({"role": "user", "content": text})
        self._conversation.append({"role": "assistant", "content": response})

        # Trim conversation history
        if len(self._conversation) > 12:
            self._conversation = self._conversation[-12:]

        return response

    def update_sensors(self, readings: dict[str, float], available: dict[str, bool] | None = None) -> None:
        """Push new sensor data from the Dash Pi."""
        self._monitor.update(readings, available)

    def _handle_intent(self, intent: ParsedIntent) -> str:
        match intent.intent:
            case IntentType.GREETING:
                return self._greet()
            case IntentType.SENSOR_QUERY:
                return self._answer_sensor_query(intent)
            case IntentType.COMMAND:
                return self._handle_command(intent)
            case IntentType.CONTROL:
                return self._handle_control(intent)
            case IntentType.DIAGNOSTIC:
                return self._diagnose(intent)
            case IntentType.KNOWLEDGE:
                return self._answer_knowledge(intent)
            case _:
                return self._fallback(intent)

    def _greet(self) -> str:
        sensor = self._monitor.latest
        if sensor.readings:
            rpm = sensor.readings.get("rpm", 0)
            if rpm > 500:
                return "Hey. Engine's running, everything looks normal."
            else:
                return "Hey. Key's on, standing by."
        return "Hey. Not connected to the ECU yet."

    def _answer_sensor_query(self, intent: ParsedIntent) -> str:
        """Answer a direct sensor value question from live data."""
        sid = intent.sensor_id
        if not sid:
            return self._fallback(intent)

        snapshot = self._monitor.latest
        value = snapshot.readings.get(sid)

        if value is None:
            return f"I don't have a reading for that sensor right now."

        if not snapshot.available.get(sid, True):
            return "That sensor is returning no-reading. Normal with the engine off."

        # For simple queries, answer directly without LLM
        labels = {
            "rpm": ("RPM", "RPM", ""),
            "coolant_temp": ("Coolant temp", "°C", "Normal operating range is 80-95°C."),
            "battery_voltage": ("Battery voltage", "V", "Should be 13.5-14.5V with engine running."),
            "tps_voltage": ("TPS", "V", "Should be about 0.45V at closed throttle."),
            "vehicle_speed": ("Speed", "km/h", ""),
            "maf_voltage": ("MAF voltage", "V", ""),
            "ignition_timing": ("Timing", "degrees", "Factory spec is 15° BTDC at idle."),
        }
        label, unit, note = labels.get(sid, (sid, "", ""))
        response = f"{label} is {value:.1f} {unit}."
        if note:
            response += f" {note}"
        return response

    def _handle_command(self, intent: ParsedIntent) -> str:
        """Execute an ECU command via the Dash Pi connection."""
        # TODO: Wire to actual betty_brain gRPC client
        cmd = intent.command_name
        if cmd == "read_fault_codes":
            return "Reading fault codes... (command relay not connected yet)"
        elif cmd == "clear_fault_codes":
            return "Clearing fault codes... (command relay not connected yet)"
        elif cmd == "read_ecu_info":
            return "Reading ECU part number... (command relay not connected yet)"
        return f"Command '{cmd}' acknowledged but not wired up yet."

    def _handle_control(self, intent: ParsedIntent) -> str:
        """Execute an active test / control command."""
        # TODO: Wire to actual betty_brain gRPC client
        return f"Control command '{intent.command_name}' acknowledged but not wired up yet."

    def _diagnose(self, intent: ParsedIntent) -> str:
        """Use RAG + sensor context + LLM for diagnostic reasoning."""
        rag_chunks = self._rag.query(intent.raw_text)
        sensor = self._monitor.latest

        return self._brain.ask(
            user_message=intent.raw_text,
            rag_context=rag_chunks,
            sensor_state=sensor,
            conversation_history=self._conversation,
        )

    def _answer_knowledge(self, intent: ParsedIntent) -> str:
        """Use RAG + LLM for knowledge questions about the car."""
        rag_chunks = self._rag.query(intent.raw_text)

        return self._brain.ask(
            user_message=intent.raw_text,
            rag_context=rag_chunks,
            sensor_state=self._monitor.latest,
            conversation_history=self._conversation,
        )

    def _fallback(self, intent: ParsedIntent) -> str:
        """Route ambiguous input through the LLM."""
        rag_chunks = self._rag.query(intent.raw_text)

        return self._brain.ask(
            user_message=intent.raw_text,
            rag_context=rag_chunks,
            sensor_state=self._monitor.latest,
            conversation_history=self._conversation,
        )

    def _handle_alert(self, rule, value: float) -> None:
        """Called by the sensor monitor when a red-flag condition triggers."""
        message = rule.message.format(value=value)
        logger.warning("BETTY ALERT: %s", message)
        if self._tts_callback:
            self._tts_callback(message)
