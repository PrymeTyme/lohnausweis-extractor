from __future__ import annotations

import os
import tempfile
from pathlib import Path

import streamlit as st

from core.excel_mapper import write_lohnausweis_to_excel
from core.extractor import extract_lohnausweis_from_text
from core.pdf_processor import extract_text_from_pdf
from core.schema import LohnausweisDaten

st.set_page_config(
    page_title="Schweizer Lohnausweis → Excel",
    page_icon="🇨🇭",
    layout="wide",
)


@st.cache_data(show_spinner=False, persist="disk")
def _cached_extract_text(pdf_bytes: bytes, dpi: int) -> tuple[str, list]:
    return extract_text_from_pdf(pdf_bytes, dpi=dpi)


@st.cache_data(show_spinner=False, persist="disk")
def _cached_extract_daten(
    ocr_text: str,
    provider: str,
    model: str,
    base_url: str,
    _api_key: str,
) -> dict:
    daten = extract_lohnausweis_from_text(
        ocr_text=ocr_text,
        provider=provider,  # type: ignore[arg-type]
        model=model,
        api_key=_api_key,
        base_url=base_url,
    )
    return daten.model_dump()


def render() -> None:
    st.title("🇨🇭 Schweizer Lohnausweis → Excel")
    st.caption(
        "Scan-OCR (RapidOCR) + LLM (lokal via Ollama oder Online-API) + Plausibilitätscheck + Excel-Export"
    )

    with st.sidebar:
        st.header("Einstellungen")
        provider_label = st.radio(
            "LLM-Quelle",
            options=["Lokal (Ollama)", "Online-API (OpenAI-kompatibel)"],
            index=0,
        )

        if provider_label.startswith("Lokal"):
            provider = "ollama"
            model_name = st.text_input("Ollama-Modell", value="llama3.1:latest")
            base_url = "https://api.openai.com/v1"
            api_key = ""
        else:
            provider = "api"
            base_url = st.text_input(
                "API Base-URL",
                value=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"),
            )
            model_name = st.text_input(
                "API-Modell",
                value=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
            )
            api_key = st.text_input(
                "API-Key",
                value=os.getenv("OPENAI_API_KEY", ""),
                type="password",
            )

        dpi_value = st.select_slider("Scan-Auflösung (DPI)", options=[200, 250, 300], value=300)

    uploaded_pdf = st.file_uploader(
        "Eingescannten Schweizer Lohnausweis (PDF) hochladen",
        type=["pdf"],
    )

    if uploaded_pdf is not None:
        if provider == "api" and not api_key.strip():
            st.warning("Bitte gib in der Sidebar zuerst einen API-Key für den Online-API-Modus ein.")
            return

        pdf_bytes = uploaded_pdf.getvalue()
        run_key = f"{uploaded_pdf.name}|{provider}|{model_name}|{base_url}|{dpi_value}"

        if st.session_state.get("last_run_key") != run_key:
            with st.spinner("PDF wird per OCR & LLM ausgewertet..."):
                ocr_text, page_images = _cached_extract_text(pdf_bytes, dpi=dpi_value)
                daten_dict = _cached_extract_daten(
                    ocr_text=ocr_text,
                    provider=provider,
                    model=model_name,
                    base_url=base_url,
                    _api_key=api_key,
                )
                st.session_state["last_run_key"] = run_key
                st.session_state["ocr_text"] = ocr_text
                st.session_state["page_images"] = page_images
                st.session_state["daten"] = LohnausweisDaten.model_validate(daten_dict)

        daten: LohnausweisDaten = st.session_state["daten"]
        page_images = st.session_state["page_images"]

        col_left, col_right = st.columns([1.05, 1.15], gap="large")

        with col_left:
            st.subheader("1. Original-Scan")
            for idx, img in enumerate(page_images, start=1):
                st.image(img, caption=f"{uploaded_pdf.name} · Seite {idx}", width="stretch")

            with st.expander("OCR-Rohtext anzeigen (Debug)"):
                st.text(st.session_state["ocr_text"])

        with col_right:
            st.subheader("2. Extrahierte Felder & Plausibilitäts-Ampel")

            with st.form("lohnausweis_review_form"):
                c1, c2, c3 = st.columns(3)
                jahr = c1.number_input("Jahr", value=int(daten.jahr or 2025), step=1)
                anrede = c2.text_input("Anrede", value=daten.anrede or "")
                name_und_vorname = c3.text_input(
                    "Name, Vorname", value=daten.name_und_vorname or ""
                )

                c4, c5, c6 = st.columns(3)
                strasse = c4.text_input("Straße", value=daten.strasse or "")
                plz_ort = c5.text_input("PLZ / Ort", value=daten.plz_ort or "")
                land = c6.text_input("Land", value=daten.land or "")

                st.markdown("---")
                st.markdown("**Lohnbestandteile (CHF)**")

                f1, f2 = st.columns(2)
                z1 = f1.number_input("1. Lohn", value=int(daten.ziffer_1_lohn), step=100)
                z2_1 = f2.number_input(
                    "2.1 Verpflegung/Unterkunft",
                    value=int(daten.ziffer_2_1_verpflegung_unterkunft),
                    step=50,
                )

                f3, f4 = st.columns(2)
                z2_2 = f3.number_input(
                    "2.2 Privatanteil Fahrzeug",
                    value=int(daten.ziffer_2_2_privatanteil_fahrzeug),
                    step=50,
                )
                z2_3_betrag = f4.number_input(
                    "2.3 Andere Nebenkosten Betrag",
                    value=int(daten.ziffer_2_3_andere_betrag),
                    step=50,
                )

                z2_3_art = st.text_input(
                    "2.3 Andere Nebenkosten Art",
                    value=daten.ziffer_2_3_andere_art or "",
                )

                f5, f6 = st.columns(2)
                z3_art = f5.text_input(
                    "3. Unregelmäßige Leistungen Art",
                    value=daten.ziffer_3_unregelmaessig_art or "",
                )
                z3_betrag = f6.number_input(
                    "3. Unregelmäßige Leistungen Betrag",
                    value=int(daten.ziffer_3_unregelmaessig_betrag),
                    step=100,
                )

                st.markdown("---")
                st.markdown("**Gegenrechnung & Abzüge (CHF)**")

                g1, g2 = st.columns(2)
                z8 = g1.number_input(
                    "8. Bruttolohn total (Scan)",
                    value=int(daten.ziffer_8_bruttolohn or 0),
                    step=100,
                )
                z9 = g2.number_input(
                    "9. Beiträge AHV/IV/EO/ALV/NBUV",
                    value=int(daten.ziffer_9_ahv_iv_eo_alv_nbuv or 0),
                    step=50,
                )

                g3, g4 = st.columns(2)
                z10_1 = g3.number_input(
                    "10.1 Berufliche Vorsorge 2. Säule",
                    value=int(daten.ziffer_10_1_berufliche_vorsorge_ord or 0),
                    step=50,
                )
                z11 = g4.number_input(
                    "11. Nettolohn (Scan)",
                    value=int(daten.ziffer_11_nettolohn or 0),
                    step=100,
                )

                st.markdown("---")
                st.markdown("**Quellensteuer & Spesen (CHF)**")

                q1, q2 = st.columns(2)
                z12_qst = q1.number_input(
                    "12. Quellensteuer",
                    value=int(daten.ziffer_12_quellensteuer or 0),
                    step=50,
                )
                z13_2_spesen = q2.number_input(
                    "13.2 Pauschalspesen",
                    value=int(daten.ziffer_13_2_pauschalspesen or 0),
                    step=50,
                )

                st.markdown("---")
                st.markdown("**Arbeitgeber (unten am Beleg)**")

                ag1, ag2, ag3 = st.columns(3)
                ag_firma = ag1.text_input("Firma", value=daten.arbeitgeber_firma or "")
                ag_strasse = ag2.text_input("Firmenstraße", value=daten.arbeitgeber_strasse or "")
                ag_plz_ort = ag3.text_input("Firmen-PLZ / Ort", value=daten.arbeitgeber_plz_ort or "")

                submitted = st.form_submit_button("Änderungen übernehmen & neu prüfen")

            updated_daten = daten.model_copy(
                update={
                    "jahr": int(jahr),
                    "anrede": anrede or None,
                    "name_und_vorname": name_und_vorname or None,
                    "strasse": strasse or None,
                    "plz_ort": plz_ort or None,
                    "land": land or None,
                    "ziffer_1_lohn": int(z1),
                    "ziffer_2_1_verpflegung_unterkunft": int(z2_1),
                    "ziffer_2_2_privatanteil_fahrzeug": int(z2_2),
                    "ziffer_2_3_andere_art": z2_3_art or None,
                    "ziffer_2_3_andere_betrag": int(z2_3_betrag),
                    "ziffer_3_unregelmaessig_art": z3_art or None,
                    "ziffer_3_unregelmaessig_betrag": int(z3_betrag),
                    "ziffer_8_bruttolohn": int(z8),
                    "ziffer_9_ahv_iv_eo_alv_nbuv": int(z9),
                    "ziffer_10_1_berufliche_vorsorge_ord": int(z10_1),
                    "ziffer_11_nettolohn": int(z11),
                    "ziffer_12_quellensteuer": int(z12_qst),
                    "ziffer_13_2_pauschalspesen": int(z13_2_spesen),
                    "arbeitgeber_firma": ag_firma or None,
                    "arbeitgeber_strasse": ag_strasse or None,
                    "arbeitgeber_plz_ort": ag_plz_ort or None,
                }
            )
            if submitted:
                st.session_state["daten"] = updated_daten

            ampel, meldungen = updated_daten.plausibilitaets_check()
            if ampel == "OK":
                st.success("✅ Plausibilitätsprüfung: OK\n\n" + "\n".join(f"- {m}" for m in meldungen))
            elif ampel == "WARNUNG":
                st.warning("⚠️ Plausibilitätsprüfung: WARNUNG\n\n" + "\n".join(f"- {m}" for m in meldungen))
            else:
                st.error("❌ Plausibilitätsprüfung: ABWEICHUNG\n\n" + "\n".join(f"- {m}" for m in meldungen))

            with tempfile.TemporaryDirectory() as tmpdir:
                out_name = f"{(updated_daten.name_und_vorname or 'Lohnausweis').replace(' ', '_')}_{updated_daten.jahr}_extraktion.xlsx"
                out_path = Path(tmpdir) / out_name
                write_lohnausweis_to_excel(updated_daten, output_path=out_path)
                excel_bytes = out_path.read_bytes()

            st.download_button(
                label=f"📥 Excel-Auswertung herunterladen ({out_name})",
                data=excel_bytes,
                file_name=out_name,
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                type="primary",
                width="stretch",
            )
    else:
        st.info("Bitte lade oben eine PDF-Datei (z. B. aus `sample_data/lohnausweis/`) hoch.")


if __name__ == "__main__":
    render()