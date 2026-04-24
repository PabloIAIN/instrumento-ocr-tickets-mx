# Guía Paso a Paso — Instrumento OCR Tickets MX

## Requisitos previos

### Tu computadora necesita tener instalado:

**Python 3.10+** (ya lo tienes si usas Python 3.13 como indica tu protocolo)

**Tesseract OCR** con el paquete de español:
```bash
# Windows (descarga el instalador):
# https://github.com/UB-Mannheim/tesseract/wiki
# Durante la instalación marca "Spanish" en los language packs
# Agrega Tesseract al PATH del sistema

# Linux (Pop!_OS):
sudo apt install tesseract-ocr tesseract-ocr-spa
```

**Librerías de Python** (ejecutar en terminal):
```bash
pip install pytesseract easyocr transformers torch Pillow jiwer numpy scipy pandas matplotlib seaborn
```

> En Pop!_OS agrega `--break-system-packages` al final si te marca error.

---

## Estructura del proyecto

Después de descomprimir el ZIP, crea esta estructura de carpetas:

```
instrumento_ocr_tickets_mx/
├── schema/
│   ├── ticket_schema.json           ← Definición del formato (NO modificar)
│   └── ejemplo_TICKET_001.json      ← Ejemplo de referencia
├── scripts/
│   ├── validar_anotacion.py         ← Validador de anotaciones
│   ├── procesar_tickets.py          ← Procesador OCR
│   └── analisis_estadistico.py      ← Análisis estadístico
├── anotaciones/                     ← TÚ CREAS ESTA CARPETA (aquí van tus JSONs)
├── imagenes/                        ← TÚ CREAS ESTA CARPETA (aquí van tus fotos)
├── resultados/                      ← SE CREA AUTOMÁTICAMENTE al procesar
└── README.md
```

Crea las carpetas que faltan:
```bash
cd instrumento_ocr_tickets_mx
mkdir -p anotaciones imagenes resultados
```

---

## PASO 1: Preparar las imágenes de tus tickets

### 1.1 Fotografiar cada ticket

- Usa tu smartphone con la cámara trasera
- Coloca el ticket sobre una superficie plana y oscura (ej: escritorio)
- Asegúrate de que haya buena iluminación (luz natural o lámpara directa)
- Toma la foto de frente, sin inclinar el teléfono
- Que el ticket ocupe al menos el 70% del encuadre
- Resolución mínima: 300 DPI (cualquier smartphone moderno lo cumple)

### 1.2 Nombrar y organizar las imágenes

Nombra cada imagen con el formato `TICKET_XXX.jpg`:

```
imagenes/
├── TICKET_001.jpg
├── TICKET_002.jpg
├── TICKET_003.jpg
├── ...
└── TICKET_019.jpg
```

> Si ya tienes tus 19 imágenes con otros nombres, renómbralas a este formato.

---

## PASO 2: Anotar cada ticket (crear el ground truth)

Este es el paso más importante y el que más tiempo toma. Por cada ticket necesitas crear un archivo JSON con dos cosas:

1. **gt_parse**: Los campos estructurados (nombre tienda, productos, precios, total, etc.)
2. **gt_text**: La transcripción EXACTA de todo lo que dice el ticket, línea por línea

### 2.1 Cómo anotar un ticket

Abre el archivo `schema/ejemplo_TICKET_001.json` como referencia. Para cada ticket:

1. Abre la imagen del ticket en tu computadora
2. Crea un archivo nuevo: `anotaciones/TICKET_001.json`
3. Copia la estructura del ejemplo y llena los campos

### 2.2 Llenar la sección `metadata`

```json
"metadata": {
    "image_file": "TICKET_001.jpg",
    "capture_date": "2024-11-15",
    "capture_device": "Samsung Galaxy A54",
    "image_resolution_dpi": 300,
    "receipt_type": "conveniencia",
    "receipt_condition": "buena",
    "receipt_print_type": "termico",
    "annotator": "Pablo Iaín Garza García",
    "annotation_date": "2026-04-14"
}
```

