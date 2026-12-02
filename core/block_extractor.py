from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Optional, Union

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import numpy as np

from core.pdf_processor import get_ocr_engine, pdf_bytes_to_images
from core.schema import LohnausweisDaten

DATE_PATTERN = re.compile(r"(\d{2}\.\d{2}\.\d{4})")
PLZ_ORT_PATTERN = re.compile(r"\b([1-9]\d{3})\s+([A-Za-zÄÖÜäöüß\-\s]+)")
AMOUNT_BLOCK_PATTERN = re.compile(r"^\s*\d{1,3}(?:['’`´\s\u00a0\u202f]\d{3})*\s*$|^\s*\d{3,}\s*$")


@dataclass(frozen=True)
class OcrBlock:
    x_min: int
    x_max: int
    y_min: int
    y_max: int
    text: str
    conf: float

    @property
    def y_center(self) -> float:
        return (self.y_min + self.y_max) / 2.0


def extract_blocks_from_pdf(pdf_source: Union[bytes, str, Path], dpi: int = 300) -> list[list[OcrBlock]]:
    """Extrahiert OCR-Blöcke mit Pixel-Koordinaten je Seite."""
    pdf_bytes = Path(pdf_source).read_bytes() if isinstance(pdf_source, (str, Path)) else pdf_source
    images = pdf_bytes_to_images(pdf_bytes, dpi=dpi)
    ocr = get_ocr_engine()

    pages: list[list[OcrBlock]] = []
    for img in images:
        result, _ = ocr(np.array(img))
        page_blocks: list[OcrBlock] = []
        if result:
            for item in result:
                boxes, text, conf = item[0], str(item[1]).strip(), float(item[2])
                if not text:
                    continue
                xs = [pt[0] for pt in boxes]
                ys = [pt[1] for pt in boxes]
                page_blocks.append(
                    OcrBlock(
                        x_min=int(round(min(xs))),
                        x_max=int(round(max(xs))),
                        y_min=int(round(min(ys))),
                        y_max=int(round(max(ys))),
                        text=text,
                        conf=conf,
                    )
                )
        page_blocks.sort(key=lambda b: (b.y_min, b.x_min))
        pages.append(page_blocks)

    return pages


def _parse_date(raw: str) -> Optional[date]:
    try:
        return datetime.strptime(raw.strip(), "%d.%m.%Y").date()
    except ValueError:
        return None


