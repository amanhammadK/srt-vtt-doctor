#!/usr/bin/env python3
"""Whisper Tiny Speech-to-Text"""
import whisper

def transcribe(audio_path: str, model_size: str = "tiny"):
    model = whisper.load_model(model_size)
    result = model.transcribe(audio_path)
    return {"text": result["text"].strip(), "language": result.get("language", "en"), "segments": len(result.get("segments", []))}

def main():
    import sys
    path = sys.argv[1] if len(sys.argv) > 1 else "audio.wav"
    result = transcribe(path)
    print(f"Text: {result['text']}")
    print(f"Language: {result['language']}")

if __name__ == "__main__":
    main()