Valores posibles para `receipt_type`:
- `"supermercado"` — Soriana, HEB, Walmart, etc.
- `"conveniencia"` — OXXO, 7-Eleven, etc.
- `"restaurante"` — Cualquier lugar de comida
- `"farmacia"` — Farmacias Guadalajara, del Ahorro, etc.
- `"departamental"` — Liverpool, Coppel, etc.
- `"gasolinera"` — Gasolineras
- `"cine"` — Cinépolis, Cinemex, etc.
- `"otro"` — Cualquier otro

Valores posibles para `receipt_condition`:
- `"buena"` — Se lee todo claramente
- `"regular"` — Algunas partes borrosas o desgastadas
- `"mala"` — Muy degradado, difícil de leer

### 2.3 Llenar la sección `gt_parse`

Ve campo por campo lo que aparece en el ticket. Si un campo NO aparece en el ticket, déjalo como string vacío `""`.

**store_info** — Datos de la tienda (aparecen arriba del ticket):
```json
"store_info": {
    "store_name": "CADENA COMERCIAL OXXO S.A. DE C.V.",
    "store_rfc": "CCO8605231N4",
    "store_address": "AV. UNIVERSIDAD 245 COL. CENTRO MONTEMORELOS N.L.",
    "store_phone": "",
    "store_branch": "OXXO UNIVERSIDAD"
}
```

**receipt_info** — Datos del ticket (fecha, hora, folio):
```json
"receipt_info": {
    "date": "15/11/2024",
    "time": "14:32:05",
    "receipt_number": "TK-098234",
    "folio_fiscal": "",
    "cashier": "MARIA G",
    "terminal": "CAJA 02"
}
```

**menu** — Lista de productos. Cada producto es un objeto:
```json
"menu": [
    {
        "group_id": 1,
        "nm": "COCA COLA 600ML",
        "cnt": "2",
        "unitprice": "18.00",
        "price": "36.00",
        "discount": "",
        "sku": "7501055303182"
    },
    {
        "group_id": 2,
        "nm": "SABRITAS ORIGINAL 45G",
        "cnt": "1",
        "unitprice": "22.50",
        "price": "22.50",
        "discount": "",
        "sku": ""
    }
]
```

Notas importantes sobre `menu`:
- `nm`: Escribe el nombre TAL CUAL aparece en el ticket (mayúsculas, abreviaturas, todo)
- `cnt`: Si no aparece cantidad, pon `"1"`
- `unitprice`: Si solo aparece el precio total y no el unitario, déjalo vacío `""`
- `price`: El precio de esa línea (cantidad × unitario). SIEMPRE con dos decimales: `"22.50"` no `"22.5"`
- `discount`: Solo si aparece un descuento en esa línea
- `sku`: Código de barras si aparece. Si no, déjalo vacío
- `group_id`: Número secuencial (1, 2, 3...)

**sub_total** — Subtotal e impuestos:
```json
"sub_total": {
    "subtotal_price": "81.50",
    "iva_price": "13.04",
    "iva_rate": "16%",
    "ieps_price": "",
    "discount_total": "",
    "other_tax": ""
}
```

**total** — Total y pago:
```json
"total": {
    "total_price": "94.54",
    "payment_method": "EFECTIVO",
    "cash_given": "100.00",
    "change": "5.46",
    "card_last_digits": "",
    "total_items": "4"
}
```

### 2.4 Llenar `gt_text` (LA TRANSCRIPCIÓN COMPLETA)

Esta es la parte clave para calcular CER y WER. Debes transcribir EXACTAMENTE lo que dice el ticket, línea por línea, separando cada línea con `\n`.

Reglas:
- Mantén MAYÚSCULAS tal como aparecen
- Mantén abreviaturas tal como aparecen
- Mantén espacios tal como aparecen
- Los separadores (líneas de guiones o asteriscos) van tal cual
- NO corrijas errores de ortografía del ticket
- NO agregues nada que no esté en el ticket

