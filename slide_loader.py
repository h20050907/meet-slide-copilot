"""Extract slide text with page numbers from PDF, PPTX, Markdown, or TXT files."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import List


@dataclass
class SlidePage:
    number: int
    text: str


def load_slides(path: str | Path) -> List[SlidePage]:
    """Load presentation content from a supported file path."""
    file_path = Path(path).expanduser().resolve()
    if not file_path.exists():
        raise FileNotFoundError(f"Slide file not found: {file_path}")

    suffix = file_path.suffix.lower()
    if suffix == ".pdf":
        return _load_pdf(file_path)
    if suffix == ".pptx":
        return _load_pptx(file_path)
    if suffix in {".md", ".txt"}:
        return _load_text(file_path)

    raise ValueError(
        f"Unsupported slide format '{suffix}'. Supported: .pdf, .pptx, .md, .txt"
    )


def _load_pdf(file_path: Path) -> List[SlidePage]:
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise ImportError(
            "pypdf is required for PDF files. Install with: pip install pypdf"
        ) from exc

    reader = PdfReader(str(file_path))
    pages: List[SlidePage] = []
    for idx, page in enumerate(reader.pages, start=1):
        text = (page.extract_text() or "").strip()
        if text:
            pages.append(SlidePage(number=idx, text=text))
    return pages


def _load_pptx(file_path: Path) -> List[SlidePage]:
    try:
        from pptx import Presentation
    except ImportError as exc:
        raise ImportError(
            "python-pptx is required for PPTX files. "
            "Install with: pip install python-pptx"
        ) from exc

    prs = Presentation(str(file_path))
    pages: List[SlidePage] = []
    for idx, slide in enumerate(prs.slides, start=1):
        chunks: List[str] = []
        for shape in slide.shapes:
            if shape.has_text_frame:
                txt = shape.text_frame.text.strip()
                if txt:
                    chunks.append(txt)
            if shape.has_table:
                for row in shape.table.rows:
                    row_text = " | ".join(
                        cell.text.strip() for cell in row.cells if cell.text.strip()
                    )
                    if row_text:
                        chunks.append(row_text)
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame:
            notes = slide.notes_slide.notes_text_frame.text.strip()
            if notes:
                chunks.append(f"[Speaker Notes] {notes}")
        joined = "\n".join(chunks).strip()
        if joined:
            pages.append(SlidePage(number=idx, text=joined))
    return pages


def _load_text(file_path: Path) -> List[SlidePage]:
    raw = file_path.read_text(encoding="utf-8", errors="replace").strip()
    if not raw:
        return []
    # Split on markdown slide separators if present
    if "\n---\n" in raw:
        parts = [p.strip() for p in raw.split("\n---\n") if p.strip()]
    else:
        parts = [raw]
    return [SlidePage(number=idx, text=part) for idx, part in enumerate(parts, start=1)]


def format_slides_context(pages: List[SlidePage], max_chars: int = 24000) -> str:
    """Format extracted slides into a compact prompt context string."""
    if not pages:
        return "(No slide content loaded.)"

    blocks: List[str] = []
    total = 0
    for page in pages:
        block = f"[Slide {page.number}]\n{page.text}"
        if total + len(block) > max_chars:
            remaining = max_chars - total
            if remaining > 120:
                blocks.append(block[:remaining] + "\n... (truncated)")
            break
        blocks.append(block)
        total += len(block) + 2
    return "\n\n".join(blocks)
