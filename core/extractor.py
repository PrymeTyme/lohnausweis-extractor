from __future__ import annotations

import json
from pathlib import Path
from typing import Literal, Optional, Union

import httpx
import ollama

from core.pdf_processor import extract_text_from_pdf
from core.schema import LohnausweisDaten

ProviderType = Literal["ollama", "api"]

SYSTEM_PROMPT = """Du bist ein präziser Assistent für Schweizer Lohnausweise (Formular 11).
Du erhältst den OCR-Rohtext eines eingescannten Lohnausweises.
Aufgabe: Extrahiere die relevanten Werte in das vorgegebene JSON-Schema.

Wichtige Regeln:
1. Ignoriere OCR-Verleser bei Formular-Buchstaben (z. B. "8" neben "Rentenbescheinigung" ist nicht der Feldname).
2. Schweizer Beträge sind in CHF (ganze Franken, oft mit Hochkomma wie 171'350 oder Leerzeichen). Gib Zahlen als Ganzzahlen oder saubere Zeichenketten/Zahlen aus.
3. Extrahiere – sofern im Lohnausweis vorhanden – auch die Quellensteuer (Ziffer 12) und Pauschalspesen (Ziffer 13.2).
4. Unten am Lohnausweis steht oft die Arbeitgeber-Adresse (Firma, Straße, PLZ/Ort) – erfasse diese in `arbeitgeber_firma`, `arbeitgeber_strasse` und `arbeitgeber_plz_ort` (nicht mit der Adresse der versicherten Person in Feld H vermischen).
5. Korrigiere offensichtliche OCR-Verleser in deutschen Textfeldern: Endet ein Straßenname auf "...straBe" oder "...strabe", schreibe ihn mit "ß" am Ende (z. B. "...straße"); "Zurich" -> "Zürich", "Osterreich" -> "Österreich".
6. Wenn ein Feld im Scan leer oder nicht vorhanden ist, setze null (bzw. 0 bei Betragsfeldern ohne Eintrag).
7. Antworte ausschließlich mit gültigem JSON gemäß Schema – ohne Markdown-Codeblöcke und ohne Zusatztext.
"""


def _build_user_prompt(ocr_text: str) -> str:
    json_schema = LohnausweisDaten.model_json_schema()
    return (
        "Hier ist das JSON-Schema für das Ergebnis:\n"
        f"{json.dumps(json_schema, ensure_ascii=False, indent=2)}\n\n"
        "Hier ist der OCR-Text des Lohnausweises:\n"
        f"{ocr_text}"
    )


def _call_ollama(user_prompt: str, model: str) -> str:
    response = ollama.chat(
        model=model,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        format="json",
        options={"temperature": 0.0},
    )
    return response["message"]["content"]


def _call_openai_compatible_api(
    user_prompt: str,
    model: str,
    api_key: str,
    base_url: str = "https://api.openai.com/v1",
) -> str:
    if not api_key.strip():
        raise ValueError("Für den API-Modus wird ein API-Key benötigt.")

    url = base_url.rstrip("/") + "/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key.strip()}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model,
        "temperature": 0.0,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
    }

    with httpx.Client(timeout=120.0) as client:
        resp = client.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        body = resp.json()

    return body["choices"][0]["message"]["content"]


def extract_lohnausweis_from_text(
    ocr_text: str,
    model: str = "llama3.1:latest",
    provider: ProviderType = "ollama",
    api_key: Optional[str] = None,
    base_url: str = "https://api.openai.com/v1",
) -> LohnausweisDaten:
    """Extrahiert LohnausweisDaten wahlweise über lokales Ollama oder eine Online-API."""
    user_prompt = _build_user_prompt(ocr_text)

    if provider == "api":
        raw_content = _call_openai_compatible_api(
            user_prompt=user_prompt,
            model=model,
            api_key=api_key or "",
            base_url=base_url,
        )
    else:
        raw_content = _call_ollama(user_prompt=user_prompt, model=model)

    data = json.loads(raw_content)
    return LohnausweisDaten.model_validate(data)


def process_lohnausweis_pdf(
    pdf_source: Union[bytes, str, Path],
    model: str = "llama3.1:latest",
    dpi: int = 300,
    provider: ProviderType = "ollama",
    api_key: Optional[str] = None,
    base_url: str = "https://api.openai.com/v1",
) -> tuple[LohnausweisDaten, str]:
    """Kompletter Lauf: Scan-PDF -> RapidOCR -> LLM (Ollama oder API) -> LohnausweisDaten."""
    ocr_text, _images = extract_text_from_pdf(pdf_source, dpi=dpi)
    daten = extract_lohnausweis_from_text(
        ocr_text=ocr_text,
        model=model,
        provider=provider,
        api_key=api_key,
        base_url=base_url,
    )
    return daten, ocr_text