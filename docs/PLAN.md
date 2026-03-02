# betty_rio — Plan

> The RIO (Radar Intercept Officer) for your Z32. A RAG-augmented local LLM
> running on Raspberry Pi 5, with voice I/O, real-time sensor awareness,
> and command access to the ECU via betty_brain.

---

## What Betty RIO Does

1. **Listens** to live sensor streams from the Dash Pi (via betty_brain)
2. **Knows** the Z32 inside and out (RAG over FSM, wiring diagrams, community knowledge)
3. **Speaks** warnings and answers through a car speaker ("Oil pressure dropping", "Code 33: O2 sensor left bank")
4. **Obeys** voice commands ("Betty, read my fault codes", "Betty, what's my coolant temp?")
5. **Diagnoses** problems using sensor data + knowledge base ("Your idle is hunting — AAC valve duty cycle is erratic, likely a vacuum leak")

---

## Architecture

```
┌──────────────────────────────────────────────────────┐
│                    STEREO PI (Pi 5)                   │
│                                                      │
│  ┌──────────┐    ┌───────────┐    ┌──────────────┐  │
│  │ Mic/STT  │───►│  Intent   │───►│  LLM + RAG   │  │
│  │ (Whisper) │    │  Router   │    │  (llama.cpp)  │  │
│  └──────────┘    └───────────┘    └──────┬───────┘  │
│                                          │          │
│  ┌──────────┐    ┌───────────┐    ┌──────▼───────┐  │
│  │ Speaker  │◄───│    TTS    │◄───│  Response    │  │
│  │          │    │  (Piper)  │    │  Generator   │  │
│  └──────────┘    └───────────┘    └──────────────┘  │
│                                                      │
│  ┌──────────────────────────────────────────────┐   │
│  │          Sensor Monitor (always-on)           │   │
│  │  Subscribes to Dash Pi sensor stream          │   │
│  │  Evaluates red-flag rules continuously        │   │
│  │  Triggers unprompted alerts via TTS           │   │
│  └──────────────────────────────────────────────┘   │
│                         │                            │
│                         ▼                            │
│  ┌──────────────────────────────────────────────┐   │
│  │        betty_brain Client (gRPC/WS)           │   │
│  │  Receives sensor data from Dash Pi            │   │
│  │  Sends ECU commands (DTC, active tests)       │   │
│  └──────────────────────────────────────────────┘   │
└──────────────────────────┬───────────────────────────┘
                           │ ethernet
                           ▼
                   ┌───────────────┐
                   │   DASH PI     │
                   │  betty_brain  │
                   │  ↕ USB serial │
                   │   Z32 ECU     │
                   └───────────────┘
```

---

## Components & Tech Stack

### 1. Local LLM (the brain)

| Option | Size | Pi 5 8GB? | Notes |
|--------|------|-----------|-------|
| Llama 3.2 1B | ~1.2GB Q4 | Yes, fast | Good baseline, may lack reasoning depth |
| Llama 3.2 3B | ~2.5GB Q4 | Yes, usable | Better reasoning, ~5-8 tok/s |
| Phi-3 Mini 3.8B | ~2.8GB Q4 | Yes, usable | Strong reasoning for size |
| Gemma 2 2B | ~1.8GB Q4 | Yes, fast | Good instruction following |

**Runtime:** `llama-cpp-python` (Python bindings for llama.cpp, supports ARM NEON on Pi 5)

**System prompt** will establish Betty's personality: concise, mechanic-knowledgeable, uses the sensor context window, speaks in short sentences suitable for TTS.

### 2. RAG Pipeline (the knowledge)

**What gets indexed:**
- Z32 Factory Service Manual sections (engine, electrical, fuel, sensors)
- `z32_knowledge_base.json` (sensor specs, ranges, red flags)
- `consult_protocol_reference.md` (protocol details)
- Community knowledge (NICOclub, Z32 Wiki, TTZ forum curated posts)
- Wiring diagrams and pinout tables (text-extracted)

**Stack:**
- **Embeddings:** `all-MiniLM-L6-v2` via `sentence-transformers` (~80MB, runs on Pi)
- **Vector store:** ChromaDB (lightweight, file-based, no server needed)
- **Chunking:** Markdown-aware splitter, ~500 tokens per chunk with overlap
- **Retrieval:** Top-5 chunks injected into LLM context before each query

