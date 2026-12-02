from __future__ import annotations

from pathlib import Path

import numpy as np

from core.pdf_processor import get_ocr_engine, pdf_bytes_to_images


def inspect_pdf_blocks(pdf_path: Path, dpi: int = 300) -> None:
    pdf_bytes = pdf_path.read_bytes()
    images = pdf_bytes_to_images(pdf_bytes, dpi=dpi)
    ocr = get_ocr_engine()

    for page_idx, img in enumerate(images, start=1):
        width, height = img.size
        np_img = np.array(img)
        result, _ = ocr(np_img)

        print(f"=== SEITE {page_idx} ({width}x{height} px) ===")
        if not result:
            print("Keine OCR-Treffer.")
            continue

        blocks: list[tuple[int, int, int, int, str, float]] = []
        for item in result:
            boxes, text, conf = item[0], str(item[1]).strip(), float(item[2])
            if not text:
                continue
            xs = [pt[0] for pt in boxes]
            ys = [pt[1] for pt in boxes]
            x_min = int(round(min(xs)))
            x_max = int(round(max(xs)))
            y_min = int(round(min(ys)))
            y_max = int(round(max(ys)))
            blocks.append((y_min, x_min, x_max, y_max, text, conf))

        # Nach Y (oben nach unten) und dann X (links nach rechts) sortieren
        blocks.sort(key=lambda b: (b[0], b[1]))

        for idx, (y_min, x_min, x_max, y_max, text, conf) in enumerate(blocks, start=1):
            print(
                f"{idx:03d} | x=[{x_min:4d}..{x_max:4d}] y=[{y_min:4d}..{y_max:4d}] "
                f"| conf={conf:.2f} | {text}"
            )


if __name__ == "__main__":
    sample = Path("sample_data/lohnausweis/Scan_Lohnzettel.pdf")
    if not sample.exists():
        print(f"Testdatei nicht gefunden: {sample}")
    else:
        inspect_pdf_blocks(sample, dpi=300)