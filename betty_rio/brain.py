"""LLM inference wrapper and prompt builder."""

import logging
from pathlib import Path

from .config import LlmConfig, PersonalityConfig
from .sensor_monitor import SensorSnapshot

logger = logging.getLogger(__name__)


class BettyBrain:
    """Wraps llama-cpp-python for local LLM inference with sensor-aware prompts."""

    def __init__(self, llm_config: LlmConfig, personality: PersonalityConfig):
        self._config = llm_config
        self._personality = personality
        self._llm = None
        self._system_prompt = ""

    def initialize(self) -> None:
        """Load the LLM model and system prompt."""
        from llama_cpp import Llama

        logger.info("Loading LLM: %s (ctx=%d, threads=%d)",
                     self._config.model_path, self._config.n_ctx, self._config.n_threads)

        self._llm = Llama(
            model_path=self._config.model_path,
            n_ctx=self._config.n_ctx,
            n_threads=self._config.n_threads,
            n_gpu_layers=self._config.n_gpu_layers,
            verbose=False,
        )

        prompt_path = Path(self._personality.system_prompt_path)
        if prompt_path.exists():
            self._system_prompt = prompt_path.read_text(encoding="utf-8").strip()
            logger.info("System prompt loaded (%d chars)", len(self._system_prompt))
        else:
            self._system_prompt = "You are Betty, a car diagnostic assistant."
            logger.warning("System prompt not found at %s, using default", prompt_path)

    def ask(
        self,
        user_message: str,
        rag_context: list[str] | None = None,
        sensor_state: SensorSnapshot | None = None,
        conversation_history: list[dict[str, str]] | None = None,
    ) -> str:
        """Generate a response with RAG context and live sensor data."""
        if self._llm is None:
            raise RuntimeError("Call initialize() first")

        messages = self._build_messages(
            user_message, rag_context, sensor_state, conversation_history
        )

        response = self._llm.create_chat_completion(
            messages=messages,
            temperature=self._config.temperature,
            max_tokens=self._config.max_tokens,
        )

        content = response["choices"][0]["message"]["content"]
        return content.strip()

    def _build_messages(
        self,
        user_message: str,
        rag_context: list[str] | None,
        sensor_state: SensorSnapshot | None,
        history: list[dict[str, str]] | None,
    ) -> list[dict[str, str]]:
        """Assemble the full message list for the LLM."""
        system_parts = [self._system_prompt]

        if sensor_state and sensor_state.readings:
            sensor_text = self._format_sensors(sensor_state)
            system_parts.append(f"\nCURRENT SENSOR DATA:\n{sensor_text}")

        if rag_context:
            ctx = "\n---\n".join(rag_context)
            system_parts.append(f"\nKNOWLEDGE CONTEXT (retrieved from documentation):\n{ctx}")

        messages: list[dict[str, str]] = [
            {"role": "system", "content": "\n".join(system_parts)},
        ]

        if history:
            messages.extend(history[-6:])  # keep last 3 exchanges

        messages.append({"role": "user", "content": user_message})
        return messages

    def _format_sensors(self, state: SensorSnapshot) -> str:
        """Format live sensor data into a readable block for the LLM."""
        lines = []
        sensor_labels = {
            "rpm": ("RPM", "RPM"),
            "coolant_temp": ("Coolant Temp", "°C"),
            "maf_voltage": ("MAF Voltage", "V"),
            "battery_voltage": ("Battery", "V"),
            "tps_voltage": ("TPS", "V"),
            "vehicle_speed": ("Speed", "km/h"),
            "ignition_timing": ("Timing", "°"),
            "intake_air_temp": ("Intake Air Temp", "°C"),
            "fuel_temp": ("Fuel Temp", "°C"),
            "injector_lh": ("Injector LH", "ms"),
            "injector_rh": ("Injector RH", "ms"),
            "aac_valve": ("AAC Valve", "%"),
            "af_alpha_lh": ("A/F Alpha LH", "%"),
            "af_alpha_rh": ("A/F Alpha RH", "%"),
            "o2_lh": ("O2 LH", "mV"),
            "o2_rh": ("O2 RH", "mV"),
        }

        for sid, value in state.readings.items():
            available = state.available.get(sid, True)
            label, unit = sensor_labels.get(sid, (sid, ""))
            if available:
                lines.append(f"  {label}: {value:.1f} {unit}")
            else:
                lines.append(f"  {label}: -- (not available)")

        return "\n".join(lines) if lines else "  No sensor data available"
