#!/usr/bin/env python3
"""
procesar_tickets.py
====================
Procesa imágenes de tickets con los 3 sistemas OCR y calcula
CER/WER por ticket usando el ground truth del instrumento.

Genera el CSV de datos que alimenta analisis_estadistico.py

Dependencias:
    pip install pytesseract easyocr transformers torch Pillow jiwer pandas --break-system-packages

Uso:
    python procesar_tickets.py <directorio_anotaciones/> <directorio_imagenes/>

Salida:
    resultados/metricas_por_ticket.csv
    resultados/salidas_ocr/        (texto crudo de cada sistema)
"""

import json
import os
import sys
import time
import glob
import unicodedata
from pathlib import Path

import pandas as pd
from PIL import Image

# Intentar importar jiwer
try:
    from jiwer import cer as compute_cer, wer as compute_wer
    TIENE_JIWER = True
except ImportError:
    TIENE_JIWER = False
    print("⚠️  jiwer no instalado. Instalar: pip install jiwer --break-system-packages")
    sys.exit(1)


# ============================================================
# NORMALIZACIÓN
# ============================================================

def normalizar(texto: str) -> str:
    """Normalización NFC + limpieza de espacios."""
    texto = unicodedata.normalize("NFC", texto)
    texto = " ".join(texto.strip().split())
    return texto


# ============================================================
# FUNCIONES OCR
# ============================================================

def ocr_tesseract(imagen_path: str) -> tuple[str, float]:
    """Ejecuta Tesseract OCR configurado para español."""
    import pytesseract
    img = Image.open(imagen_path)
    inicio = time.time()
    texto = pytesseract.image_to_string(img, lang="spa")
    tiempo = time.time() - inicio
    return texto.strip(), round(tiempo, 3)


def ocr_easyocr(reader, imagen_path: str) -> tuple[str, float]:
    """Ejecuta EasyOCR con modelo español."""
    inicio = time.time()
    resultados = reader.readtext(imagen_path, detail=0, paragraph=True)
    tiempo = time.time() - inicio
    texto = "\n".join(resultados)
    return texto.strip(), round(tiempo, 3)


def ocr_donut(processor, model, imagen_path: str) -> tuple[str, float]:
    """Ejecuta Donut (donut-base-finetuned-cord-v2)."""
    import torch
    img = Image.open(imagen_path).convert("RGB")
    inicio = time.time()

    # Preparar entrada
    pixel_values = processor(img, return_tensors="pt").pixel_values
    task_prompt = "<s_cord-v2>"
    decoder_input_ids = processor.tokenizer(
        task_prompt, add_special_tokens=False, return_tensors="pt"
    ).input_ids

    # Generar
    with torch.no_grad():
        outputs = model.generate(
            pixel_values,
            decoder_input_ids=decoder_input_ids,
            max_length=model.config.decoder.max_position_embeddings,
            early_stopping=True,
            pad_token_id=processor.tokenizer.pad_token_id,
            eos_token_id=processor.tokenizer.eos_token_id,
            use_cache=True,
            num_beams=1,
        )

    # Decodificar
    secuencia = processor.batch_decode(outputs, skip_special_tokens=True)[0]
    tiempo = time.time() - inicio

    # Intentar parsear el JSON de Donut y extraer texto
    texto_plano = secuencia
    try:
        parsed = json.loads(secuencia.replace("<s_cord-v2>", "").replace("</s>", ""))
        # Extraer texto de la estructura CORD
        partes = []
        if isinstance(parsed, dict):
            for key, value in parsed.items():
                if isinstance(value, list):
                    for item in value:
                        if isinstance(item, dict):
                            for v in item.values():
                                if v:
                                    partes.append(str(v))
                elif isinstance(value, dict):
                    for v in value.values():
                        if v:
                            partes.append(str(v))
                elif value:
                    partes.append(str(value))
            if partes:
                texto_plano = "\n".join(partes)
    except (json.JSONDecodeError, Exception):
        pass

    return texto_plano.strip(), round(tiempo, 3)


# ============================================================
# MAIN
# ============================================================

