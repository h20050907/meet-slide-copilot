"""CLI entry point for Meet Slide Copilot."""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from audio_transcriber import list_input_devices
from llm_client import LLMClient
from overlay_app import OverlayApp


def load_dotenv(path: str = ".env") -> None:
    """Minimal .env loader (no python-dotenv dependency required)."""
    env_path = Path(path)
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Real-time Google Meet presentation Q&A overlay backed by your slides."
    )
    parser.add_argument(
        "--slides",
        type=str,
        default=None,
        help="Path to presentation file (.pdf, .pptx, .md, .txt).",
    )
    parser.add_argument(
        "--provider",
        choices=["openai", "gemini", "openai-compat"],
        default=os.getenv("LLM_PROVIDER", "openai"),
        help="LLM backend provider.",
    )
    parser.add_argument(
        "--model",
        type=str,
        default=None,
        help="Override default model name.",
    )
    parser.add_argument(
        "--stt",
        choices=["api", "local", "off"],
        default="api",
        help="Speech-to-text mode: OpenAI Whisper API, local faster-whisper, or off.",
    )
    parser.add_argument(
        "--device",
        type=int,
        default=None,
        help="Audio input device index (e.g., BlackHole for Google Meet).",
    )
    parser.add_argument(
        "--lang",
        type=str,
        default="zh",
        help="Transcription language code (e.g., zh, en, auto).",
    )
    parser.add_argument(
        "--list-devices",
        action="store_true",
        help="List available audio input devices and exit.",
    )
    return parser.parse_args()


def main() -> None:
    load_dotenv()
    args = parse_args()

    if args.list_devices:
        for idx, name in list_input_devices():
            print(f"[{idx}] {name}")
        return

    client = LLMClient(provider=args.provider, model=args.model)
    app = OverlayApp(
        llm_client=client,
        slides_path=args.slides,
        stt_mode=args.stt,
        device_index=args.device,
        language=args.lang,
    )
    app.run()


if __name__ == "__main__":
    main()