Ejemplo:
```json
"gt_text": "CADENA COMERCIAL OXXO S.A. DE C.V.\nCCO8605231N4\nAV. UNIVERSIDAD 245\nCOL. CENTRO MONTEMORELOS N.L.\nOXXO UNIVERSIDAD\nCAJA 02\n15/11/2024 14:32:05\nCAJERO: MARIA G\nTK-098234\n----------------------------------------\n2 COCA COLA 600ML          $36.00\n1 SABRITAS ORIGINAL 45G    $22.50\n----------------------------------------\nSUBTOTAL                   $81.50\nIVA 16%                    $13.04\n----------------------------------------\nTOTAL                      $94.54\nEFECTIVO                  $100.00\nCAMBIO                      $5.46\n----------------------------------------\n***GRACIAS POR SU COMPRA***"
```

> **Tip**: Abre la imagen al lado de tu editor de texto y ve transcribiendo línea por línea. Toma aproximadamente 5-10 minutos por ticket.

### 2.5 Repetir para los 19 tickets

Al terminar deberías tener:
```
anotaciones/
├── TICKET_001.json
├── TICKET_002.json
├── ...
└── TICKET_019.json
```

---

## PASO 3: Validar las anotaciones

Antes de procesar, verifica que todos tus JSONs estén correctos:

```bash
cd instrumento_ocr_tickets_mx
python scripts/validar_anotacion.py anotaciones/
```

Verás algo como:
```
============================================================
VALIDACIÓN DE ANOTACIONES - INSTRUMENTO OCR TICKETS MX
============================================================

✅ VÁLIDO — TICKET_001.json
  ID: TICKET_001 | Tipo: conveniencia | Productos: 3 | Total: 94.54

✅ VÁLIDO — TICKET_002.json
  ID: TICKET_002 | Tipo: supermercado | Productos: 8 | Total: 345.20

❌ INVÁLIDO — TICKET_003.json
  ⛔ COHERENCIA: subtotal(200.00) + IVA(32.00) = 232.00 ≠ total(230.00)

============================================================
RESUMEN: 18/19 válidos, 1 con errores
============================================================
```

Si hay errores:
- **COHERENCIA**: Revisa que los números cuadren (subtotal + IVA = total)
- **FALTA campo**: Agrega el campo que falta al JSON
- **JSON inválido**: Revisa comas, llaves, comillas en el archivo

Para guardar un reporte detallado:
```bash
python scripts/validar_anotacion.py anotaciones/ --reporte reporte_validacion.json
```

> **No continues al Paso 4 hasta que TODOS los archivos sean válidos.**

---

## PASO 4: Procesar los tickets con los 3 sistemas OCR

```bash
python scripts/procesar_tickets.py anotaciones/ imagenes/
```

Esto va a:
1. Cargar Tesseract, EasyOCR y Donut (Donut tarda unos minutos la primera vez)
2. Procesar cada imagen con los 3 sistemas
3. Calcular CER y WER por ticket comparando contra tu gt_text
4. Guardar todo en `resultados/`

La salida se ve así:
```
📂 Encontrados 19 archivos de anotación

🔧 Inicializando modelos OCR...
  ✅ Tesseract disponible
  ⏳ Cargando EasyOCR (español)...
  ✅ EasyOCR listo
  ⏳ Cargando Donut (puede tardar)...
  ✅ Donut listo

🔄 Procesando TICKET_001...
  Tesseract: CER=4.23%, WER=8.10%, t=1.2s
  EasyOCR:   CER=3.88%, WER=7.50%, t=14.3s
  Donut:     CER=15.40%, WER=5.20%, t=16.8s

🔄 Procesando TICKET_002...
...

💾 Métricas guardadas en: resultados/metricas_por_ticket.csv
```

Archivos generados:
```
resultados/
├── metricas_por_ticket.csv          ← Tabla con CER/WER por ticket y sistema
└── salidas_ocr/
    ├── TICKET_001_tesseract.txt     ← Texto crudo que Tesseract reconoció
    ├── TICKET_001_easyocr.txt       ← Texto crudo que EasyOCR reconoció
    ├── TICKET_001_donut.txt         ← Texto crudo que Donut reconoció
    ├── TICKET_002_tesseract.txt
    └── ...
```

> **Tiempo estimado**: Aproximadamente 1-2 minutos por ticket (30-40 minutos total para 19 tickets).

