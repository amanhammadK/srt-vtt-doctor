"""Enable ``python -m srt_vtt_doctor`` invocation."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
