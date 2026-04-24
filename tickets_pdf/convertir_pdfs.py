"""
convertir_pdfs.py
=================
Convierte todos los PDFs de tickets a JPG a 300 DPI.
Funciona en Windows sin instalar nada extra del sistema.

Uso:
    pip install pdf2image Pillow
    
    Descargar poppler para Windows:
    1. Ir a: https://github.com/osber/poppler-windows/releases
       (o buscar "poppler windows" en Google, primer resultado de GitHub)
    2. Descargar el ZIP más reciente
    3. Descomprimirlo en algún lugar, por ejemplo: C:\\poppler
    4. Correr este script indicando la ruta de poppler

    python convertir_pdfs.py <carpeta_pdfs> <carpeta_salida>

Ejemplo:
    python convertir_pdfs.py "C:\\Users\\Pablo\\Documents\\tickets_pdf" "C:\\Users\\Pablo\\Documents\\imagenes"

ALTERNATIVA SIN POPPLER (más fácil):
    pip install PyMuPDF Pillow
    python convertir_pdfs.py <carpeta_pdfs> <carpeta_salida> --pymupdf
"""

import sys
import os
from pathlib import Path


def convertir_con_pymupdf(dir_pdf: str, dir_img: str):
    """Convierte PDFs a JPG usando PyMuPDF (no necesita poppler)."""
    try:
        import fitz  # PyMuPDF
    except ImportError:
        print("❌ PyMuPDF no está instalado.")
        print("   Instálalo con: pip install PyMuPDF")
        sys.exit(1)

    from PIL import Image
    import io

    archivos = sorted(
        [f for f in Path(dir_pdf).iterdir() if f.suffix.lower() == ".pdf"]
    )

    if not archivos:
        print(f"❌ No se encontraron archivos PDF en: {dir_pdf}")
        sys.exit(1)

    Path(dir_img).mkdir(parents=True, exist_ok=True)

    print("=" * 50)
    print("  CONVERSIÓN DE PDFs A JPG (300 DPI)")
    print("  Método: PyMuPDF (sin poppler)")
    print("=" * 50)
    print(f"\n  Origen:  {dir_pdf}")
    print(f"  Destino: {dir_img}")
    print(f"  PDFs encontrados: {len(archivos)}\n")

    exito = 0
    for i, pdf_path in enumerate(archivos, 1):
        nombre_salida = f"TICKET_{i:03d}.jpg"
        ruta_salida = Path(dir_img) / nombre_salida

        try:
            doc = fitz.open(str(pdf_path))
            pagina = doc[0]  # Solo primera página

            # Renderizar a 300 DPI (factor 300/72 = 4.17)
            mat = fitz.Matrix(4.17, 4.17)
            pix = pagina.get_pixmap(matrix=mat)

            # Convertir a JPG via PIL para mejor compresión
            img_data = pix.tobytes("ppm")
            img = Image.open(io.BytesIO(img_data))
            img = img.convert("RGB")
            img.save(str(ruta_salida), "JPEG", quality=95)

            doc.close()
            exito += 1
            print(f"  ✅ {pdf_path.name} → {nombre_salida}")

        except Exception as e:
            print(f"  ❌ Error con {pdf_path.name}: {e}")

    print(f"\n{'=' * 50}")
    print(f"  RESULTADO: {exito}/{len(archivos)} convertidos")
    print(f"{'=' * 50}")
    print(f"\n  Imágenes en: {dir_img}")


def convertir_con_pdf2image(dir_pdf: str, dir_img: str):
    """Convierte PDFs a JPG usando pdf2image (necesita poppler)."""
    try:
        from pdf2image import convert_from_path
    except ImportError:
        print("❌ pdf2image no está instalado.")
        print("   Instálalo con: pip install pdf2image")
        sys.exit(1)

    archivos = sorted(
        [f for f in Path(dir_pdf).iterdir() if f.suffix.lower() == ".pdf"]
    )

    if not archivos:
        print(f"❌ No se encontraron archivos PDF en: {dir_pdf}")
        sys.exit(1)

    Path(dir_img).mkdir(parents=True, exist_ok=True)

    # Buscar poppler
    poppler_paths = [
        r"C:\poppler\Library\bin",
        r"C:\poppler\bin",
        r"C:\Program Files\poppler\bin",
        r"C:\Program Files\poppler\Library\bin",
    ]
    poppler_path = None
    for p in poppler_paths:
        if os.path.isdir(p):
            poppler_path = p
            break

    print("=" * 50)
    print("  CONVERSIÓN DE PDFs A JPG (300 DPI)")
    print("  Método: pdf2image + poppler")
    print("=" * 50)
    print(f"\n  Origen:  {dir_pdf}")
    print(f"  Destino: {dir_img}")
    print(f"  PDFs encontrados: {len(archivos)}")
    if poppler_path:
        print(f"  Poppler: {poppler_path}")
    print()

    exito = 0
    for i, pdf_path in enumerate(archivos, 1):
        nombre_salida = f"TICKET_{i:03d}.jpg"
        ruta_salida = Path(dir_img) / nombre_salida

        try:
            kwargs = {"dpi": 300, "first_page": 1, "last_page": 1, "fmt": "jpeg"}
            if poppler_path:
                kwargs["poppler_path"] = poppler_path

            imagenes = convert_from_path(str(pdf_path), **kwargs)
            imagenes[0].save(str(ruta_salida), "JPEG", quality=95)

            exito += 1
            print(f"  ✅ {pdf_path.name} → {nombre_salida}")

        except Exception as e:
            print(f"  ❌ Error con {pdf_path.name}: {e}")

    print(f"\n{'=' * 50}")
    print(f"  RESULTADO: {exito}/{len(archivos)} convertidos")
    print(f"{'=' * 50}")
    print(f"\n  Imágenes en: {dir_img}")


# ============================================================
# MAIN
# ============================================================

if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Uso:")
        print('  python convertir_pdfs.py "C:\\ruta\\pdfs" "C:\\ruta\\imagenes"')
        print("")
        print("Opciones:")
        print("  --pymupdf    Usar PyMuPDF (más fácil, no necesita poppler)")
        print("  (sin flag)   Usar pdf2image (necesita poppler instalado)")
        print("")
        print("Método recomendado (sin instalar poppler):")
        print("  pip install PyMuPDF Pillow")
        print('  python convertir_pdfs.py "C:\\ruta\\pdfs" "C:\\ruta\\imagenes" --pymupdf')
        sys.exit(1)

    dir_pdf = sys.argv[1]
    dir_img = sys.argv[2]
    usar_pymupdf = "--pymupdf" in sys.argv

    if not os.path.isdir(dir_pdf):
        print(f"❌ La carpeta no existe: {dir_pdf}")
        sys.exit(1)

    if usar_pymupdf:
        convertir_con_pymupdf(dir_pdf, dir_img)
    else:
        convertir_con_pdf2image(dir_pdf, dir_img)

    print("\n✅ Listo. Abre algunas imágenes para verificar que se vean bien.")
