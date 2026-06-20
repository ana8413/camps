import io
import os
import re
import tempfile
import zipfile

import pandas as pd
import streamlit as st
from barcode.writer import ImageWriter
from barcode import Code128

class CustomImageWriter(ImageWriter):
    def __init__(self):
        super().__init__()
        self.set_options(
            {
                "module_width": 0.2,
                "module_height": 10.0,
                "font_size": 7,
                "text_distance": 1.0,
                "quiet_zone": 2.0,
                "write_text": True,
                "dpi": 300,
            }
        )


def sanitize_name(value: str) -> str:
    value = str(value or "").strip()
    value = re.sub(r"[\\/*?:\"<>|]", "", value)
    return value or "sin_nombre"



def read_csv(uploaded_file) -> pd.DataFrame:
    uploaded_file.seek(0)

    try:
        df = pd.read_csv(uploaded_file, dtype=str)
    except:
        uploaded_file.seek(0)
        df = pd.read_csv(uploaded_file, dtype=str, sep=";")

    # Nos aseguramos de que tenga al menos 2 columnas
    if df.shape[1] < 2:
        raise ValueError("El archivo debe tener al menos 2 columnas.")

    return df


def unique_filename(directory: str, name: str) -> str:
    base = name
    counter = 1
    candidate = base
    while os.path.exists(os.path.join(directory, f"{candidate}.png")):
        candidate = f"{base}_{counter}"
        counter += 1
    return candidate


def generate_campaign_zips(df: pd.DataFrame) -> dict[str, bytes]:
    zip_files: dict[str, dict] = {}

    total_registros = len(df)
    exitos = 0
    errores = 0

    writer = CustomImageWriter()

    col_campaign = df.columns[0]
    col_code = df.columns[1]

    with tempfile.TemporaryDirectory() as tmp_dir:
        grupos = df.groupby(col_campaign)

        for campaign_name, grupo in grupos:
            campana_safe = sanitize_name(campaign_name)
            ruta_carpeta = os.path.join(tmp_dir, campana_safe)
            os.makedirs(ruta_carpeta, exist_ok=True)
            valid_codes = 0

            for _, row in grupo.iterrows():
                code_value = row[col_code]

                if pd.isna(code_value) or not str(code_value).strip():
                    errores += 1
                    continue

                try:
                    codigo_texto = str(code_value).strip()

                    file_name = sanitize_name(codigo_texto)
                    file_name = unique_filename(ruta_carpeta, file_name)
                    file_path = os.path.join(ruta_carpeta, file_name)

                    my_barcode = Code128(codigo_texto, writer=writer)
                    my_barcode.save(file_path)

                    my_barcode.save(file_path)
                    exitos += 1
                    valid_codes += 1

                except Exception as e:
                    errores += 1
                    st.write("Error:", e)

            if not os.listdir(ruta_carpeta):
                continue

            zip_buffer = io.BytesIO()
            zip_name = f"{campana_safe}.zip"

            with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zipf:
                for root, _, files in os.walk(ruta_carpeta):
                    for filename in sorted(files):
                        if filename.lower().endswith(".png"):
                            full_path = os.path.join(root, filename)
                            arcname = os.path.relpath(full_path, ruta_carpeta)
                            zipf.write(full_path, arcname)

            zip_buffer.seek(0)
            zip_files[zip_name] = {
                "data": zip_buffer.read(),
                "total": valid_codes
            }

    print("Total:", total_registros)
    print("OK:", exitos)
    print("Errores:", errores)

    return zip_files


def main() -> None:
    st.set_page_config(
        page_title="Generador de códigos de barra por campaña",
        page_icon="📦",
        layout="centered",
    )

    st.title("Códigos de barra por campaña 🦚")

    uploaded_file = st.file_uploader("Selecciona un archivo CSV", type=["csv"])

    if uploaded_file is not None:
        try:
            df = read_csv(uploaded_file)
            st.info(f"Usando columnas: {df.columns[0]} (campaña), {df.columns[1]} (código)")
        except Exception as error:
            st.error(f"No se pudo leer el CSV: {error}")
            return

        # ✅ BOTÓN GENERAR SOLO SI NO EXISTE
        if "zip_files" not in st.session_state:
            if st.button("Generar códigos y crear ZIPs"):
                with st.spinner("Generando..."):
                    zip_files = generate_campaign_zips(df)

                if not zip_files:
                    st.warning("No se generaron códigos válidos.")
                    return

                st.session_state["zip_files"] = zip_files
                st.rerun()

        # ✅ DESCARGAS
        if "zip_files" in st.session_state:
            zip_files = st.session_state["zip_files"]

            st.success(f"Se generaron {len(zip_files)} ZIP(s) por campaña.")

            for zip_name, info in zip_files.items():
                total = info["total"]
                zip_bytes = info["data"]

                st.markdown(f"**{zip_name}** → {total} códigos generados")

                st.download_button(
                    label=f"Descargar {zip_name}",
                    data=zip_bytes,
                    file_name=zip_name,
                    mime="application/zip",
                )

            # ✅ BOTÓN RESET
            if st.button("🔄 Reiniciar"):
                st.session_state.clear()
                st.rerun()

    st.markdown("---")

if __name__ == "__main__":
    main()