def extract_header_and_parties(blocks: list[OcrBlock]) -> dict[str, object]:
    """Schritt 2: Extrahiert Belegart, Jahr, Zeitraum, Person (Feld H) und Arbeitgeber."""
    data: dict[str, object] = {}

    # 1. Belegart (Feld A)
    has_lohnausweis = any("lohnausweis" in b.text.lower() for b in blocks if b.y_min < 300)
    has_rente = any("rentenbescheinigung" in b.text.lower() for b in blocks if b.y_min < 300)
    if has_rente and not has_lohnausweis:
        data["belegart"] = "Rentenbescheinigung"
    else:
        data["belegart"] = "Lohnausweis"

    # 2. Jahr & Zeitraum (oben links, y < 500)
    for b in blocks:
        if b.y_min > 520:
            continue
        dates = DATE_PATTERN.findall(b.text)
        if len(dates) >= 2 and "von_datum" not in data:
            d1, d2 = _parse_date(dates[0]), _parse_date(dates[1])
            if d1 and d2:
                data["von_datum"] = d1
                data["bis_datum"] = d2
                data["jahr"] = d1.year
        elif len(dates) == 1:
            dt = _parse_date(dates[0])
            if dt:
                if "von_datum" not in data:
                    data["von_datum"] = dt
                elif "bis_datum" not in data:
                    data["bis_datum"] = dt
                data.setdefault("jahr", dt.year)

        if "jahr" not in data and b.x_min < 500 and re.fullmatch(r"20\d{2}", b.text.strip()):
            data["jahr"] = int(b.text.strip())

    # 3. Person / Empfänger (Feld H: y zwischen ~550 und ~1050, x zwischen ~900 und ~1750)
    h_anchor = next((b for b in blocks if b.text.strip() == "H" and b.x_min < 350), None)
    y_h_min = h_anchor.y_min if h_anchor else 520
    y_h_max = 1080

    person_blocks = [
        b
        for b in blocks
        if y_h_min <= b.y_min <= y_h_max
        and 850 <= b.x_min <= 1800
        and not re.search(r"AHV-Nr|Geburtsdatum|Frankenbetrage|montants|importi", b.text, re.IGNORECASE)
    ]
    person_blocks.sort(key=lambda b: b.y_min)

    address_lines: list[str] = []
    for b in person_blocks:
        txt = b.text.strip()
        if re.fullmatch(r"(Herr|Frau)", txt, re.IGNORECASE):
            data["anrede"] = txt.capitalize()
        else:
            address_lines.append(txt)

    if address_lines:
        data["name_und_vorname"] = address_lines[0]
    if len(address_lines) >= 2:
        data["strasse"] = address_lines[1]
    for line in address_lines[2:]:
        m_plz = PLZ_ORT_PATTERN.search(line)
        if m_plz and "plz_ort" not in data:
            data["plz_ort"] = f"{m_plz.group(1)} {m_plz.group(2).strip()}"
        elif re.fullmatch(r"[A-ZÄÖÜ]{4,}", line):
            data["land"] = line

    # 4. Arbeitgeber (unten rechts: y > 2950, x > 1550)
    ag_blocks = [
        b
        for b in blocks
        if b.y_min > 2950
        and b.x_min > 1550
        and not re.search(r"bestatigt|complet|completo|employeur|datore|Form\.?\s*11", b.text, re.IGNORECASE)
    ]
    ag_blocks.sort(key=lambda b: b.y_min)

    if ag_blocks:
        data["arbeitgeber_firma"] = ag_blocks[0].text.strip()
    if len(ag_blocks) >= 2:
        data["arbeitgeber_strasse"] = ag_blocks[1].text.strip()
    for b in ag_blocks[2:]:
        m_plz = PLZ_ORT_PATTERN.search(b.text.strip())
        if m_plz:
            data["arbeitgeber_plz_ort"] = f"{m_plz.group(1)} {m_plz.group(2).strip()}"
            break

    return data


def _parse_amount_block(text: str) -> Optional[int]:
    cleaned = text.strip()
    if not AMOUNT_BLOCK_PATTERN.match(cleaned):
        return None
    digits_only = re.sub(r"['’`´\s\u00a0\u202f]", "", cleaned)
    return int(digits_only) if digits_only.isdigit() else None


def _closest_amount_for_y(
    amount_blocks: list[tuple[float, int]],
    target_y: float,
    max_dy: float = 45.0,
) -> Optional[int]:
    """Findet den rechts stehenden Betrag mit dem kleinsten vertikalen Abstand zu target_y."""
    best_val: Optional[int] = None
    best_dist = max_dy
    for y_val, amt in amount_blocks:
        dist = abs(y_val - target_y)
        if dist <= best_dist:
            best_dist = dist
            best_val = amt
    return best_val


