# betty_rio

> *In fighter jets, the RIO is the backseater who manages all the sensors and talks to the pilot. Betty is your RIO.*

RAG-augmented local LLM voice assistant for the 1990 Nissan 300ZX (Z32), running on Raspberry Pi 5.

## What it does

- Monitors live ECU sensor data via [betty_brain](https://github.com/jonboncovey/betty_brain)
- Answers questions using RAG over the Factory Service Manual and community knowledge
- Speaks warnings through car speakers ("Coolant temp is climbing")
- Executes ECU commands by voice ("Betty, read my fault codes")
- Diagnoses problems with sensor data + knowledge context

## Architecture

```
Mic → Whisper STT → Intent Router → LLM + RAG → Piper TTS → Speaker
                                        ↑
                          Sensor stream from Dash Pi (betty_brain)
                          Knowledge base (FSM, Z32 Wiki, specs)
```

## Tech Stack

- **LLM:** llama.cpp (Llama 3.2 3B or Phi-3 Mini, quantized Q4)
- **RAG:** sentence-transformers embeddings + ChromaDB
- **TTS:** Piper (offline, low-latency)
- **STT:** Whisper.cpp (tiny/base model)
- **Sensor data:** gRPC/WebSocket client to Dash Pi

## Status

Foundation phase. See [docs/PLAN.md](docs/PLAN.md) for the full roadmap.

## Part of the Bitchin' Betty ecosystem

- [betty_brain](https://github.com/jonboncovey/betty_brain) — Consult I protocol library (Dart)
- [betty_go](https://github.com/jonboncovey/betty_go) — Android diagnostic app (Flutter)
- **betty_rio** — This repo. The AI voice assistant.
