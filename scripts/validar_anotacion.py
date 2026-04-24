#!/usr/bin/env python3
"""
validar_anotacion.py
====================
Valida archivos JSON de anotación contra el esquema del instrumento.
Verifica: estructura, campos requeridos, coherencia financiera y completitud.

Uso:
    python validar_anotacion.py <archivo.json>
    python validar_anotacion.py <directorio/>        # Valida todos los JSON del directorio
    python validar_anotacion.py <directorio/> --reporte reporte_validacion.json
"""

import json
import sys
import os
import re
import glob
from pathlib import Path
from datetime import datetime


# ============================================================
# CONFIGURACIÓN
# ============================================================

MARGEN_ERROR_FINANCIERO = 0.05  # Tolerancia en pesos para validación subtotal + IVA = total
TASA_IVA_MEXICO = 0.16

TIPOS_ESTABLECIMIENTO = [
    "supermercado", "conveniencia", "restaurante", "farmacia",
    "departamental", "gasolinera", "cine", "otro"
]
CONDICIONES = ["buena", "regular", "mala"]
TIPOS_IMPRESION = ["termico", "tinta", "laser"]
PATRON_TICKET_ID = re.compile(r"^TICKET_\d{3}$")


# ============================================================
# FUNCIONES DE VALIDACIÓN
# ============================================================

def validar_estructura_basica(data: dict) -> list:
    """Verifica que existan los campos raíz requeridos."""
    errores = []
    campos_requeridos = ["ticket_id", "metadata", "gt_parse", "gt_text"]
    for campo in campos_requeridos:
        if campo not in data:
            errores.append(f"FALTA campo raíz requerido: '{campo}'")
    return errores


def validar_ticket_id(data: dict) -> list:
    """Verifica formato del ticket_id."""
    errores = []
    tid = data.get("ticket_id", "")
    if not PATRON_TICKET_ID.match(tid):
        errores.append(
            f"ticket_id '{tid}' no sigue el formato TICKET_XXX (ej: TICKET_001)"
        )
    return errores


def validar_metadata(meta: dict) -> list:
    """Verifica campos de metadata."""
    errores = []
    requeridos = [
        "image_file", "capture_date", "capture_device",
        "image_resolution_dpi", "receipt_type", "receipt_condition"
    ]
    for campo in requeridos:
        if campo not in meta:
            errores.append(f"FALTA en metadata: '{campo}'")

    # Validar fecha de captura
    fecha = meta.get("capture_date", "")
    if fecha:
        try:
            datetime.strptime(fecha, "%Y-%m-%d")
        except ValueError:
            errores.append(f"capture_date '{fecha}' no es formato ISO 8601 (YYYY-MM-DD)")

    # Validar resolución
    dpi = meta.get("image_resolution_dpi", 0)
    if isinstance(dpi, int) and dpi < 300:
        errores.append(f"image_resolution_dpi={dpi} es menor al mínimo de 300 DPI")

    # Validar enums
    rt = meta.get("receipt_type", "")
    if rt and rt not in TIPOS_ESTABLECIMIENTO:
        errores.append(
            f"receipt_type '{rt}' no es válido. Opciones: {TIPOS_ESTABLECIMIENTO}"
        )

    rc = meta.get("receipt_condition", "")
    if rc and rc not in CONDICIONES:
        errores.append(f"receipt_condition '{rc}' no es válido. Opciones: {CONDICIONES}")

    rp = meta.get("receipt_print_type", "")
    if rp and rp not in TIPOS_IMPRESION:
        errores.append(
            f"receipt_print_type '{rp}' no es válido. Opciones: {TIPOS_IMPRESION}"
        )

    return errores


def _parse_precio(valor: str) -> float | None:
    """Intenta parsear un string de precio a float."""
    if not valor or not valor.strip():
        return None
    limpio = valor.replace("$", "").replace(",", "").strip()
    try:
        return float(limpio)
    except ValueError:
        return None