### 3. TTS — Text to Speech (the voice)

**Piper TTS** — specifically designed for edge/embedded:
- Runs offline, ~50MB per voice model
- Very low latency on Pi 5 (~100ms for short utterances)
- Multiple voice options (we want something distinctive for Betty)
- Outputs raw PCM → pipe to ALSA/PulseAudio

### 4. STT — Speech to Text (the ears)

**Whisper.cpp** (C++ port of OpenAI Whisper):
- `whisper-tiny` or `whisper-base` model (~75MB / ~150MB)
- Runs on Pi 5 with acceptable latency (~1-2s for short commands)
- Wake word detection can be a separate lightweight model (Porcupine or openWakeWord)

**Alternative:** Physical push-to-talk button on the steering wheel (simpler, more reliable in a noisy car)

### 5. Sensor Monitor (the watchdog)

Always-on background process that:
- Subscribes to the sensor data stream from Dash Pi
- Evaluates a rule engine (loaded from `z32_knowledge_base.json` red flags)
- Triggers TTS alerts for critical conditions without being asked
- Maintains a rolling context window of recent sensor state for the LLM

### 6. Intent Router

Classifies user input into categories:
- **sensor_query** — "What's my coolant temp?" → read from live data
- **command** — "Read fault codes" → send via betty_brain client
- **diagnostic** — "Why is my idle rough?" → RAG + sensor context → LLM
- **knowledge** — "What's the FSM spec for fuel pressure?" → RAG → LLM
- **control** — "Turn on the low speed fan" → active test via betty_brain

Can be rule-based (keyword matching) for speed, with LLM fallback for ambiguous queries.

---

## What You (Jon) Need To Do

### Hardware
- [ ] **Get a Pi 5 (8GB)** for the stereo unit (you may already have one)
- [ ] **USB sound card or DAC HAT** for audio output to car speakers
- [ ] **Microphone** — USB mic or I2S MEMS mic (or just use push-to-talk button)
- [ ] **Ethernet cable** between Dash Pi and Stereo Pi
- [ ] **Power supply** — 5V 5A for Pi 5 (wire to accessory power with a buck converter)
- [ ] **Storage** — 32GB+ microSD or NVMe HAT (NVMe preferred for LLM inference speed)

### Software Understanding
- [ ] **Pick an LLM** — Download a few Q4_K_M GGUF models, benchmark on your Pi 5:
  ```bash
  # Install llama-cpp-python on the Pi
  pip install llama-cpp-python
  # Download a model
  wget https://huggingface.co/TheBloke/Llama-2-7B-Chat-GGUF/resolve/main/llama-2-7b-chat.Q4_K_M.gguf
  # Test inference speed
  python -c "from llama_cpp import Llama; m = Llama('model.gguf', n_ctx=2048); print(m('Hello', max_tokens=50))"
  ```
  Target: >3 tokens/sec for usable conversation speed.

- [ ] **Decide on voice input approach:**
  - Push-to-talk button (reliable, no false triggers in loud car) — recommended
  - Wake word + continuous listening (cool but harder in a car environment)
  - Touch screen tap (if the stereo Pi has a display)

- [ ] **Pick a Piper voice** — Listen to samples at https://rhasspy.github.io/piper-samples/
  and pick one that feels right for Betty

- [ ] **Decide on the network protocol** between Pis:
  - gRPC (typed, bidirectional streaming, generated client/server) — my recommendation
  - WebSocket + JSON (simpler, more flexible, easier to debug)
  - MQTT (if you want pub/sub with potential for more devices later)

### Data Collection
- [ ] **Keep recording ECU data** with betty_go every time you drive — the replay files become training/test data for Betty's diagnostic reasoning
- [ ] **Bookmark useful Z32 forum posts** (NICOclub, TTZ, Z32 Wiki) — I'll scrape and index them for RAG
- [ ] **Identify FSM sections to prioritize** — engine control, fuel, electrical are highest value

---

## What I (the Agent) Can Do Now

