# Schweizer Lohnausweis → Excel

Eigenständige Streamlit-App zum Auslesen von Schweizer Lohnausweisen (PDF-Scan) via **RapidOCR**, strukturierter Extraktion über **lokales Ollama** oder **Online-API (OpenAI-kompatibel)**, **mathematischer Plausibilitätsprüfung** (`Pydantic`) und **Export in eine Excel-Vorlage** (`openpyxl`).

## Starten

```powershell
python -m venv venv
.\venv\Scripts\pip.exe install -r requirements.txt
.\venv\Scripts\streamlit.exe run app.py
```

## LLM-Modus wählen

- **Lokal (Ollama):** Standardmäßig aktiv. Benötigt ein laufendes Ollama inkl. Modell (z. B. `ollama pull llama3.1:latest`).
- **Online-API:** In der linken Sidebar auf _Online-API (OpenAI-kompatibel)_ wechseln und Base-URL, Modell (z. B. `gpt-4o-mini`) sowie API-Key eingeben (optional auch über `OPENAI_API_KEY`, `OPENAI_BASE_URL` und `OPENAI_MODEL` als Umgebungsvariablen).

> **Hinweis:** Bei öffentlichen Repositories oder externen APIs ausschließlich anonymisierte Testbelege verwenden – niemals echte Lohn- oder Mandantendaten.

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

Wichtig bei Formeln in der Vorlage: openpyxl lässt bestehende Formeln in allen nicht beschriebenen Zellen automatisch intakt. Trage in CELL_MAP daher nur reine Eingabezellen ein – niemals Zellen, in denen bereits eine Excel-Formel (z. B. Brutto- oder Nettosumme) steht, da diese sonst überschrieben wird.
