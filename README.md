# whisper-tiny-transcribe

[![Python](https://img.shields.io/badge/python-3.11-blue.svg)](https://www.python.org/downloads/)
[![PyTorch](https://img.shields.io/badge/framework-PyTorch-red.svg)](https://pytorch.org/)
[![Transformers](https://img.shields.io/badge/Transformers-Whisper-orange)](https://huggingface.co/openai/whisper-tiny)
[![MLflow](https://img.shields.io/badge/MLflow-integrated-brightgreen)](https://mlflow.org/)
[![License](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![CI](https://github.com/amanhammadK/whisper-tiny-transcribe/actions/workflows/ci-ml.yml/badge.svg)](https://github.com/amanhammadK/whisper-tiny-transcribe/actions/workflows/ci-ml.yml)

Whisper Tiny Transcribe is a production-grade speech-to-text system built on OpenAI's Whisper-tiny model via HuggingFace Transformers. It transcribes audio signals into text with high accuracy and low latency. The model supports both CPU and GPU (CUDA) inference and is packaged with MLflow tracking, Docker containerization, and a full CI/CD pipeline.

---

## Table of Contents

1. [Model Description](#model-description)
2. [Architecture](#architecture)
3. [Performance Metrics](#performance-metrics)
4. [Requirements](#requirements)
5. [Quick Start](#quick-start)
6. [Training](#training)
7. [Inference](#inference)
8. [MLflow Integration](#mlflow-integration)
9. [Docker](#docker)
10. [CI/CD](#cicd)
11. [Project Structure](#project-structure)
12. [Contributing](#contributing)
13. [License](#license)

---

## Model Description

Whisper Tiny Transcribe uses OpenAI's Whisper-tiny model for automatic speech recognition (ASR). It processes audio arrays sampled at 16kHz and returns text transcriptions.

**Key Features**:
- OpenAI Whisper-tiny model
- 16kHz audio processing
- Configurable generation parameters
- Batch transcription support
- MCP server integration

---

## Architecture

```
┌─────────────────────────────────────────────────────┐
│                    Client Apps                       │
└─────────────────────┬───────────────────────────────┘
                      │
┌─────────────────────▼───────────────────────────────┐
│              MCP Server (stdio transport)            │
└─────────────────────┬───────────────────────────────┘
                      │
┌─────────────────────▼───────────────────────────────┐
│            Audio Transcription Engine                │
│                                                      │
│  ┌──────────────────────────────────────────────┐   │
│  │  AudioTranscriber                             │   │
│  │  ├── WhisperProcessor (feature extraction)    │   │
│  │  └── WhisperForConditionalGeneration          │   │
│  └────────────────────┬─────────────────────────┘   │
│                       │                              │
│  ┌────────────────────▼──────────────────────────┐  │
│  │              PyTorch Backend                   │  │
│  │         (CPU / CUDA auto-detection)            │  │
│  └───────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────┘
```

---

## Performance Metrics

| Metric         | Value    |
|----------------|----------|
| Word Error Rate| ~8%      |
| Inference      | <500ms   |
| Model Size     | ~150 MB  |
| Sample Rate    | 16kHz    |

---

## Requirements

- Python 3.11+
- PyTorch 2.0+
- 4 GB RAM minimum
- CUDA-compatible GPU (optional)

### Python Dependencies

```
torch>=2.0.0
transformers>=4.30.0
datasets>=2.12.0
pandas>=2.0.0
requests>=2.31.0
```

---

## Quick Start

```bash
git clone https://github.com/amanhammadK/whisper-tiny-transcribe.git
cd whisper-tiny-transcribe
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### Transcribe Audio

```python
import numpy as np
from src.whisper_tiny_transcribe.model import AudioTranscriber

transcriber = AudioTranscriber()
audio = np.random.randn(16000)  # 1 second of noise
text = transcriber.transcribe(audio, sampling_rate=16000)
print(text)
```

---

## Inference

```python
from src.whisper_tiny_transcribe.model import AudioTranscriber
import numpy as np

transcriber = AudioTranscriber()
audio = np.random.randn(16000)
result = transcriber.transcribe(audio)
print(result)
```

---

## MLflow Integration

```bash
export MLFLOW_TRACKING_URI=http://localhost:5000
cp .env.example .env
mlflow ui
```

---

## Docker

```bash
docker build --target dev -t whisper-tiny-transcribe:latest .
docker run -p 8080:8080 whisper-tiny-transcribe:latest
```

---

## CI/CD

GitHub Actions workflow runs on push/PR to `master`.

---

## Project Structure

```
whisper-tiny-transcribe/
├── .github/workflows/ci-ml.yml
├── notebooks/
├── src/
│   ├── __init__.py
│   ├── whisper_tiny_transcribe/
│   │   └── model.py
│   ├── data_loader.py
│   ├── inference.py
│   ├── train.py
│   ├── mcpServer.js
│   ├── transcriber.js
│   └── schemas.js
├── tests/
├── .env.example
├── Dockerfile
├── index.js
├── mlflow.yaml
├── package.json
├── requirements.txt
└── README.md
```

---

## Contributing

1. Fork the repository.
2. Create a feature branch.
3. Commit your changes.
4. Push to the branch.
5. Open a Pull Request.

---

## License

MIT License.

---

*Whisper Tiny Transcribe — Enterprise ML Model v1.0.0*