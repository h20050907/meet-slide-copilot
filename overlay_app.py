"""Always-on-top tkinter overlay for real-time slide Q&A assistance."""

from __future__ import annotations

import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext
from typing import Dict, List, Optional

from audio_transcriber import AudioListener
from llm_client import LLMClient
from slide_loader import SlidePage, format_slides_context, load_slides


class OverlayApp:
    def __init__(
        self,
        llm_client: LLMClient,
        slides_path: Optional[str] = None,
        stt_mode: str = "api",
        device_index: Optional[int] = None,
        language: str = "zh",
    ) -> None:
        self.llm = llm_client
        self.stt_mode = stt_mode
        self.device_index = device_index
        self.language = language

        self.slides: List[SlidePage] = []
        self.slides_context = "(No slide content loaded.)"
        self.history: List[Dict[str, str]] = []
        self.events: "queue.Queue[tuple[str, str]]" = queue.Queue()
        self.listening = False
        self.topmost = True

        self.listener = AudioListener(
            on_transcript=lambda text: self.events.put(("transcript", text)),
            on_status=lambda msg: self.events.put(("status", msg)),
            stt_mode=self.stt_mode,
            device_index=self.device_index,
            language=self.language,
        )

        self.root = tk.Tk()
        self.root.title("Meet Slide Copilot (Share single window only!)")
        self.root.geometry("560x440+40+40")
        self.root.configure(bg="#14161a")
        self.root.attributes("-topmost", True)
        try:
            self.root.attributes("-alpha", 0.93)
        except tk.TclError:
            pass

        self._build_ui()
        if slides_path:
            self._load_slides_file(slides_path)

        self.root.after(80, self._poll_events)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self) -> None:
        # Top control bar
        bar = tk.Frame(self.root, bg="#1d2026", padx=8, pady=6)
        bar.pack(fill=tk.X)

        btn_style = {
            "bg": "#2b303a",
            "fg": "#e6e8ec",
            "activebackground": "#3b4250",
            "activeforeground": "#ffffff",
            "relief": tk.FLAT,
            "padx": 8,
            "pady": 3,
        }

        tk.Button(bar, text="Load Slides", command=self._choose_slides, **btn_style).pack(
            side=tk.LEFT, padx=(0, 6)
        )
        self.listen_btn = tk.Button(
            bar, text="Start Listen", command=self._toggle_listen, **btn_style
        )
        self.listen_btn.pack(side=tk.LEFT, padx=(0, 6))

        tk.Button(bar, text="Clear", command=self._clear_history, **btn_style).pack(
            side=tk.LEFT, padx=(0, 6)
        )
        self.pin_btn = tk.Button(
            bar, text="Pinned: ON", command=self._toggle_topmost, **btn_style
        )
        self.pin_btn.pack(side=tk.RIGHT)

        # Status & slide indicator
        info_row = tk.Frame(self.root, bg="#14161a", padx=10, pady=4)
        info_row.pack(fill=tk.X)

        self.slide_var = tk.StringVar(value="Slides: none loaded")
        self.status_var = tk.StringVar(
            value=f"Ready ({self.llm.provider} / {self.llm.model})"
        )
        tk.Label(
            info_row,
            textvariable=self.slide_var,
            bg="#14161a",
            fg="#8ab4f8",
            font=("Helvetica", 10),
        ).pack(side=tk.LEFT)
        tk.Label(
            info_row,
            textvariable=self.status_var,
            bg="#14161a",
            fg="#9aa0a6",
            font=("Helvetica", 10),
        ).pack(side=tk.RIGHT)

        # Detected / asked question
        self.question_var = tk.StringVar(value="Question: (waiting...)")
        tk.Label(
            self.root,
            textvariable=self.question_var,
            bg="#1a1d24",
            fg="#fbbc04",
            anchor="w",
            justify=tk.LEFT,
            wraplength=530,
            padx=10,
            pady=6,
            font=("Helvetica", 11, "bold"),
        ).pack(fill=tk.X, padx=8, pady=(2, 6))

        # Answer display
        self.answer_box = scrolledtext.ScrolledText(
            self.root,
            wrap=tk.WORD,
            bg="#0f1115",
            fg="#f1f3f4",
            insertbackground="#f1f3f4",
            font=("Helvetica", 14),
            relief=tk.FLAT,
            padx=12,
            pady=10,
        )
        self.answer_box.pack(fill=tk.BOTH, expand=True, padx=8, pady=(0, 6))
        self.answer_box.insert(
            tk.END,
            "Tip: Share only a single window/tab in Google Meet — never the full screen.\n"
            "Paste a question or Meet Live Caption below, or click 'Start Listen'.\n",
        )
        self.answer_box.configure(state=tk.DISABLED)

        # Manual input row
        input_row = tk.Frame(self.root, bg="#14161a", padx=8, pady=8)
        input_row.pack(fill=tk.X)

        self.entry = tk.Entry(
            input_row,
            bg="#20242c",
            fg="#f1f3f4",
            insertbackground="#f1f3f4",
            relief=tk.FLAT,
            font=("Helvetica", 12),
        )
        self.entry.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=5, padx=(0, 6))
        self.entry.bind("<Return>", lambda _evt: self._submit_manual())

        tk.Button(
            input_row,
            text="Ask",
            command=self._submit_manual,
            bg="#3b82f6",
            fg="#ffffff",
            activebackground="#2563eb",
            activeforeground="#ffffff",
            relief=tk.FLAT,
            padx=12,
            pady=4,
        ).pack(side=tk.RIGHT)

    def _choose_slides(self) -> None:
        path = filedialog.askopenfilename(
            title="Select Presentation Slides",
            filetypes=[
                ("Slides & Docs", "*.pdf *.pptx *.md *.txt"),
                ("All Files", "*.*"),
            ],
        )
        if path:
            self._load_slides_file(path)

    def _load_slides_file(self, path: str) -> None:
        try:
            pages = load_slides(path)
            self.slides = pages
            self.slides_context = format_slides_context(pages)
            name = Path(path).name
            self.slide_var.set(f"Slides: {name} ({len(pages)} pages)")
            self.status_var.set("Slides loaded")
        except Exception as exc:
            messagebox.showerror("Failed to load slides", str(exc))

    def _toggle_listen(self) -> None:
        if self.stt_mode == "off":
            self.status_var.set("STT disabled (--stt off)")
            return
        if not self.listening:
            self.listening = True
            self.listen_btn.configure(text="Stop Listen", bg="#991b1b")
            self.listener.start()
        else:
            self.listening = False
            self.listen_btn.configure(text="Start Listen", bg="#2b303a")
            self.listener.stop()
            self.status_var.set("Paused")

    def _toggle_topmost(self) -> None:
        self.topmost = not self.topmost
        self.root.attributes("-topmost", self.topmost)
        self.pin_btn.configure(text=f"Pinned: {'ON' if self.topmost else 'OFF'}")

    def _clear_history(self) -> None:
        self.history.clear()
        self.question_var.set("Question: (cleared)")
        self._set_answer_text("")
        self.status_var.set("History cleared")

    def _submit_manual(self) -> None:
        text = self.entry.get().strip()
        if not text:
            return
        self.entry.delete(0, tk.END)
        self._handle_question(text)

    def _handle_question(self, question: str) -> None:
        self.question_var.set(f"Question: {question}")
        self._set_answer_text("")
        self.status_var.set("Thinking...")

        def worker() -> None:
            collected: List[str] = []
            try:
                for chunk in self.llm.stream_answer(
                    question=question,
                    slides_context=self.slides_context,
                    history=list(self.history),
                ):
                    collected.append(chunk)
                    self.events.put(("chunk", chunk))
                full_answer = "".join(collected).strip()
                if full_answer:
                    self.history.append({"role": "user", "content": question})
                    self.history.append({"role": "assistant", "content": full_answer})
                self.events.put(("status", "Ready" if not self.listening else "Listening..."))
            except Exception as exc:
                self.events.put(("chunk", f"\n[Error] {exc}"))
                self.events.put(("status", "Error"))

        threading.Thread(target=worker, daemon=True).start()

    def _set_answer_text(self, text: str) -> None:
        self.answer_box.configure(state=tk.NORMAL)
        self.answer_box.delete("1.0", tk.END)
        if text:
            self.answer_box.insert(tk.END, text)
        self.answer_box.configure(state=tk.DISABLED)

    def _append_answer_text(self, chunk: str) -> None:
        self.answer_box.configure(state=tk.NORMAL)
        self.answer_box.insert(tk.END, chunk)
        self.answer_box.see(tk.END)
        self.answer_box.configure(state=tk.DISABLED)

    def _poll_events(self) -> None:
        try:
            while True:
                kind, payload = self.events.get_nowait()
                if kind == "status":
                    self.status_var.set(payload)
                elif kind == "transcript":
                    self._handle_question(payload)
                elif kind == "chunk":
                    self._append_answer_text(payload)
        except queue.Empty:
            pass
        self.root.after(80, self._poll_events)

    def _on_close(self) -> None:
        self.listener.stop()
        self.root.destroy()

    def run(self) -> None:
        self.root.mainloop()