def validar_gt_parse(gt: dict) -> list:
    """Verifica la estructura de gt_parse y coherencia financiera."""
    errores = []

    # Verificar secciones requeridas
    secciones = ["store_info", "receipt_info", "menu", "sub_total", "total"]
    for sec in secciones:
        if sec not in gt:
            errores.append(f"FALTA en gt_parse: '{sec}'")

    # Verificar que menu tenga al menos un item
    menu = gt.get("menu", [])
    if not isinstance(menu, list):
        errores.append("'menu' debe ser un array/lista")
    elif len(menu) == 0:
        errores.append("'menu' está vacío - debe tener al menos un producto")
    else:
        for i, item in enumerate(menu):
            if "nm" not in item:
                errores.append(f"menu[{i}]: FALTA campo 'nm' (nombre del producto)")
            if "price" not in item:
                errores.append(f"menu[{i}]: FALTA campo 'price'")
            # Validar que price sea parseable
            precio = _parse_precio(item.get("price", ""))
            if item.get("price") and precio is None:
                errores.append(
                    f"menu[{i}]: price '{item['price']}' no es un número válido"
                )

    # Verificar total requerido
    total_sec = gt.get("total", {})
    if "total_price" not in total_sec:
        errores.append("FALTA en total: 'total_price'")

    # ============================================================
    # COHERENCIA FINANCIERA
    # ============================================================
    sub = gt.get("sub_total", {})
    subtotal = _parse_precio(sub.get("subtotal_price", ""))
    iva = _parse_precio(sub.get("iva_price", ""))
    total = _parse_precio(total_sec.get("total_price", ""))

    # Verificar suma de productos = subtotal
    if menu and subtotal is not None:
        suma_productos = 0
        for item in menu:
            p = _parse_precio(item.get("price", ""))
            if p is not None:
                suma_productos += p
        # Considerar descuentos
        descuento_total = _parse_precio(sub.get("discount_total", "")) or 0
        suma_neta = suma_productos - descuento_total

        if abs(suma_neta - subtotal) > MARGEN_ERROR_FINANCIERO:
            errores.append(
                f"COHERENCIA: Suma de productos ({suma_neta:.2f}) "
                f"≠ subtotal ({subtotal:.2f}) "
                f"[diferencia: {abs(suma_neta - subtotal):.2f}]"
            )

    # Verificar subtotal + IVA = total
    if subtotal is not None and iva is not None and total is not None:
        ieps = _parse_precio(sub.get("ieps_price", "")) or 0
        otros = _parse_precio(sub.get("other_tax", "")) or 0
        esperado = subtotal + iva + ieps + otros
        if abs(esperado - total) > MARGEN_ERROR_FINANCIERO:
            errores.append(
                f"COHERENCIA: subtotal({subtotal:.2f}) + IVA({iva:.2f}) "
                f"+ IEPS({ieps:.2f}) + otros({otros:.2f}) = {esperado:.2f} "
                f"≠ total({total:.2f}) "
                f"[diferencia: {abs(esperado - total):.2f}]"
            )

    # Verificar tasa IVA razonable
    if subtotal is not None and iva is not None and subtotal > 0:
        tasa_real = iva / subtotal
        if abs(tasa_real - TASA_IVA_MEXICO) > 0.02:  # tolerancia del 2%
            errores.append(
                f"ADVERTENCIA: Tasa IVA calculada ({tasa_real:.2%}) "
                f"difiere del 16% estándar"
            )

    return errores


def validar_gt_text(gt_text: str) -> list:
    """Verifica que gt_text tenga contenido razonable."""
    errores = []
    if not gt_text or not gt_text.strip():
        errores.append("gt_text está vacío")
        return errores

    lineas = gt_text.strip().split("\n")
    if len(lineas) < 5:
        errores.append(
            f"gt_text tiene solo {len(lineas)} líneas - un ticket típico tiene al menos 10"
        )

    num_caracteres = len(gt_text.strip())
    if num_caracteres < 50:
        errores.append(
            f"gt_text tiene solo {num_caracteres} caracteres - parece incompleto"
        )

    return errores


