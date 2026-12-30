import io
import tempfile
import unittest
import wave
from pathlib import Path

from audio_transcriber import pcm16_to_wav_bytes
from llm_client import LLMClient, build_system_prompt
from slide_loader import SlidePage, format_slides_context, load_slides


class TestSlideLoader(unittest.TestCase):
    def test_load_markdown_split_on_hr(self):
        with tempfile.TemporaryDirectory() as tmp:
            deck = Path(tmp) / "deck.md"
            deck.write_text("# Intro\nHello\n---\n# Results\n95% accuracy", encoding="utf-8")
            pages = load_slides(deck)
            self.assertEqual(len(pages), 2)
            self.assertEqual(pages[0].number, 1)
            self.assertIn("Intro", pages[0].text)
            self.assertEqual(pages[1].number, 2)
            self.assertIn("95%", pages[1].text)

    def test_format_slides_context_truncates(self):
        pages = [SlidePage(number=1, text="A" * 500), SlidePage(number=2, text="B" * 500)]
        ctx = format_slides_context(pages, max_chars=250)
        self.assertIn("[Slide 1]", ctx)
        self.assertIn("truncated", ctx)

    def test_unsupported_extension_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "deck.key"
            bad.write_text("dummy", encoding="utf-8")
            with self.assertRaises(ValueError):
                load_slides(bad)


class TestLLMAndAudio(unittest.TestCase):
    def test_build_system_prompt_includes_context(self):
        prompt = build_system_prompt("[Slide 3]\nLatency is 12ms.")
        self.assertIn("[Slide 3]", prompt)
        self.assertIn("Latency is 12ms.", prompt)

    def test_invalid_provider_raises(self):
        with self.assertRaises(ValueError):
            LLMClient(provider="unknown")

    def test_pcm16_to_wav_bytes_header(self):
        pcm = b"\x00\x00" * 1600
        wav_data = pcm16_to_wav_bytes(pcm, sample_rate=16000)
        with wave.open(io.BytesIO(wav_data), "rb") as wf:
            self.assertEqual(wf.getnchannels(), 1)
            self.assertEqual(wf.getsampwidth(), 2)
            self.assertEqual(wf.getframerate(), 16000)
            self.assertEqual(wf.getnframes(), 1600)


if __name__ == "__main__":
    unittest.main()
