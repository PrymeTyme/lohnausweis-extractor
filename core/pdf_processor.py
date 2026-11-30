from __future__ import annotations

import io
from pathlib import Path
from typing import Union

import fitz  # pymupdf
import numpy as np
from PIL import Image
from rapidocr_onnxruntime import RapidOCR

_ocr_engine: RapidOCR | None = None


def get_ocr_engine() -> RapidOCR:
    """Lädt RapidOCR einmalig pro Prozess (lokal, ohne Internet)."""
    global _ocr_engine
    if _ocr_engine is None:
        _ocr_engine = RapidOCR()
    return _ocr_engine


def pdf_bytes_to_images(pdf_bytes: bytes, dpi: int = 300) -> list[Image.Image]:
    """Wandelt alle Seiten eines PDF-Scans in RGB-PIL-Bilder um."""
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    zoom = dpi / 72.0
    matrix = fitz.Matrix(zoom, zoom)
    images: list[Image.Image] = []

    try:
        for page in doc:
            pix = page.get_pixmap(matrix=matrix, alpha=False)
            img = Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGB")
            images.append(img)
    finally:
        doc.close()

    return images


def _sort_ocr_items(result: list) -> list[str]:
    """Sortiert OCR-Boxen grob zeilenweise (Y-Mitte) und von links nach rechts (X-Links)."""
    parsed: list[tuple[float, float, str]] = []
    for item in result:
        boxes, text, _conf = item[0], str(item[1]).strip(), item[2]
        if not text:
            continue
        xs = [pt[0] for pt in boxes]
        ys = [pt[1] for pt in boxes]
        x_min = min(xs)
        y_center = sum(ys) / len(ys)
        parsed.append((y_center, x_min, text))

    parsed.sort(key=lambda t: t[0])
    rows: list[list[tuple[float, float, str]]] = []
    for entry in parsed:
        if not rows or abs(entry[0] - rows[-1][0][0]) > 18.0:
            rows.append([entry])
        else:
            rows[-1].append(entry)

    sorted_lines: list[str] = []
    for row in rows:
        row.sort(key=lambda t: t[1])
        sorted_lines.append(" | ".join(e[2] for e in row))

    return sorted_lines


def extract_text_from_pdf(
    source: Union[bytes, str, Path],
    dpi: int = 300,
) -> tuple[str, list[Image.Image]]:
    """
    Extrahiert lokal Text per RapidOCR aus einem Scan-PDF und gibt
    (erkannter_text, seitenbilder) zurück.
    """
    if isinstance(source, (str, Path)):
        pdf_bytes = Path(source).read_bytes()
    else:
        pdf_bytes = source

    images = pdf_bytes_to_images(pdf_bytes, dpi=dpi)
    ocr = get_ocr_engine()

    all_pages_text: list[str] = []
    for idx, img in enumerate(images, start=1):
        np_img = np.array(img)
        result, _ = ocr(np_img)
        lines = _sort_ocr_items(result) if result else []
        page_block = f"--- SEITE {idx} ---\n" + "\n".join(lines)
        all_pages_text.append(page_block)

    return "\n\n".join(all_pages_text), images