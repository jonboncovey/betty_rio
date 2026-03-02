"""Configuration loader."""

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel


class LlmConfig(BaseModel):
    model_path: str = "models/llama-3.2-3b-instruct.Q4_K_M.gguf"
    n_ctx: int = 2048
    n_threads: int = 4
    n_gpu_layers: int = 0
    temperature: float = 0.3
    max_tokens: int = 256


class RagConfig(BaseModel):
    db_path: str = "data/chroma_db"
    embedding_model: str = "all-MiniLM-L6-v2"
    chunk_size: int = 500
    chunk_overlap: int = 50
    top_k: int = 5


class TtsConfig(BaseModel):
    model_path: str = "models/piper/en_US-lessac-medium.onnx"
    sample_rate: int = 22050
    speaker_id: int = 0


class SttConfig(BaseModel):
    model_path: str = "models/whisper-base.bin"
    language: str = "en"
    use_push_to_talk: bool = True


class SensorConfig(BaseModel):
    dash_pi_host: str = "192.168.1.10"
    dash_pi_port: int = 50051
    protocol: str = "grpc"


class AlertConfig(BaseModel):
    enabled: bool = True
    cooldown_seconds: int = 30
    rules_path: str = "data/alert_rules.yaml"


class PersonalityConfig(BaseModel):
    name: str = "Betty"
    system_prompt_path: str = "prompts/system.txt"
    voice_style: str = "concise"


class RioConfig(BaseModel):
    llm: LlmConfig = LlmConfig()
    rag: RagConfig = RagConfig()
    tts: TtsConfig = TtsConfig()
    stt: SttConfig = SttConfig()
    sensor: SensorConfig = SensorConfig()
    alerts: AlertConfig = AlertConfig()
    personality: PersonalityConfig = PersonalityConfig()


def load_config(path: str | Path = "config.yaml") -> RioConfig:
    """Load configuration from YAML, falling back to defaults."""
    path = Path(path)
    if path.exists():
        raw: dict[str, Any] = yaml.safe_load(path.read_text()) or {}
        return RioConfig(**raw)
    return RioConfig()
