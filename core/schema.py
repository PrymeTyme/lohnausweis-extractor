from __future__ import annotations

import re
from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator


def parse_ch_int(value: object) -> Optional[int]:
    """Wandelt Schweizer Ganzzahlen (z. B. "171'350" oder "150 000") in int um."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return int(round(value))
    text = str(value).strip()
    if not text or text in {"-", "—", "n/a", "N/A"}:
        return None
    cleaned = re.sub(r"(?i)\bchf\b|['’`´\s\u00a0\u202f]", "", text)
    cleaned = re.sub(r"[.,]00$", "", cleaned)
    match = re.search(r"-?\d+", cleaned)
    return int(match.group(0)) if match else None


class LohnausweisDaten(BaseModel):
    # Kopf / Zeitraum / Person (Ziffern A, D, E, H)
    belegart: str = Field(default="Lohnausweis", description="Feld A: Lohnausweis oder Rentenbescheinigung")
    jahr: Optional[int] = Field(default=2025, description="Feld D: Jahr")
    von_datum: Optional[date] = Field(default=None, description="Feld E: von")
    bis_datum: Optional[date] = Field(default=None, description="Feld E: bis")
    anrede: Optional[str] = Field(default=None, description="Feld H: Herr/Frau")
    name_und_vorname: Optional[str] = Field(default=None, description="Feld H: Name, Vorname")
    strasse: Optional[str] = Field(default=None, description="Feld H: Strasse und Nr.")
    plz_ort: Optional[str] = Field(default=None, description="Feld H: PLZ und Ort")
    land: Optional[str] = Field(default=None, description="Feld H: Land")

    # Lohnbestandteile & Abzüge in CHF (Ziffern 1–11)
    ziffer_1_lohn: int = Field(default=0, description="Ziffer 1: Lohn")
    ziffer_2_1_verpflegung_unterkunft: int = Field(default=0, description="Ziffer 2.1: Verpflegung, Unterkunft")
    ziffer_2_2_privatanteil_fahrzeug: int = Field(default=0, description="Ziffer 2.2: Privatanteil Geschäftsfahrzeug")
    ziffer_2_3_andere_art: Optional[str] = Field(default=None, description="Ziffer 2.3: Art")
    ziffer_2_3_andere_betrag: int = Field(default=0, description="Ziffer 2.3: Betrag")
    ziffer_3_unregelmaessig_art: Optional[str] = Field(default=None, description="Ziffer 3: Art (z. B. Bonuszahlungen)")
    ziffer_3_unregelmaessig_betrag: int = Field(default=0, description="Ziffer 3: Betrag")
    ziffer_8_bruttolohn: Optional[int] = Field(default=None, description="Ziffer 8: Bruttolohn total")
    ziffer_9_ahv_iv_eo_alv_nbuv: Optional[int] = Field(default=None, description="Ziffer 9: AHV/IV/EO/ALV/NBUV")
    ziffer_10_1_berufliche_vorsorge_ord: Optional[int] = Field(default=None, description="Ziffer 10.1: 2. Säule ordentliche Beiträge")
    ziffer_10_2_berufliche_vorsorge_einkauf: Optional[int] = Field(default=None, description="Ziffer 10.2: 2. Säule Einkauf")
    ziffer_11_nettolohn: Optional[int] = Field(default=None, description="Ziffer 11: Nettolohn")

    # Quellensteuer & Spesen (Ziffern 12 / 13.2)
    ziffer_12_quellensteuer: Optional[int] = Field(
        default=None, description="Ziffer 12: Quellensteuerabzug (falls vorhanden)"
    )
    ziffer_13_2_pauschalspesen: Optional[int] = Field(
        default=None, description="Ziffer 13.2: Pauschalspesen (falls vorhanden)"
    )

    # Arbeitgeber / Firma unten am Lohnausweis (nur Anzeige, nicht im Excel-Export)
    arbeitgeber_firma: Optional[str] = Field(
        default=None, description="Arbeitgeber: Firmenname unten am Lohnausweis"
    )
    arbeitgeber_strasse: Optional[str] = Field(
        default=None, description="Arbeitgeber: Strasse und Nr. unten am Lohnausweis"
    )
    arbeitgeber_plz_ort: Optional[str] = Field(
        default=None, description="Arbeitgeber: PLZ und Ort unten am Lohnausweis"
    )

    @field_validator(
        "jahr",
        "ziffer_1_lohn",
        "ziffer_2_1_verpflegung_unterkunft",
        "ziffer_2_2_privatanteil_fahrzeug",
        "ziffer_2_3_andere_betrag",
        "ziffer_3_unregelmaessig_betrag",
        "ziffer_8_bruttolohn",
        "ziffer_9_ahv_iv_eo_alv_nbuv",
        "ziffer_10_1_berufliche_vorsorge_ord",
        "ziffer_10_2_berufliche_vorsorge_einkauf",
        "ziffer_11_nettolohn",
        "ziffer_12_quellensteuer",
        "ziffer_13_2_pauschalspesen",
        mode="before",
    )
    @classmethod
    def _coerce_ints(cls, v: object) -> object:
        if v is None or isinstance(v, date):
            return v
        parsed = parse_ch_int(v)
        return parsed if parsed is not None else v

    @field_validator("von_datum", "bis_datum", mode="before")
    @classmethod
    def _coerce_dates(cls, v: object) -> object:
        if v is None or isinstance(v, date):
            return v
        if isinstance(v, str):
            text = v.strip()
            if not text or text in {"-", "—", "n/a", "N/A", "null", "None"}:
                return None
            for fmt in ("%d.%m.%Y", "%d/%m/%Y", "%Y-%m-%d", "%d.%m.%y"):
                try:
                    return datetime.strptime(text, fmt).date()
                except ValueError:
                    continue
        return None

    @field_validator(
        "strasse",
        "plz_ort",
        "land",
        "arbeitgeber_firma",
        "arbeitgeber_strasse",
        "arbeitgeber_plz_ort",
        "ziffer_2_3_andere_art",
        "ziffer_3_unregelmaessig_art",
        mode="after",
    )
    @classmethod
    def _clean_ocr_text(cls, v: Optional[str]) -> Optional[str]:
        if not v:
            return v
        cleaned = re.sub(r"([A-Za-zÄÖÜäöüß]+stra)[Bb]e\b", r"\1ße", v)
        cleaned = re.sub(r"\b([Ss]tra)be\b", r"\1ße", cleaned)
        cleaned = re.sub(r"(?i)\boesterreich\b|\bosterreich\b", "Österreich", cleaned)
        cleaned = re.sub(r"(?i)\bzurich\b", "Zürich", cleaned)
        return cleaned.strip()

    def berechnetes_brutto(self) -> int:
        return (
            self.ziffer_1_lohn
            + self.ziffer_2_1_verpflegung_unterkunft
            + self.ziffer_2_2_privatanteil_fahrzeug
            + self.ziffer_2_3_andere_betrag
            + self.ziffer_3_unregelmaessig_betrag
        )

    def berechnetes_netto(self) -> Optional[int]:
        brutto = self.ziffer_8_bruttolohn if self.ziffer_8_bruttolohn is not None else self.berechnetes_brutto()
        if self.ziffer_9_ahv_iv_eo_alv_nbuv is None and self.ziffer_10_1_berufliche_vorsorge_ord is None:
            return None
        z9 = self.ziffer_9_ahv_iv_eo_alv_nbuv or 0
        z10_1 = self.ziffer_10_1_berufliche_vorsorge_ord or 0
        z10_2 = self.ziffer_10_2_berufliche_vorsorge_einkauf or 0
        return brutto - z9 - z10_1 - z10_2

    def plausibilitaets_check(self) -> tuple[Literal["OK", "WARNUNG", "FEHLER"], list[str]]:
        meldungen: list[str] = []
        status: Literal["OK", "WARNUNG", "FEHLER"] = "OK"

        soll_brutto = self.berechnetes_brutto()
        if self.ziffer_8_bruttolohn is not None:
            diff_brutto = self.ziffer_8_bruttolohn - soll_brutto
            if diff_brutto != 0:
                status = "FEHLER"
                meldungen.append(
                    f"Brutto-Abweichung (Ziffer 8): erkannt {self.ziffer_8_bruttolohn:,} vs. Summe Ziffern 1–3 {soll_brutto:,} (Diff: {diff_brutto:+,} CHF)".replace(",", "'")
                )
            else:
                meldungen.append(f"Brutto-Summe stimmt exakt ({soll_brutto:,} CHF).".replace(",", "'"))
        else:
            status = "WARNUNG"
            meldungen.append("Ziffer 8 (Bruttolohn total) wurde nicht ausgelesen.")

        soll_netto = self.berechnetes_netto()
        if soll_netto is not None and self.ziffer_11_nettolohn is not None:
            diff_netto = self.ziffer_11_nettolohn - soll_netto
            if diff_netto != 0:
                status = "FEHLER"
                meldungen.append(
                    f"Netto-Abweichung (Ziffer 11): erkannt {self.ziffer_11_nettolohn:,} vs. gerechnet {soll_netto:,} (Diff: {diff_netto:+,} CHF)".replace(",", "'")
                )
            else:
                meldungen.append(f"Nettolohn stimmt exakt ({soll_netto:,} CHF).".replace(",", "'"))

        return status, meldungen