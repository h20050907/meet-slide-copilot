# meet-slide-copilot

[繁體中文](#繁體中文) | [English](#english)

## 繁體中文

專為線上簡報（Google Meet、Zoom 等）打造的永遠置頂（Always-on-top）即時問答輔助視窗。會載入你的簡報檔案（`.pdf`、`.pptx`、`.md`、`.txt`），透過系統音訊迴路（loopback audio）或手動貼上接收聽眾提問，並根據簡報內容即時串流輸出精簡的條列式回答。

### 處理流程

```text
Loopback Audio (BlackHole) -> Energy VAD -> Whisper (API or faster-whisper)
                                                    |
                                                    v
Slides (.pdf/.pptx/.md/.txt) -> Prompt Context -> LLM Stream (OpenAI / Gemini / Ollama)
                                                    |
                                                    v
                                          Tkinter Topmost Overlay
```

### 安裝與設定

```bash
git clone https://github.com/h20050907/meet-slide-copilot.git
cd meet-slide-copilot
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

請在 `.env` 中設定至少一組金鑰：

- `OPENAI_API_KEY`（預設 LLM 為 `gpt-4o-mini`，並搭配 Whisper API 進行語音轉文字）
- `GEMINI_API_KEY`（搭配 `--provider gemini` 使用）
- 或使用 `--provider openai-compat` 並透過 `OPENAI_BASE_URL` 指向 Ollama / OpenRouter

### 執行方式

```bash
# 使用 OpenAI + Whisper API
python3 main.py --slides deck.pdf

# 使用 Gemini（僅手動貼上／搭配 Meet 即時字幕）
python3 main.py --slides deck.pptx --provider gemini --stt off

# 使用本機 Whisper（需先執行 `pip install faster-whisper`）
python3 main.py --slides deck.pdf --stt local --lang zh

# 使用本機 Ollama
python3 main.py --slides deck.pdf --provider openai-compat --model llama3.1 --stt off

# 查看音訊輸入裝置編號
python3 main.py --list-devices
```

### macOS Google Meet 音訊路由設定

若想擷取對方說話的聲音而非自己的麥克風：

1. 安裝 BlackHole 2ch（`brew install blackhole-2ch`）。
2. 開啟「音訊 MIDI 設定（Audio MIDI Setup）」→ 建立一個「多重輸出裝置（Multi-Output Device）」，同時勾選你的耳機／喇叭與 BlackHole 2ch。
3. 將該多重輸出裝置設為 macOS 的系統輸出裝置（或 Google Meet 的喇叭輸出）。
4. 執行 `python3 main.py --list-devices`，找到 BlackHole 2ch 的編號，並透過 `--device <index>` 指定（或交由程式自動偵測）。

### 注意事項

- 在 Google Meet 分享畫面時，請選擇分享「單一視窗或分頁」而非「整個螢幕」，否則聽眾會看到這個置頂輔助視窗。
- 使用 Whisper API 搭配 LLM 串流輸出時，端對端延遲通常為 2–5 秒，視靜音逾時設定（預設 1.6 秒）與網路狀況而定。
- 若不想設定音訊路由，可保持 `--stt off`，開啟 Google Meet 的即時字幕功能，再將問題直接貼入輸入框中。
- LLM API 呼叫不依賴任何第三方 SDK（僅使用 Python 標準函式庫 `urllib`）。

### 授權條款

MIT

---

## English

Always-on-top Q&A overlay for online presentations (Google Meet, Zoom, etc.). It loads your slides (`.pdf`, `.pptx`, `.md`, `.txt`), listens to incoming questions via loopback audio or manual paste, and streams short bullet-point answers grounded in your deck.

### Pipeline

```text
Loopback Audio (BlackHole) -> Energy VAD -> Whisper (API or faster-whisper)
                                                    |
                                                    v
Slides (.pdf/.pptx/.md/.txt) -> Prompt Context -> LLM Stream (OpenAI / Gemini / Ollama)
                                                    |
                                                    v
                                          Tkinter Topmost Overlay
```

### Setup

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

### Run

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

### macOS Google Meet Audio Routing

To capture the speaker's voice instead of your own mic:

1. Install BlackHole 2ch (`brew install blackhole-2ch`).
2. Open Audio MIDI Setup -> create a Multi-Output Device combining your headphones/speakers + BlackHole 2ch.
3. Set that Multi-Output Device as your macOS output (or Google Meet speaker).
4. Run `python3 main.py --list-devices`, find BlackHole 2ch, and pass `--device <index>` (or let it auto-detect).

### Notes

- Share a single window/tab in Google Meet, not your entire screen, or the overlay will be visible.
- End-to-end latency with Whisper API + LLM streaming is typically 2-5s depending on silence timeout (1.6s default) and network.
- If you don't want audio routing, leave `--stt off`, turn on Google Meet Live Captions, and paste into the input box.
- No SDK dependencies for LLM calls (stdlib `urllib`).

### License

MIT