def extract_amounts_and_items(blocks: list[OcrBlock]) -> dict[str, object]:
    """Schritt 3: Ordnet Beträge (rechts) und Textarten den Ziffern 1–13.2 zu."""
    data: dict[str, object] = {}

    # Alle reinen Betragsblöcke auf der rechten Seite sammeln (y_center, betrag)
    right_amounts: list[tuple[float, int]] = []
    for b in blocks:
        if b.x_min >= 2120:
            val = _parse_amount_block(b.text)
            if val is not None:
                right_amounts.append((b.y_center, val))

    # Ziffern-Anker suchen und passenden Betrag rechts zuordnen
    for b in blocks:
        txt = b.text.strip()
        yc = b.y_center

        if re.search(r"(?:^|\s)1\.\s*Lohn\b", txt):
            val = _closest_amount_for_y(right_amounts, yc + 40.0, max_dy=55.0)
            if val is not None:
                data["ziffer_1_lohn"] = val

        elif re.search(r"(?:^|[^\d])2\.1(?:\s|\b)", txt):
            val = _closest_amount_for_y(right_amounts, yc, max_dy=35.0)
            if val is not None:
                data["ziffer_2_1_verpflegung_unterkunft"] = val

        elif re.search(r"(?:^|[^\d])2\.2(?:\s|\b)", txt):
            val = _closest_amount_for_y(right_amounts, yc, max_dy=35.0)
            if val is not None:
                data["ziffer_2_2_privatanteil_fahrzeug"] = val

        elif re.search(r"(?:^|\s|\|)2\.3(?:\s|\b)", txt):
            val = _closest_amount_for_y(right_amounts, yc, max_dy=35.0)
            if val is not None:
                data["ziffer_2_3_andere_betrag"] = val
            art_blk = next(
                (
                    other
                    for other in blocks
                    if other is not b
                    and abs(other.y_center - yc) <= 40.0
                    and 950 <= other.x_min <= 1700
                    and not re.search(r"Art|Genre|Genere|Autres|Altre", other.text, re.IGNORECASE)
                ),
                None,
            )
            if art_blk:
                data["ziffer_2_3_andere_art"] = art_blk.text.strip()

        elif re.search(r"(?:^|\s)3\.\s*Unregel", txt, re.IGNORECASE):
            val = _closest_amount_for_y(right_amounts, yc + 55.0, max_dy=45.0)
            if val is not None:
                data["ziffer_3_unregelmaessig_betrag"] = val
            art_blk = next(
                (
                    other
                    for other in blocks
                    if other is not b
                    and 0 <= (other.y_center - yc) <= 85.0
                    and 250 <= other.x_min <= 900
                    and not re.search(r"Art|Genre|Genere|Prestations|Prestazioni", other.text, re.IGNORECASE)
                ),
                None,
            )
            if art_blk:
                data["ziffer_3_unregelmaessig_art"] = art_blk.text.strip()

        elif re.search(r"(?:^|\s)8\.\s*Bruttolohn\b", txt, re.IGNORECASE):
            val = _closest_amount_for_y(right_amounts, yc, max_dy=35.0)
            if val is not None:
                data["ziffer_8_bruttolohn"] = val

        elif re.search(r"(?:^|\s)9\.\s*Beitrage", txt, re.IGNORECASE):
            val = _closest_amount_for_y(right_amounts, yc, max_dy=35.0)
            if val is not None:
                data["ziffer_9_ahv_iv_eo_alv_nbuv"] = val

        elif re.search(r"(?:^|[^\d])10\.1(?:\s|\b)", txt):
            val = _closest_amount_for_y(right_amounts, yc, max_dy=35.0)
            if val is not None:
                data["ziffer_10_1_berufliche_vorsorge_ord"] = val

        elif re.search(r"(?:^|[^\d])10\.2(?:\s|\b)", txt):
            val = _closest_amount_for_y(right_amounts, yc, max_dy=35.0)
            if val is not None:
                data["ziffer_10_2_berufliche_vorsorge_einkauf"] = val

        elif re.search(r"(?:^|\s)11\.\s*Nettolohn\b", txt, re.IGNORECASE):
            val = _closest_amount_for_y(right_amounts, yc, max_dy=35.0)
            if val is not None:
                data["ziffer_11_nettolohn"] = val

        elif re.search(r"(?:^|\s)12\.\s*Quellensteuer", txt, re.IGNORECASE):
            val = _closest_amount_for_y(right_amounts, yc, max_dy=35.0)
            if val is not None:
                data["ziffer_12_quellensteuer"] = val

        elif re.search(r"(?:^|\s|\|)13\.2(?:\s|\b)", txt):
            val = _closest_amount_for_y(right_amounts, yc + 125.0, max_dy=55.0)
            if val is not None:
                data["ziffer_13_2_pauschalspesen"] = val

    return data


def extract_lohnausweis_from_blocks(blocks: list[OcrBlock]) -> LohnausweisDaten:
    """Führt Kopfdaten + Beträge/Ziffern aus OCR-Blöcken zusammen und validiert per Pydantic."""
    merged: dict[str, object] = {}
    merged.update(extract_header_and_parties(blocks))
    merged.update(extract_amounts_and_items(blocks))
    return LohnausweisDaten.model_validate(merged)


if __name__ == "__main__":
    sample = Path("sample_data/lohnausweis/Scan_Lohnzettel.pdf")
    pages = extract_blocks_from_pdf(sample, dpi=300)
    modell = extract_lohnausweis_from_blocks(pages[0])
    ampel, details = modell.plausibilitaets_check()

    for field, val in modell.model_dump().items():
        print(f"  {field:35s}: {val!r}")
    print("\nPlausibilität:", ampel, details)