> **Si no tienes GPU**: Donut será lento en CPU (~15-20 segundos por ticket). Es normal y es una de las limitaciones documentadas en tu protocolo.

---

## PASO 5: Ejecutar el análisis estadístico

```bash
python scripts/analisis_estadistico.py --demo
```

> Nota: Por ahora usa `--demo` que genera datos simulados basados en tus resultados preliminares. Cuando tengas los datos reales del Paso 4, modificaremos el script para leer tu CSV directamente.

Esto ejecuta automáticamente:
1. **Shapiro-Wilk** — Verifica si los datos son normales (spoiler: probablemente no)
2. **Test de Friedman** — Prueba si hay diferencia significativa entre los 3 sistemas
3. **Nemenyi post-hoc** — Identifica cuáles pares de sistemas son diferentes
4. **Cliff's delta** — Mide qué TAN grande es la diferencia
5. **Bootstrap CI** — Intervalos de confianza para cada sistema

Archivos generados:
```
resultados_analisis/
├── reporte_estadistico.json         ← Todos los números para tu protocolo
└── graficas/
    ├── boxplot_cer.png              ← Distribución de CER por sistema
    ├── boxplot_wer.png              ← Distribución de WER por sistema
    ├── heatmap_cer.png              ← CER ticket por ticket
    ├── heatmap_wer.png              ← WER ticket por ticket
    ├── paired_cer.png               ← Líneas pareadas (cada ticket)
    ├── paired_wer.png
    └── resumen_tests.png            ← Tabla de resultados estadísticos
```

---

## PASO 6: Interpretar resultados para tu protocolo

Abre `resultados_analisis/reporte_estadistico.json`. Los datos clave que necesitas para tu documento:

### Para la sección "Análisis de Datos":

- **Friedman χ²** y **p-valor**: Si p < 0.05, hay diferencia significativa entre sistemas
- **Kendall's W**: Tamaño del efecto global (0-1, mayor = diferencia más fuerte)
- **Nemenyi**: Qué pares específicos son diferentes (Tesseract vs Donut, etc.)
- **Cliff's delta**: Magnitud del efecto por par (negligible/pequeño/mediano/grande)

### Para la sección "Resultados":

Usa las gráficas generadas. Insértalas directamente en tu documento Word.

### Para la sección "Hipótesis":

Reemplaza tu criterio actual ("rechazar si diferencia >20%") con:
> "Se rechaza H₀ si el test de Friedman arroja p < 0.05. Las comparaciones post-hoc se realizan con el test de Nemenyi."

---

## Resumen de comandos

```bash
# 1. Crear carpetas
mkdir -p anotaciones imagenes resultados

# 2. Validar anotaciones
python scripts/validar_anotacion.py anotaciones/

# 3. Procesar tickets
python scripts/procesar_tickets.py anotaciones/ imagenes/

# 4. Análisis estadístico
python scripts/analisis_estadistico.py --demo

# Extra: Validar un solo archivo
python scripts/validar_anotacion.py anotaciones/TICKET_001.json
```

---

## Errores comunes y soluciones

| Error | Solución |
|-------|----------|
| `pytesseract.TesseractNotFoundError` | Instalar Tesseract y agregarlo al PATH |
| `ModuleNotFoundError: No module named 'easyocr'` | `pip install easyocr` |
| `CUDA not available` | Es normal si no tienes GPU. Donut funciona en CPU, solo más lento |
| `JSON inválido` | Revisa comas faltantes, comillas sin cerrar, o llaves desbalanceadas |
| `Imagen no encontrada` | Verificar que el nombre en `metadata.image_file` coincida con el archivo real |
| `gt_text vacío` | No olvidar llenar la transcripción completa del ticket |

---

## Tiempo estimado total

| Actividad | Tiempo |
|-----------|--------|
| Renombrar/organizar imágenes | 15 min |
| Anotar 19 tickets (5-10 min c/u) | 2-3 horas |
| Validar anotaciones + corregir errores | 30 min |
| Procesar con OCR | 30-40 min |
| Análisis estadístico | 2 min |
| **Total** | **~4 horas** |
