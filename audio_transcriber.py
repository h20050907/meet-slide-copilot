"""Audio capture with simple energy-based VAD and Whisper transcription."""

from __future__ import annotations

import io
import json
import os
import threading
import time
import uuid
import wave
from typing import Callable, List, Optional, Tuple
from urllib import error, request


def list_input_devices() -> List[Tuple[int, str]]:
    """Return available audio input devices as (index, name)."""
    try:
        import sounddevice as sd
    except ImportError as exc:
        raise ImportError(
            "sounddevice is required for audio capture. "
            "Install with: pip install sounddevice numpy"
        ) from exc

    devices = []
    for idx, info in enumerate(sd.query_devices()):
        if info.get("max_input_channels", 0) > 0:
            devices.append((idx, str(info.get("name", f"Device {idx}"))))
    return devices


def find_default_loopback_device() -> Optional[int]:
    """Best-effort detection for macOS virtual loopback devices like BlackHole."""
    try:
        for idx, name in list_input_devices():
            lowered = name.lower()
            if "blackhole" in lowered or "loopback" in lowered or "soundflower" in lowered:
                return idx
    except ImportError:
        return None
    return None


def pcm16_to_wav_bytes(pcm_bytes: bytes, sample_rate: int = 16000) -> bytes:
    """Wrap raw mono 16-bit PCM bytes into a valid WAV buffer."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


def transcribe_openai_whisper(
    wav_bytes: bytes,
    api_key: Optional[str] = None,
    language: Optional[str] = "zh",
    model: str = "whisper-1",
    timeout: int = 25,
) -> str:
    """Send WAV audio bytes to OpenAI's audio transcription endpoint."""
    key = api_key or os.getenv("OPENAI_API_KEY", "")
    if not key:
        raise RuntimeError("OPENAI_API_KEY is required for Whisper API transcription.")

    boundary = f"----MeetSlideCopilot{uuid.uuid4().hex}"
    parts: List[bytes] = []

    def add_field(name: str, value: str) -> None:
        parts.append(
            (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="{name}"\r\n\r\n'
                f"{value}\r\n"
            ).encode("utf-8")
        )

    add_field("model", model)
    if language and language != "auto":
        add_field("language", language)

    parts.append(
        (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="utterance.wav"\r\n'
            f"Content-Type: audio/wav\r\n\r\n"
        ).encode("utf-8")
        + wav_bytes
        + b"\r\n"
    )
    parts.append(f"--{boundary}--\r\n".encode("utf-8"))
    body = b"".join(parts)

    base_url = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    req = request.Request(
        url=f"{base_url}/audio/transcriptions",
        data=body,
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        },
        method="POST",
    )
    try:
        with request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8", errors="replace"))
            return str(payload.get("text", "")).strip()
    except error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Whisper API error ({exc.code}): {detail}") from exc


class LocalWhisperTranscriber:
    """Optional offline transcriber backed by faster-whisper."""

    def __init__(self, model_size: str = "base", language: Optional[str] = "zh") -> None:
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise ImportError(
                "faster-whisper is not installed. "
                "Install with: pip install faster-whisper"
            ) from exc

        self.language = None if language == "auto" else language
        self.model = WhisperModel(model_size, device="auto", compute_type="int8")

    def transcribe(self, wav_bytes: bytes) -> str:
        segments, _ = self.model.transcribe(
            io.BytesIO(wav_bytes),
            language=self.language,
            vad_filter=True,
        )
        return " ".join(seg.text.strip() for seg in segments).strip()


class AudioListener:
    """Continuously listens to an input device and emits finalized speech transcripts."""

    def __init__(
        self,
        on_transcript: Callable[[str], None],
        on_status: Callable[[str], None],
        stt_mode: str = "api",
        device_index: Optional[int] = None,
        language: str = "zh",
        sample_rate: int = 16000,
        energy_threshold: float = 0.015,
        silence_seconds: float = 1.6,
        min_speech_seconds: float = 0.8,
        max_utterance_seconds: float = 25.0,
    ) -> None:
        self.on_transcript = on_transcript
        self.on_status = on_status
        self.stt_mode = stt_mode
        self.device_index = device_index
        self.language = language
        self.sample_rate = sample_rate
        self.energy_threshold = energy_threshold
        self.silence_seconds = silence_seconds
        self.min_speech_seconds = min_speech_seconds
        self.max_utterance_seconds = max_utterance_seconds

        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._local_whisper: Optional[LocalWhisperTranscriber] = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()

    def _transcribe(self, wav_bytes: bytes) -> str:
        if self.stt_mode == "local":
            if self._local_whisper is None:
                self.on_status("Loading local Whisper model...")
                self._local_whisper = LocalWhisperTranscriber(language=self.language)
            return self._local_whisper.transcribe(wav_bytes)
        return transcribe_openai_whisper(wav_bytes, language=self.language)

    def _run(self) -> None:
        try:
            import numpy as np
            import sounddevice as sd
        except ImportError:
            self.on_status("Missing audio deps: pip install sounddevice numpy")
            return

        if self.device_index is None:
            detected = find_default_loopback_device()
            if detected is not None:
                self.device_index = detected

        chunk_duration = 0.2
        blocksize = int(self.sample_rate * chunk_duration)
        buffer: List[bytes] = []
        speaking = False
        speech_started_at = 0.0
        last_voice_at = 0.0

        self.on_status(
            f"Listening (device={self.device_index if self.device_index is not None else 'default'})..."
        )

        try:
            with sd.InputStream(
                samplerate=self.sample_rate,
                channels=1,
                dtype="int16",
                blocksize=blocksize,
                device=self.device_index,
            ) as stream:
                while not self._stop_event.is_set():
                    data, _ = stream.read(blocksize)
                    samples = data[:, 0].astype(np.float32) / 32768.0
                    rms = float(np.sqrt(np.mean(samples * samples)))
                    now = time.monotonic()

                    if rms >= self.energy_threshold:
                        if not speaking:
                            speaking = True
                            speech_started_at = now
                            buffer = []
                            self.on_status("Hearing question...")
                        last_voice_at = now
                        buffer.append(data.tobytes())
                    elif speaking:
                        buffer.append(data.tobytes())
                        silence_elapsed = now - last_voice_at
                        total_elapsed = now - speech_started_at
                        if (
                            silence_elapsed >= self.silence_seconds
                            or total_elapsed >= self.max_utterance_seconds
                        ):
                            speaking = False
                            if total_elapsed >= self.min_speech_seconds:
                                pcm = b"".join(buffer)
                                buffer = []
                                self._process_pcm(pcm)
                            else:
                                buffer = []
                                self.on_status("Listening...")
        except Exception as exc:
            self.on_status(f"Audio error: {exc}")

    def _process_pcm(self, pcm: bytes) -> None:
        self.on_status("Transcribing...")
        try:
            wav_bytes = pcm16_to_wav_bytes(pcm, sample_rate=self.sample_rate)
            text = self._transcribe(wav_bytes)
            if text:
                self.on_transcript(text)
            else:
                self.on_status("Listening...")
        except Exception as exc:
            self.on_status(f"STT error: {exc}")