def validar_archivo(filepath: str) -> dict:
    """Ejecuta todas las validaciones sobre un archivo JSON."""
    resultado = {
        "archivo": os.path.basename(filepath),
        "valido": True,
        "errores": [],
        "advertencias": [],
        "resumen": {}
    }

    # Cargar JSON
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)
    except json.JSONDecodeError as e:
        resultado["valido"] = False
        resultado["errores"].append(f"JSON inválido: {e}")
        return resultado
    except Exception as e:
        resultado["valido"] = False
        resultado["errores"].append(f"Error al leer archivo: {e}")
        return resultado

    # Ejecutar validaciones
    todos_errores = []
    todos_errores.extend(validar_estructura_basica(data))
    todos_errores.extend(validar_ticket_id(data))

    if "metadata" in data:
        todos_errores.extend(validar_metadata(data["metadata"]))

    if "gt_parse" in data:
        todos_errores.extend(validar_gt_parse(data["gt_parse"]))

    if "gt_text" in data:
        todos_errores.extend(validar_gt_text(data["gt_text"]))

    # Separar errores de advertencias
    for err in todos_errores:
        if err.startswith("ADVERTENCIA:"):
            resultado["advertencias"].append(err)
        else:
            resultado["errores"].append(err)

    resultado["valido"] = len(resultado["errores"]) == 0

    # Resumen
    if "gt_parse" in data:
        menu = data["gt_parse"].get("menu", [])
        resultado["resumen"] = {
            "ticket_id": data.get("ticket_id", "N/A"),
            "tipo": data.get("metadata", {}).get("receipt_type", "N/A"),
            "condicion": data.get("metadata", {}).get("receipt_condition", "N/A"),
            "num_productos": len(menu),
            "total": data["gt_parse"].get("total", {}).get("total_price", "N/A"),
            "lineas_gt_text": len(data.get("gt_text", "").split("\n"))
        }

    return resultado


# ============================================================
# MAIN
# ============================================================

def main():
    if len(sys.argv) < 2:
        print("Uso:")
        print("  python validar_anotacion.py <archivo.json>")
        print("  python validar_anotacion.py <directorio/>")
        print("  python validar_anotacion.py <directorio/> --reporte salida.json")
        sys.exit(1)

    ruta = sys.argv[1]
    guardar_reporte = False
    ruta_reporte = "reporte_validacion.json"

    if "--reporte" in sys.argv:
        idx = sys.argv.index("--reporte")
        if idx + 1 < len(sys.argv):
            ruta_reporte = sys.argv[idx + 1]
        guardar_reporte = True

    # Determinar archivos a procesar
    archivos = []
    if os.path.isfile(ruta):
        archivos = [ruta]
    elif os.path.isdir(ruta):
        archivos = sorted(glob.glob(os.path.join(ruta, "*.json")))
        # Excluir el schema
        archivos = [a for a in archivos if "schema" not in os.path.basename(a).lower()]
    else:
        print(f"Error: '{ruta}' no es un archivo ni directorio válido")
        sys.exit(1)

    if not archivos:
        print(f"No se encontraron archivos JSON en '{ruta}'")
        sys.exit(1)

    # Procesar
    resultados = []
    total_validos = 0
    total_errores = 0

    print("=" * 60)
    print("VALIDACIÓN DE ANOTACIONES - INSTRUMENTO OCR TICKETS MX")
    print("=" * 60)

    for archivo in archivos:
        resultado = validar_archivo(archivo)
        resultados.append(resultado)

        estado = "✅ VÁLIDO" if resultado["valido"] else "❌ INVÁLIDO"
        print(f"\n{estado} — {resultado['archivo']}")

        if resultado["resumen"]:
            r = resultado["resumen"]
            print(f"  ID: {r['ticket_id']} | Tipo: {r['tipo']} | "
                  f"Productos: {r['num_productos']} | Total: {r['total']}")

        for err in resultado["errores"]:
            print(f"  ⛔ {err}")
        for adv in resultado["advertencias"]:
            print(f"  ⚠️  {adv}")

        if resultado["valido"]:
            total_validos += 1
        else:
            total_errores += 1

    # Resumen final
    print("\n" + "=" * 60)
    print(f"RESUMEN: {total_validos}/{len(archivos)} válidos, "
          f"{total_errores} con errores")
    print("=" * 60)

    # Guardar reporte
    if guardar_reporte:
        reporte = {
            "fecha_validacion": datetime.now().isoformat(),
            "total_archivos": len(archivos),
            "validos": total_validos,
            "con_errores": total_errores,
            "resultados": resultados
        }
        with open(ruta_reporte, "w", encoding="utf-8") as f:
            json.dump(reporte, f, ensure_ascii=False, indent=2)
        print(f"\nReporte guardado en: {ruta_reporte}")

    sys.exit(0 if total_errores == 0 else 1)


if __name__ == "__main__":
    main()
