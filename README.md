# Instrumento de Recolección y Análisis — OCR vs. Modelos de Lenguaje Visual en Tickets de Compra Mexicanos

![Python](https://img.shields.io/badge/Python-3.10%2B-blue?logo=python&logoColor=white)
![License](https://img.shields.io/badge/license-MIT-green)
![Status](https://img.shields.io/badge/status-completado-success)
![Tickets](https://img.shields.io/badge/tickets%20anotados-36-informational)

Instrumento académico que compara de forma rigurosa el desempeño de tres sistemas de reconocimiento de texto sobre **tickets de compra mexicanos**: dos sistemas OCR clásicos/neuronales (**Tesseract**, **EasyOCR**) y un modelo de lenguaje visual *OCR-free* (**Donut**, `donut-base-finetuned-cord-v2`). El estudio cubre desde la definición del esquema de anotación (inspirado en CORD, Park et al. 2019) hasta el análisis inferencial no paramétrico con tamaños del efecto e intervalos de confianza por bootstrap.

---

## Hallazgos principales

- **EasyOCR y Tesseract son estadísticamente equivalentes** y ambos superan a **Donut** por un margen muy amplio en CER.
- **Donut sin fine-tuning específico del dominio falla catastróficamente** en tickets en español (CER > 130%), porque el modelo fue afinado sobre CORD (recibos coreanos/japoneses/ingleses).
- El test de **Friedman** confirma diferencias significativas entre los tres sistemas (CER: χ² = 53.40, *p* < 0.001; *W* de Kendall = 0.76 → efecto grande).

### Resultados descriptivos (N = 35 tickets)

| Sistema     | CER media | CER mediana | CER IC 95%          | WER media | WER mediana |
|-------------|-----------|-------------|---------------------|-----------|-------------|
| **Tesseract** | 34.40 %   | 30.93 %     | [28.33, 41.01]      | 81.26 %   | 84.30 %     |
| **EasyOCR**   | **32.16 %** | **28.57 %** | **[27.28, 37.33]**  | 92.95 %   | 96.15 %     |
| **Donut**     | 133.98 %  | 140.36 %    | [123.83, 144.03]    | 93.19 %   | 90.48 %     |

> CER > 100% significa que el sistema produce más errores que caracteres tiene el ground truth (inserciones masivas); es el caso de Donut en este corpus.

### Tests estadísticos

| Métrica | Friedman χ² | *p*-valor | Kendall's *W* | Interpretación |
|---------|-------------|-----------|---------------|----------------|
| CER     | 53.40       | < 0.001   | **0.76**      | Diferencia significativa, **efecto grande** |
| WER     | 7.53        | 0.023     | 0.11          | Diferencia significativa, efecto pequeño |

---

## Visualizaciones

### Distribución de error por sistema

<p align="center">
  <img src="resultados/boxplot_cer.png" alt="Boxplot CER por sistema" width="48%"/>
  <img src="resultados/boxplot_wer.png" alt="Boxplot WER por sistema" width="48%"/>
</p>

### Tiempo de inferencia por ticket

<p align="center">
  <img src="resultados/boxplot_tiempos.png" alt="Boxplot de tiempos de inferencia" width="60%"/>
</p>

### Mapa de calor CER por ticket × sistema

<p align="center">
  <img src="resultados/heatmap_cer.png" alt="Heatmap CER ticket × sistema" width="75%"/>
</p>

### Comparaciones pareadas (Cliff's δ)

<p align="center">
  <img src="resultados/paired_cer.png" alt="Gráfico pareado CER" width="48%"/>
  <img src="resultados/paired_wer.png" alt="Gráfico pareado WER" width="48%"/>
</p>

---

## Metodología

### Diseño
Estudio observacional de **medidas repetidas**: los mismos 36 tickets se procesan con los tres sistemas. Esto controla la variabilidad inter-ticket (legibilidad, iluminación, longitud) y maximiza la potencia estadística.

### Sistemas comparados

| Sistema     | Familia                           | Modelo concreto                          |
|-------------|-----------------------------------|------------------------------------------|
| Tesseract   | OCR clásico + LSTM                | `tesseract 5.x` idioma `spa`             |
| EasyOCR     | OCR neuronal (CRAFT + CRNN)       | `easyocr` con modelos españoles          |
| Donut       | Transformer visual *OCR-free*     | `donut-base-finetuned-cord-v2` (HuggingFace) |

### Anotación
Esquema propio `schema/ticket_schema.json` basado en el formato `gt_parse` de **CORD** (Park et al., 2019) extendido con campos fiscales mexicanos:

- `store_rfc` — RFC del establecimiento
- `iva_price` / `iva_rate` — IVA (16% estándar)
- `ieps_price` — IEPS cuando aplica
- `folio_fiscal` — Folio fiscal SAT

Cada ticket tiene además un `gt_text` con la transcripción **línea por línea** que sirve como referencia para CER/WER.

### Métricas
- **CER** (Character Error Rate) y **WER** (Word Error Rate) con `jiwer`, previa normalización Unicode NFC y colapso de espacios.
- **Tiempo de inferencia** por imagen.

### Inferencia estadística
Al no asumirse normalidad (confirmado con Shapiro-Wilk) y tener medidas repetidas, se aplicó:

1. **Friedman** — test omnibus no paramétrico.
2. **Nemenyi post-hoc** — comparaciones pareadas con control del error familiar.
3. **Kendall's *W*** — tamaño del efecto del omnibus.
4. **Cliff's δ** — tamaño del efecto pareado no paramétrico.
5. **Bootstrap BCa** (10 000 iteraciones) — intervalos de confianza al 95% sobre las medias.

---

## Estructura del repositorio

```
instrumento-ocr-tickets-mx/
├── schema/
│   ├── ticket_schema.json          # Esquema JSON formal (CORD + extensiones MX)
│   └── ejemplo_TICKET_001.json     # Ejemplo completo anotado
├── anotaciones/                    # 36 archivos TICKET_XXX.json (ground truth)
├── imagenes/                       # Solo 3 tickets de muestra por privacidad
├── scripts/
│   ├── validar_anotacion.py        # Valida JSON contra el esquema
│   ├── procesar_tickets.py         # Corre los 3 OCR y calcula CER/WER
│   └── analisis_estadistico.py     # Friedman, Nemenyi, Cliff's δ, BCa
├── resultados/
│   ├── metricas_por_ticket.csv     # Datos crudos (CER/WER/tiempo × sistema)
│   ├── reporte_estadistico.json    # Reporte completo del análisis
│   └── *.png                       # Figuras publicables
├── analisis_estadistico.ipynb      # Notebook con el análisis paso a paso
├── GUIA_PASO_A_PASO.md             # Guía para replicar el estudio
└── README.md
```

> **Nota sobre privacidad:** las imágenes completas de los 36 tickets no se publican. Solo se incluyen `TICKET_001.jpg`, `TICKET_002.jpg` y `TICKET_003.jpg` como muestra del tipo de documento analizado.

---

## Reproducción

### 1. Requisitos del sistema

**Tesseract OCR** (con paquete español):

```bash
# Linux / WSL
sudo apt install tesseract-ocr tesseract-ocr-spa

# Windows
# Descargar: https://github.com/UB-Mannheim/tesseract/wiki
# (marcar "Spanish" en language packs; agregar al PATH)
```

**Dependencias Python** (>= 3.10):

```bash
pip install pytesseract easyocr transformers torch Pillow jiwer \
            numpy scipy pandas matplotlib seaborn jsonschema
```

### 2. Flujo completo

```bash
# a) Validar que cada anotación cumpla el esquema
python scripts/validar_anotacion.py anotaciones/

# b) Procesar los tickets con los 3 sistemas (requiere las imágenes)
python scripts/procesar_tickets.py anotaciones/ imagenes/
#   → genera resultados/metricas_por_ticket.csv

# c) Análisis estadístico con datos reales
python scripts/analisis_estadistico.py --csv resultados/metricas_por_ticket.csv

# o bien, con datos simulados (para pruebas):
python scripts/analisis_estadistico.py --demo
```

Las figuras (`boxplot_*.png`, `heatmap_cer.png`, `paired_*.png`) y el reporte (`reporte_estadistico.json`) se regeneran en `resultados/`.

### 3. Notebook

`analisis_estadistico.ipynb` ejecuta el mismo pipeline paso a paso con explicaciones intermedias, útil para inspección visual y para la sección de resultados de la tesis.

---

## Interpretación (breve)

El resultado más llamativo no es que Tesseract o EasyOCR sean "buenos" —ambos rondan 30% de CER, que en un sistema de producción sería inaceptable— sino que **Donut, siendo el sistema más sofisticado, es el peor por orden de magnitud**. La razón es de diseño: Donut *memoriza* el layout del dataset con el que fue afinado (CORD: recibos mayormente asiáticos e ingleses) y produce alucinaciones estructuradas cuando se le presentan tickets mexicanos cuyo layout, encabezados (`R.F.C.`, `FOLIO FISCAL`), y tipografías térmicas difieren. Es un aviso práctico para quien asume que "modelo grande = mejor": sin fine-tuning en el dominio, un LLM visual puede degradarse por debajo de un OCR clásico de hace una década.

---

## Referencias

- Demšar, J. (2006). *Statistical Comparisons of Classifiers over Multiple Data Sets*. **JMLR**, 7, 1-30.
- Park, S. et al. (2019). *CORD: A Consolidated Receipt Dataset for Post-OCR Parsing*. **NeurIPS Workshop on Document Intelligence**.
- Kim, G. et al. (2022). *OCR-free Document Understanding Transformer*. **ECCV 2022**.
- Friedman, M. (1937). *The use of ranks to avoid the assumption of normality implicit in the analysis of variance*. **JASA**, 32, 675-701.
- Efron, B., & Tibshirani, R. J. (1993). *An Introduction to the Bootstrap*.

---

## Licencia

MIT — ver [LICENSE](LICENSE).
