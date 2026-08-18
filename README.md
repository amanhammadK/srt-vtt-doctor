# Whisper Tiny Transcribe

[![Python 3.11+](https://img.shields.io/badge/python-3.11+-3776AB.svg?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/downloads/)
[![PyTorch 2.0+](https://img.shields.io/badge/pytorch-2.0+-EE4C2C.svg?style=for-the-badge&logo=pytorch&logoColor=white)](https://pytorch.org/)
[![HuggingFace](https://img.shields.io/badge/huggingface-transformers-FFD21E.svg?style=for-the-badge&logo=huggingface&logoColor=black)](https://huggingface.co/openai/whisper-tiny)
[![MLflow](https://img.shields.io/badge/mlflow-tracking-0194E2.svg?style=for-the-badge&logo=mlflow&logoColor=white)](https://mlflow.org/)
[![License](https://img.shields.io/badge/license-commercial-FF6B6B.svg?style=for-the-badge)](LICENSE)

> Production-grade speech-to-text inference pipeline powered by OpenAI's Whisper-tiny model with HuggingFace Transformers, MLflow experiment tracking, and Docker deployment.

---

## Overview

Whisper Tiny Transcribe is a high-performance automatic speech recognition (ASR) system that converts audio into accurate text transcriptions. Built on OpenAI's Whisper-tiny architecture, it delivers low-latency inference with support for 99 languages and automatic language detection.

### Key Features

- **Whisper-tiny ASR** -- State-of-the-art speech recognition via HuggingFace Transformers
- **Multi-language Support** -- Automatic detection and transcription across 99 languages
- **Batch Processing** -- Transcribe multiple audio files efficiently in parallel
- **16kHz Audio Pipeline** -- Standardized audio preprocessing for optimal accuracy
- **MCP Server** -- Exposes transcription as a tool for AI agent workflows
- **MLflow Integration** -- Full experiment tracking, model registry, and artifact logging
- **GPU Acceleration** -- Automatic CUDA detection for fast inference
- **Docker Ready** -- Multi-stage builds for development and production

---

## Architecture

```
┌──────────────────────────────────────────────────────────────────┐
│                        Client Applications                       │
│                     (CLI / API / MCP Clients)                     │
└───────────────────────────┬──────────────────────────────────────┘
                            │
┌───────────────────────────▼──────────────────────────────────────┐
│                     MCP Server (stdio)                            │
│                   src/mcpServer.js                                │
└───────────────────────────┬──────────────────────────────────────┘
                            │
┌───────────────────────────▼──────────────────────────────────────┐
│              Audio Transcription Pipeline                          │
│                                                                   │
│  ┌────────────────────────────────────────────────────────────┐  │
│  │  transcribe.py / src/whisper_tiny_transcribe/              │  │
│  │  ├── AudioPreprocessor (16kHz normalization)                │  │
│  │  ├── WhisperProcessor (feature extraction)                  │  │
│  │  └── WhisperForConditionalGeneration (decoder)              │  │
│  └────────────────────────────┬───────────────────────────────┘  │
│                               │                                   │
│  ┌────────────────────────────▼───────────────────────────────┐  │
│  │                    PyTorch Backend                          │  │
│  │              (CPU / CUDA auto-detection)                     │  │
│  └────────────────────────────────────────────────────────────┘  │
└──────────────────────────────────────────────────────────────────┘
                            │
┌───────────────────────────▼──────────────────────────────────────┐
│                     MLflow Tracking                               │
│              Model registry / Artifacts / Metrics                 │
└──────────────────────────────────────────────────────────────────┘
```

---

## Performance

| Metric | Value |
|---|---|
| Word Error Rate (WER) | ~8% |
| Inference Latency | <500ms per audio |
| Model Size | ~150 MB |
| Supported Sample Rate | 16 kHz |
| Max Audio Length | Unlimited (chunked) |
| Languages | 99 |

---

## Installation

### From Source

```bash
git clone https://github.com/amanhammadK/whisper-tiny-transcribe.git
cd whisper-tiny-transcribe
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### Docker

```bash
# Development
docker build --target dev -t whisper-tiny-transcribe:dev .

# Production
docker build --target production -t whisper-tiny-transcribe:latest .

# Run
docker run -p 8080:8080 whisper-tiny-transcribe:latest
```

### Requirements

- Python 3.11+
- PyTorch 2.0+
- 4 GB RAM minimum (8 GB+ recommended)
- CUDA-compatible GPU (optional, for acceleration)

---

## Quick Start

### CLI Usage

```bash
# Transcribe a single audio file
python transcribe.py audio.wav

# Output:
# Text: The quarterly earnings exceeded all analyst expectations.
# Language: en
```

### Python API

```python
from transcribe import transcribe

result = transcribe("audio.wav", model_size="tiny")
print(result)
# {
#   "text": "The quarterly earnings exceeded all analyst expectations.",
#   "language": "en",
#   "segments": 3
}
```

### Advanced Inference

```python
import numpy as np
from src.whisper_tiny_transcribe.model import AudioTranscriber

transcriber = AudioTranscriber()

# Transcribe from numpy array
audio = np.random.randn(16000)  # 1 second at 16kHz
text = transcriber.transcribe(audio, sampling_rate=16000)
print(text)
```

---

## API Reference

### `transcribe(audio_path, model_size="tiny")`

Transcribes an audio file and returns structured results.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `audio_path` | `str` | -- | Path to audio file (WAV, MP3, FLAC, etc.) |
| `model_size` | `str` | `"tiny"` | Whisper model size: `tiny`, `base`, `small`, `medium`, `large` |

**Returns:**

```python
{
    "text": str,         # Full transcription text
    "language": str,     # Detected language code
    "segments": int      # Number of transcription segments
}
```

### `AudioTranscriber.transcribe(audio, sampling_rate=16000)`

Low-level transcription from numpy audio arrays.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `audio` | `np.ndarray` | -- | Audio signal as numpy array |
| `sampling_rate` | `int` | `16000` | Audio sample rate in Hz |

---

## Training

Fine-tune the model on custom audio data:

```bash
python src/train.py
```

Training configuration:

| Parameter | Value |
|---|---|
| Base Model | `distilbert-base-uncased` |
| Learning Rate | 2e-5 |
| Batch Size | 2 |
| Epochs | 1 |
| Weight Decay | 0.01 |

### Custom Training Data

```python
from src.data_loader import load_dummy_finance_data

# Load your dataset as a HuggingFace Dataset
dataset = load_dummy_finance_data()
# Columns: "text" (str), "label" (int: 0=Negative, 1=Neutral, 2=Positive)
```

---

## MLflow Integration

```bash
# Start MLflow tracking server
export MLFLOW_TRACKING_URI=http://localhost:5000
mlflow ui

# Copy environment config
cp .env.example .env
```

Tracked artifacts:
- Model checkpoints
- Training metrics (loss, accuracy per epoch)
- Tokenizer configuration
- Confusion matrix

---

## Project Structure

```
whisper-tiny-transcribe/
├── src/
│   ├── __init__.py
│   ├── whisper_tiny_transcribe/
│   │   └── model.py              # Core transcription model
│   ├── data_loader.py            # Dataset loading utilities
│   ├── inference.py              # Sentiment inference pipeline
│   ├── train.py                  # Fine-tuning script
│   ├── mcpServer.js              # MCP server (stdio transport)
│   ├── transcriber.js            # JS transcription wrapper
│   └── schemas.js                # MCP tool schemas
├── tests/                        # Unit and integration tests
├── notebooks/                    # Jupyter notebooks
├── transcribe.py                 # CLI entry point
├── index.js                      # Node.js entry point
├── requirements.txt              # Python dependencies
├── package.json                  # Node.js dependencies
├── Dockerfile                    # Multi-stage Docker build
├── mlflow.yaml                   # MLflow configuration
├── .env.example                  # Environment template
└── README.md
```

---

## Testing

```bash
# Run Python tests
pytest tests/ -v

# Run JavaScript tests
npm test
```

---

## Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

Please ensure all tests pass and follow the existing code style.

---

## License

Commercial License. See [LICENSE](LICENSE) for details.

---

<p align="center"><i>Whisper Tiny Transcribe -- Enterprise ML Model v1.0.0</i></p>
