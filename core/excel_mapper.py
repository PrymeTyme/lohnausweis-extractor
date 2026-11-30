from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from typing import Optional, Union

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill

from core.schema import LohnausweisDaten

CHF_FMT = '#,##0 "CHF"'
DATE_FMT = "DD.MM.YYYY"


def _to_excel_value(val: object) -> object:
    if isinstance(val, date) and not isinstance(val, datetime):
        return datetime(val.year, val.month, val.day)
    return val


def write_lohnausweis_to_excel(
    daten: LohnausweisDaten,
    output_path: Optional[Union[str, Path]] = None,
) -> Path:
    """Erstellt eine sauber formatierte Excel-Datei mit allen Feldern und Live-Formeln."""
    if output_path is None:
        jahr_part = daten.jahr or "2025"
        name_part = (daten.name_und_vorname or "Lohnausweis").strip().replace(" ", "_")
        out = Path(f"{name_part}_{jahr_part}_befuellt.xlsx")
    else:
        out = Path(output_path)

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Lohnausweis"

    title_font = Font(bold=True, size=13)
    section_font = Font(bold=True, color="FFFFFF")
    section_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    bold_font = Font(bold=True)

    ws["A1"] = "Schweizer Lohnausweis – Strukturierte Extraktion"
    ws["A1"].font = title_font
    row = 3

    def add_section(title: str, col2: str = "Wert", col3: str = "Hinweis / Differenz") -> None:
        nonlocal row
        for col, text in ((1, title), (2, col2), (3, col3)):
            cell = ws.cell(row=row, column=col, value=text)
            cell.font = section_font
            cell.fill = section_fill
        row += 1

    def add_row(
        label: str,
        value: object,
        note: object = None,
        num_fmt: Optional[str] = None,
        bold: bool = False,
    ) -> int:
        nonlocal row
        current = row
        c1 = ws.cell(row=current, column=1, value=label)
        c2 = ws.cell(row=current, column=2, value=_to_excel_value(value))
        c3 = ws.cell(row=current, column=3, value=note)
        if num_fmt:
            c2.number_format = num_fmt
        if bold:
            c1.font = bold_font
            c2.font = bold_font
        c2.alignment = Alignment(horizontal="right")
        row += 1
        return current

    # 1. Stammdaten & Zeitraum
    add_section("Stammdaten & Zeitraum (Felder A–H)")
    add_row("Belegart", daten.belegart)
    add_row("Jahr", daten.jahr)
    add_row("Von", daten.von_datum, num_fmt=DATE_FMT)
    add_row("Bis", daten.bis_datum, num_fmt=DATE_FMT)
    add_row("Anrede", daten.anrede)
    add_row("Name, Vorname", daten.name_und_vorname)
    add_row("Straße", daten.strasse)
    add_row("PLZ / Ort", daten.plz_ort)
    add_row("Land", daten.land)
    row += 1

    # 2. Arbeitgeber
    add_section("Arbeitgeber (unten am Beleg)")
    add_row("Firma", daten.arbeitgeber_firma)
    add_row("Firmenstraße", daten.arbeitgeber_strasse)
    add_row("Firmen-PLZ / Ort", daten.arbeitgeber_plz_ort)
    row += 1

    # 3. Lohnbestandteile & Abzüge (mit echten Excel-Formeln)
    add_section("Lohnbestandteile & Abzüge (Ziffern 1–11)", col2="Betrag (CHF)", col3="Art / Differenz")
    r_z1 = add_row("1. Lohn", daten.ziffer_1_lohn, num_fmt=CHF_FMT)
    add_row("2.1 Verpflegung / Unterkunft", daten.ziffer_2_1_verpflegung_unterkunft, num_fmt=CHF_FMT)
    add_row("2.2 Privatanteil Fahrzeug", daten.ziffer_2_2_privatanteil_fahrzeug, num_fmt=CHF_FMT)
    add_row(
        "2.3 Andere Gehaltsnebenleistungen",
        daten.ziffer_2_3_andere_betrag,
        daten.ziffer_2_3_andere_art,
        num_fmt=CHF_FMT,
    )
    r_z3 = add_row(
        "3. Unregelmäßige Leistungen",
        daten.ziffer_3_unregelmaessig_betrag,
        daten.ziffer_3_unregelmaessig_art,
        num_fmt=CHF_FMT,
    )
    r_brutto_calc = add_row(
        "8. Bruttolohn total (berechnet)",
        f"=SUM(B{r_z1}:B{r_z3})",
        "Excel-Formel (Summe Ziffern 1–3)",
        num_fmt=CHF_FMT,
        bold=True,
    )
    r_brutto_scan = add_row(
        "8. Bruttolohn total (Scan)",
        daten.ziffer_8_bruttolohn,
        num_fmt=CHF_FMT,
    )
    ws[f"C{r_brutto_scan}"].value = f'=IF(B{r_brutto_scan}="","",B{r_brutto_scan}-B{r_brutto_calc})'
    ws[f"C{r_brutto_scan}"].number_format = CHF_FMT

    r_z9 = add_row("9. Beiträge AHV/IV/EO/ALV/NBUV", daten.ziffer_9_ahv_iv_eo_alv_nbuv, num_fmt=CHF_FMT)
    add_row("10.1 Berufliche Vorsorge (ordentlich)", daten.ziffer_10_1_berufliche_vorsorge_ord, num_fmt=CHF_FMT)
    r_z10_2 = add_row("10.2 Berufliche Vorsorge (Einkauf)", daten.ziffer_10_2_berufliche_vorsorge_einkauf, num_fmt=CHF_FMT)

    r_netto_calc = add_row(
        "11. Nettolohn (berechnet)",
        f"=B{r_brutto_calc}-SUM(B{r_z9}:B{r_z10_2})",
        "Excel-Formel (Brutto minus Ziffern 9–10.2)",
        num_fmt=CHF_FMT,
        bold=True,
    )
    r_netto_scan = add_row(
        "11. Nettolohn (Scan)",
        daten.ziffer_11_nettolohn,
        num_fmt=CHF_FMT,
    )
    ws[f"C{r_netto_scan}"].value = f'=IF(B{r_netto_scan}="","",B{r_netto_scan}-B{r_netto_calc})'
    ws[f"C{r_netto_scan}"].number_format = CHF_FMT
    row += 1

    # 4. Quellensteuer, Spesen & Plausibilitäts-Check
    add_section("Quellensteuer, Spesen & Prüfung (Ziffern 12–13.2)")
    add_row("12. Quellensteuer", daten.ziffer_12_quellensteuer, num_fmt=CHF_FMT)
    add_row("13.2 Pauschalspesen", daten.ziffer_13_2_pauschalspesen, num_fmt=CHF_FMT)
    ampel, meldungen = daten.plausibilitaets_check()
    add_row("Plausibilitäts-Status", ampel, " | ".join(meldungen), bold=True)

    ws.column_dimensions["A"].width = 38
    ws.column_dimensions["B"].width = 22
    ws.column_dimensions["C"].width = 45

    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    return out