def main():
    if len(sys.argv) < 3:
        print("Uso: python procesar_tickets.py <dir_anotaciones> <dir_imagenes>")
        print("\ndir_anotaciones: carpeta con los JSON del instrumento")
        print("dir_imagenes: carpeta con las imágenes de los tickets")
        sys.exit(1)

    dir_anotaciones = sys.argv[1]
    dir_imagenes = sys.argv[2]
    dir_salida = "resultados"
    dir_ocr_out = os.path.join(dir_salida, "salidas_ocr")
    os.makedirs(dir_ocr_out, exist_ok=True)

    # Cargar anotaciones
    archivos_json = sorted(glob.glob(os.path.join(dir_anotaciones, "TICKET_*.json")))
    if not archivos_json:
        archivos_json = sorted(glob.glob(os.path.join(dir_anotaciones, "*.json")))
        archivos_json = [a for a in archivos_json if "schema" not in a.lower()]

    if not archivos_json:
        print(f"❌ No se encontraron anotaciones JSON en {dir_anotaciones}")
        sys.exit(1)

    print(f"📂 Encontrados {len(archivos_json)} archivos de anotación")

    # Inicializar modelos
    print("\n🔧 Inicializando modelos OCR...")

    # Tesseract
    try:
        import pytesseract
        pytesseract.get_tesseract_version()
        print("  ✅ Tesseract disponible")
        tiene_tesseract = True
    except Exception:
        print("  ❌ Tesseract no disponible")
        tiene_tesseract = False

    # EasyOCR
    try:
        import easyocr
        print("  ⏳ Cargando EasyOCR (español)...")
        reader = easyocr.Reader(["es"], gpu=False)
        print("  ✅ EasyOCR listo")
        tiene_easyocr = True
    except ImportError:
        print("  ❌ EasyOCR no instalado")
        tiene_easyocr = False
        reader = None

    # Donut
    try:
        from transformers import DonutProcessor, VisionEncoderDecoderModel
        print("  ⏳ Cargando Donut (puede tardar)...")
        modelo_donut = "naver-clova-ix/donut-base-finetuned-cord-v2"
        donut_processor = DonutProcessor.from_pretrained(modelo_donut)
        donut_model = VisionEncoderDecoderModel.from_pretrained(modelo_donut)
        donut_model.eval()
        print("  ✅ Donut listo")
        tiene_donut = True
    except ImportError:
        print("  ❌ transformers/torch no instalados")
        tiene_donut = False
        donut_processor = donut_model = None

    # Procesar cada ticket
    filas = []

    for archivo_json in archivos_json:
        with open(archivo_json, "r", encoding="utf-8") as f:
            anotacion = json.load(f)

        ticket_id = anotacion.get("ticket_id", Path(archivo_json).stem)
        imagen_file = anotacion.get("metadata", {}).get("image_file", "")
        gt_text = normalizar(anotacion.get("gt_text", ""))

        if not gt_text:
            print(f"  ⚠️  {ticket_id}: gt_text vacío, saltando")
            continue

        # Buscar imagen
        imagen_path = os.path.join(dir_imagenes, imagen_file)
        if not os.path.exists(imagen_path):
            # Buscar con extensiones comunes
            for ext in [".jpg", ".jpeg", ".png", ".bmp"]:
                candidato = os.path.join(dir_imagenes, f"{ticket_id}{ext}")
                if os.path.exists(candidato):
                    imagen_path = candidato
                    break

        if not os.path.exists(imagen_path):
            print(f"  ⚠️  {ticket_id}: Imagen no encontrada ({imagen_file}), saltando")
            continue

        print(f"\n🔄 Procesando {ticket_id}...")
        fila = {"ticket_id": ticket_id}

        # Tesseract
        if tiene_tesseract:
            try:
                texto, tiempo = ocr_tesseract(imagen_path)
                texto_norm = normalizar(texto)
                fila["Tesseract_CER"] = round(compute_cer(gt_text, texto_norm) * 100, 2)
                fila["Tesseract_WER"] = round(compute_wer(gt_text, texto_norm) * 100, 2)
                fila["Tesseract_tiempo_s"] = tiempo
                with open(os.path.join(dir_ocr_out, f"{ticket_id}_tesseract.txt"),
                           "w", encoding="utf-8") as f:
                    f.write(texto)
                print(f"  Tesseract: CER={fila['Tesseract_CER']:.2f}%, "
                      f"WER={fila['Tesseract_WER']:.2f}%, t={tiempo}s")
            except Exception as e:
                print(f"  ❌ Tesseract ERROR: {e}")

        # EasyOCR
        if tiene_easyocr:
            try:
                texto, tiempo = ocr_easyocr(reader, imagen_path)
                texto_norm = normalizar(texto)
                fila["EasyOCR_CER"] = round(compute_cer(gt_text, texto_norm) * 100, 2)
                fila["EasyOCR_WER"] = round(compute_wer(gt_text, texto_norm) * 100, 2)
                fila["EasyOCR_tiempo_s"] = tiempo
                with open(os.path.join(dir_ocr_out, f"{ticket_id}_easyocr.txt"),
                           "w", encoding="utf-8") as f:
                    f.write(texto)
                print(f"  EasyOCR:   CER={fila['EasyOCR_CER']:.2f}%, "
                      f"WER={fila['EasyOCR_WER']:.2f}%, t={tiempo}s")
            except Exception as e:
                print(f"  ❌ EasyOCR ERROR: {e}")

        # Donut
        if tiene_donut:
            try:
                texto, tiempo = ocr_donut(donut_processor, donut_model, imagen_path)
                texto_norm = normalizar(texto)
                fila["Donut_CER"] = round(compute_cer(gt_text, texto_norm) * 100, 2)
                fila["Donut_WER"] = round(compute_wer(gt_text, texto_norm) * 100, 2)
                fila["Donut_tiempo_s"] = tiempo
                with open(os.path.join(dir_ocr_out, f"{ticket_id}_donut.txt"),
                           "w", encoding="utf-8") as f:
                    f.write(texto)
                print(f"  Donut:     CER={fila['Donut_CER']:.2f}%, "
                      f"WER={fila['Donut_WER']:.2f}%, t={tiempo}s")
            except Exception as e:
                print(f"  ❌ Donut ERROR: {e}")

        filas.append(fila)

    # Guardar CSV
    df = pd.DataFrame(filas)
    csv_path = os.path.join(dir_salida, "metricas_por_ticket.csv")
    df.to_csv(csv_path, index=False, encoding="utf-8")
    print(f"\n💾 Métricas guardadas en: {csv_path}")
    print(f"   Total tickets procesados: {len(df)}")

    # Resumen
    print("\n📊 Resumen de medias:")
    for sistema in ["Tesseract", "EasyOCR", "Donut"]:
        cer_col = f"{sistema}_CER"
        wer_col = f"{sistema}_WER"
        if cer_col in df.columns:
            print(f"  {sistema}: CER={df[cer_col].mean():.2f}%, "
                  f"WER={df[wer_col].mean():.2f}%")

    print(f"\n✅ Listo. Ahora ejecuta:")
    print(f"   python analisis_estadistico.py --csv {csv_path}")


if __name__ == "__main__":
    main()