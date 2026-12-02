# Schweizer Lohnausweis → Excel

Eigenständige, vollständig lokale Streamlit-App zum Auslesen von Schweizer Lohnausweisen (Formular 11, PDF-Scan) via **RapidOCR**, **koordinatenbasierter Block-Extraktion** (ohne KI/LLM und ohne Cloud-API), **mathematischer Plausibilitätsprüfung** (`Pydantic`) und **Excel-Export** (`openpyxl`).

## Funktionsweise

1. **PDF-Rendering & OCR (`core/pdf_processor.py`, `core/block_extractor.py`):** Wandelt die PDF-Seiten lokal in Bilder um und liest alle Textboxen inklusive Pixel-Koordinaten über `RapidOCR` aus.
2. **Deterministische Block-Extraktion (`core/block_extractor.py`):** Ordnet Kopfdaten, Zeitraum, Empfänger (Feld H), Arbeitgeber sowie die Ziffern `1` bis `13.2` über feste Anker und Koordinaten zu.
3. **Bereinigung & Plausibilitätsprüfung (`core/schema.py`):** Normalisiert Schweizer Zahlen- und Datumsformate, bereinigt OCR-Verleser und prüft Brutto- sowie Nettosumme über eine Ampel-Logik.
4. **Review & Excel-Export (`app.py`, `core/excel_mapper.py`):** Zeigt Scan und extrahierte Werte nebeneinander an, erlaubt manuelle Korrekturen und exportiert das Ergebnis als `.xlsx`-Datei inklusive Formeln.

## Starten

```powershell
python -m venv venv
.\venv\Scripts\pip.exe install -r requirements.txt
.\venv\Scripts\streamlit.exe run app.py
```

Optional für schnelle Tests oder zum Prüfen neuer Scans im Terminal:

```powershell
# Komplette Extraktion ohne UI testen
.\venv\Scripts\python.exe core/block_extractor.py

# Rohe OCR-Blöcke inkl. X/Y-Koordinaten inspizieren
.\venv\Scripts\python.exe inspect_ocr_blocks.py
```

> **Hinweis:** Die gesamte Verarbeitung läuft ausschließlich lokal ohne externe API-Aufrufe. Bei öffentlichen Repositories dennoch ausschließlich anonymisierte Testbelege verwenden – niemals echte Lohn- oder Mandantendaten.

## Eigene Excel-Vorlage statt neuem Workbook nutzen

Standardmäßig generiert `core/excel_mapper.py` eine neue `.xlsx`-Datei. Wenn die Werte stattdessen in eine bestehende Vorlage geschrieben werden sollen:

1. Vorlage ablegen (z. B. `vorlage.xlsx`, nicht in ein öffentliches Repo pushen).
2. In `core/excel_mapper.py` ein Zell-Mapping definieren und `openpyxl.load_workbook()` statt `openpyxl.Workbook()` nutzen:

```python
CELL_MAP = {
    "jahr": "D6",
    "name_und_vorname": "D9",
    "ziffer_1_lohn": "M14",
    # weitere Felder aus LohnausweisDaten (core/schema.py) ...
}

wb = openpyxl.load_workbook("vorlage.xlsx")
ws = wb["Tabelle1"]  # Name des Ziel-Tabellenblatts
payload = daten.model_dump()

for field, cell in CELL_MAP.items():
    if payload.get(field) is not None:
        ws[cell].value = _to_excel_value(payload[field])

wb.save(out)
```

**Wichtig bei Formeln in der Vorlage:** `openpyxl` lässt bestehende Formeln in allen nicht beschriebenen Zellen automatisch intakt. Trage in `CELL_MAP` daher nur reine Eingabezellen ein – niemals Zellen, in denen bereits eine Excel-Formel (z. B. Brutto- oder Nettosumme) steht, da diese sonst überschrieben wird.