### Phase 1: Foundation (this repo)
- [x] Project structure and plan document
- [x] Python package scaffold with dependencies
- [x] Configuration system
- [ ] betty_brain gRPC/WebSocket client (receives sensor data, sends commands)
- [ ] Sensor monitor with rule-based alerts
- [ ] RAG indexing pipeline (chunk, embed, store)

### Phase 2: LLM Integration
- [ ] LLM inference wrapper (llama-cpp-python)
- [ ] System prompt engineering for Betty's personality
- [ ] Context window builder (sensor state + RAG chunks + conversation history)
- [ ] Intent router (classify user input → action)
- [ ] Response generator (LLM output → structured response)

### Phase 3: Voice
- [ ] Piper TTS integration
- [ ] Whisper STT integration (or push-to-talk input)
- [ ] Audio pipeline (mic → STT → router → LLM → TTS → speaker)
- [ ] Unprompted alert system (sensor monitor → TTS)

### Phase 4: Polish
- [ ] Conversation memory (remember recent exchanges)
- [ ] Diagnostic session mode ("Betty, diagnose my startup")
- [ ] Learning from corrections ("No Betty, that's actually normal for this car")
- [ ] Dashboard integration (display Betty's responses on Dash Pi screen)

---

## RAG: What You Need to Understand

### What is RAG?
Retrieval-Augmented Generation. Instead of the LLM knowing everything from training, we **look up** relevant information at query time and feed it into the prompt. This means:
- Betty doesn't need to have Z32 knowledge baked into the model weights
- We can update her knowledge by adding documents, no retraining needed
- Small models (3B params) can punch way above their weight with good retrieval
- Answers are grounded in real sources, less hallucination

### How it works for Betty:

```
User: "Why won't my car start?"
         │
         ▼
    ┌─────────┐
    │ Embed   │  Convert question to a vector
    │ query   │
    └────┬────┘
         │
         ▼
    ┌─────────┐
    │ Search  │  Find the 5 most relevant chunks from the knowledge base
    │ ChromaDB│  (e.g., "no-start diagnostic procedure", "CAS sensor specs",
    └────┬────┘   "fuel pump circuit", "ECU fault code 11")
         │
         ▼
    ┌─────────┐
    │ Build   │  System prompt + retrieved chunks + live sensor data + question
    │ prompt  │
    └────┬────┘
         │
         ▼
    ┌─────────┐
    │  LLM    │  "Based on your sensor data, battery is 12.4V (good),
    │ generate│   no RPM signal detected. Check CAS sensor connection
    └────┬────┘   at the distributor. FSM spec: 480-520 ohms across pins.
         │        You have fault code 11 stored: Crank Angle Sensor circuit."
         ▼
    ┌─────────┐
    │  TTS    │  Betty speaks the answer
    └─────────┘
```

### What makes RAG good or bad:
- **Good chunking** = good retrieval. If we split the FSM poorly, Betty gets irrelevant context.
- **Good embeddings** = good matching. The embedding model needs to understand automotive terminology.
- **Good prompting** = good answers. The system prompt tells the LLM how to use the retrieved context.
- **Small models need more help** — we compensate with better retrieval and more structured prompts.

### The key limitation:
RAG retrieval is only as good as the indexed documents. If the answer isn't in the knowledge base, Betty will either say "I don't know" (good) or hallucinate (bad). The system prompt should instruct her to say when she's uncertain.

---

## Estimated Resource Budget (Pi 5 8GB)

| Component | RAM | Disk | CPU |
|-----------|-----|------|-----|
| LLM (3B Q4) | ~3GB | ~2.5GB | Heavy during inference |
| Embeddings model | ~200MB | ~80MB | Light (only during queries) |
| ChromaDB | ~100MB | ~50-500MB | Negligible |
| Piper TTS | ~100MB | ~50MB | Light |
| Whisper STT | ~200MB | ~150MB | Moderate during transcription |
| Sensor monitor | ~50MB | — | Negligible |
| OS + Python | ~500MB | ~2GB | — |
| **Total** | **~4.2GB** | **~5.5GB** | Fits in 8GB with headroom |

NVMe storage strongly recommended — model loading from microSD is painfully slow.
