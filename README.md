# meet-slide-copilot

Always-on-top Q&A overlay for online presentations (Google Meet, Zoom, etc.).
It loads your slides (`.pdf`, `.pptx`, `.md`, `.txt`), listens to incoming questions via loopback audio or manual paste, and streams short bullet-point answers grounded in your deck.

## Pipeline

```
Loopback Audio (BlackHole) -> Energy VAD -> Whisper (API or faster-whisper)
                                                    |
                                                    v
Slides (.pdf/.pptx/.md/.txt) -> Prompt Context -> LLM Stream (OpenAI / Gemini / Ollama)
                                                    |
                                                    v
                                          Tkinter Topmost Overlay
```

## Setup

```bash
git clone https://github.com/h20050907/meet-slide-copilot.git
cd meet-slide-copilot
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Set at least one key in `.env`:
- `OPENAI_API_KEY` (default LLM `gpt-4o-mini` + Whisper API STT)
- `GEMINI_API_KEY` (use with `--provider gemini`)
- Or point `--provider openai-compat` at Ollama / OpenRouter via `OPENAI_BASE_URL`

## Run

```bash
# With OpenAI + Whisper API
python3 main.py --slides deck.pdf

# With Gemini (manual paste / Meet captions only)
python3 main.py --slides deck.pptx --provider gemini --stt off

# Local Whisper (requires `pip install faster-whisper`)
python3 main.py --slides deck.pdf --stt local --lang zh

# Local Ollama
python3 main.py --slides deck.pdf --provider openai-compat --model llama3.1 --stt off

# Check audio input device indices
python3 main.py --list-devices
```

## macOS Google Meet Audio Routing

To capture the speaker's voice instead of your own mic:

1. Install [BlackHole 2ch](https://existential.audio/blackhole/) (`brew install blackhole-2ch`).
2. Open **Audio MIDI Setup** -> create a **Multi-Output Device** combining your headphones/speakers + `BlackHole 2ch`.
3. Set that Multi-Output Device as your macOS output (or Google Meet speaker).
4. Run `python3 main.py --list-devices`, find `BlackHole 2ch`, and pass `--device <index>` (or let it auto-detect).

## Notes

- Share a **single window/tab** in Google Meet, not your entire screen, or the overlay will be visible.
- End-to-end latency with Whisper API + LLM streaming is typically 2-5s depending on silence timeout (`1.6s` default) and network.
- If you don't want audio routing, leave `--stt off`, turn on Google Meet Live Captions, and paste into the input box.
- No SDK dependencies for LLM calls (stdlib `urllib`).

## License

MIT
