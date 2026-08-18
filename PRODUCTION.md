# whisper-tiny-transcribe

Speech transcription using OpenAI Whisper Tiny model

## Quick Start

```bash
pip install -r requirements.txt
cp .env.example .env
# Edit .env with your credentials
python transcribe.py
```


## Tools

- **transcribe** — Transcribe audio file to text
- **batch_transcribe** — Transcribe multiple audio files

## Docker

```bash
docker build -t whisper-tiny-transcribe .
docker run -p 8080:8080 --env-file .env whisper-tiny-transcribe
```

## Health Check

```bash
curl http://localhost:8080/health
```

## API

Connect via MCP protocol:
- **SSE endpoint:** `http://localhost:8080/sse`
- **Message endpoint:** `http://localhost:8080/message`

## License

MIT
