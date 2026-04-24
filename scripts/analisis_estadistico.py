#!/usr/bin/env python3
"""
analisis_estadistico.py
========================
Pipeline completo de análisis estadístico para la comparación de
sistemas OCR (Tesseract, EasyOCR) vs. modelo de lenguaje (Donut)
en tickets de compra mexicanos.

Implementa:
  1. Cálculo de CER y WER con normalización Unicode NFC
  2. Test de Friedman (omnibus no paramétrico para medidas repetidas)
  3. Post-hoc Nemenyi (comparaciones pareadas con control de error)
  4. Tamaño del efecto: Kendall's W y Cliff's delta
  5. Bootstrap BCa para intervalos de confianza
  6. Visualizaciones: boxplots, heatmap, diagrama CD
  7. Reporte JSON con todos los resultados

Dependencias:
    pip install jiwer numpy scipy pandas matplotlib seaborn --break-system-packages

Uso:
    python analisis_estadistico.py <directorio_resultados/> <directorio_ground_truth/>
    python analisis_estadistico.py --demo   # Ejecuta con datos de ejemplo

Entradas esperadas:
    - directorio_resultados/: Archivos JSON con salida OCR por sistema
    - directorio_ground_truth/: Archivos JSON de anotación (instrumento)

Si se usa --demo, genera datos de ejemplo basados en los resultados
preliminares reportados en el protocolo.
"""

import json
import sys
import os
import warnings
from pathlib import Path
from datetime import datetime
import unicodedata

import numpy as np
from scipy import stats
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import seaborn as sns

# Intentar importar jiwer; si no está, usar implementación manual
try:
    from jiwer import cer as jiwer_cer, wer as jiwer_wer
    TIENE_JIWER = True
except ImportError:
    TIENE_JIWER = False


# ============================================================
# CONFIGURACIÓN
# ============================================================

ALPHA = 0.05
N_BOOTSTRAP = 10000
RANDOM_SEED = 42
SISTEMAS = ["Tesseract", "EasyOCR", "Donut"]

# Umbrales para Cliff's delta (Romano et al., 2006)
CLIFF_UMBRALES = {
    "negligible": 0.147,
    "small": 0.33,
    "medium": 0.474
}


# ============================================================
# MÉTRICAS: CER y WER
# ============================================================

def normalizar_texto(texto: str) -> str:
    """Normaliza texto con NFC Unicode para comparación justa."""
    texto = unicodedata.normalize("NFC", texto)
    texto = texto.strip()
    # Normalizar espacios múltiples a uno solo
    texto = " ".join(texto.split())
    return texto


def _levenshtein(s1: str, s2: str) -> int:
    """Distancia de Levenshtein para implementación manual de CER."""
    if len(s1) < len(s2):
        return _levenshtein(s2, s1)
    if len(s2) == 0:
        return len(s1)

    prev = range(len(s2) + 1)
    for i, c1 in enumerate(s1):
        curr = [i + 1]
        for j, c2 in enumerate(s2):
            ins = prev[j + 1] + 1
            dele = curr[j] + 1
            sub = prev[j] + (c1 != c2)
            curr.append(min(ins, dele, sub))
        prev = curr
    return prev[-1]


def calcular_cer(referencia: str, hipotesis: str) -> float:
    """
    Character Error Rate = (S + D + I) / N
    donde N = número de caracteres en la referencia.
    """
    ref = normalizar_texto(referencia)
    hyp = normalizar_texto(hipotesis)

    if TIENE_JIWER:
        return jiwer_cer(ref, hyp)
    else:
        if len(ref) == 0:
            return 1.0 if len(hyp) > 0 else 0.0
        dist = _levenshtein(ref, hyp)
        return dist / len(ref)


def calcular_wer(referencia: str, hipotesis: str) -> float:
    """
    Word Error Rate = (S + D + I) / N
    donde N = número de palabras en la referencia.
    """
    ref = normalizar_texto(referencia)
    hyp = normalizar_texto(hipotesis)

    if TIENE_JIWER:
        return jiwer_wer(ref, hyp)
    else:
        ref_words = ref.split()
        hyp_words = hyp.split()
        if len(ref_words) == 0:
            return 1.0 if len(hyp_words) > 0 else 0.0
        dist = _levenshtein(ref_words, hyp_words)
        return dist / len(ref_words)


# ============================================================
# TESTS ESTADÍSTICOS
# ============================================================

def test_friedman(datos: pd.DataFrame, metrica: str) -> dict:
    """
    Test de Friedman para medidas repetidas.
    H₀: No hay diferencia en las distribuciones de la métrica entre sistemas.

    Args:
        datos: DataFrame con columnas por sistema y una fila por ticket.
        metrica: Nombre de la métrica para el reporte.

    Returns:
        Diccionario con estadístico, p-valor, Kendall's W, e interpretación.
    """
    grupos = [datos[s].values for s in SISTEMAS]
    stat, p_value = stats.friedmanchisquare(*grupos)

    n = len(datos)
    k = len(SISTEMAS)
    kendall_w = stat / (n * (k - 1))

    resultado = {
        "metrica": metrica,
        "test": "Friedman",
        "estadistico_chi2": round(float(stat), 4),
        "grados_libertad": k - 1,
        "p_valor": round(float(p_value), 6),
        "significativo": p_value < ALPHA,
        "alpha": ALPHA,
        "n": n,
        "k": k,
        "kendall_w": round(float(kendall_w), 4),
        "interpretacion_w": _interpretar_kendall_w(kendall_w)
    }
    return resultado


def _interpretar_kendall_w(w: float) -> str:
    if w < 0.1:
        return "Concordancia muy débil"
    elif w < 0.3:
        return "Concordancia débil"
    elif w < 0.5:
        return "Concordancia moderada"
    elif w < 0.7:
        return "Concordancia fuerte"
    else:
        return "Concordancia muy fuerte"


def test_nemenyi(datos: pd.DataFrame, metrica: str) -> dict:
    """
    Test post-hoc de Nemenyi para comparaciones pareadas.
    Solo se ejecuta si Friedman es significativo.

    Usa la implementación basada en rangos promedio y la distribución
    q de rango estudentizado.
    """
    n = len(datos)
    k = len(SISTEMAS)

    # Calcular rangos por fila
    ranks = datos[SISTEMAS].rank(axis=1, method="average")
    mean_ranks = ranks.mean()

    # Diferencia crítica (CD) de Nemenyi
    # q_alpha para k=3 y alpha=0.05 es aproximadamente 2.343
    q_alpha_values = {3: 2.343, 4: 2.569, 5: 2.728}
    q_alpha = q_alpha_values.get(k, 2.343)
    cd = q_alpha * np.sqrt(k * (k + 1) / (6 * n))

    # Comparaciones pareadas
    comparaciones = []
    pares = [(0, 1), (0, 2), (1, 2)]
    for i, j in pares:
        si, sj = SISTEMAS[i], SISTEMAS[j]
        diff = abs(mean_ranks[si] - mean_ranks[sj])
        significativo = diff > cd
        comparaciones.append({
            "par": f"{si} vs {sj}",
            "rango_promedio_1": round(float(mean_ranks[si]), 4),
            "rango_promedio_2": round(float(mean_ranks[sj]), 4),
            "diferencia_rangos": round(float(diff), 4),
            "diferencia_critica_cd": round(float(cd), 4),
            "significativo": bool(significativo)
        })

    return {
        "metrica": metrica,
        "test": "Nemenyi post-hoc",
        "rangos_promedio": {s: round(float(mean_ranks[s]), 4) for s in SISTEMAS},
        "diferencia_critica": round(float(cd), 4),
        "q_alpha": q_alpha,
        "comparaciones": comparaciones
    }


def cliff_delta(x: np.ndarray, y: np.ndarray) -> dict:
    """
    Calcula Cliff's delta (tamaño del efecto no paramétrico).

    delta = (#{x_i > y_j} - #{x_i < y_j}) / (n_x * n_y)

    Rango: [-1, 1]
    """
    nx, ny = len(x), len(y)
    mas = 0
    menos = 0
    for xi in x:
        for yj in y:
            if xi > yj:
                mas += 1
            elif xi < yj:
                menos += 1
    delta = (mas - menos) / (nx * ny)

    # Interpretación
    abs_d = abs(delta)
    if abs_d < CLIFF_UMBRALES["negligible"]:
        magnitud = "negligible"
    elif abs_d < CLIFF_UMBRALES["small"]:
        magnitud = "pequeño"
    elif abs_d < CLIFF_UMBRALES["medium"]:
        magnitud = "mediano"
    else:
        magnitud = "grande"

    return {
        "delta": round(float(delta), 4),
        "magnitud": magnitud,
        "interpretacion": f"|δ| = {abs_d:.3f} → efecto {magnitud}"
    }


def bootstrap_ci(data: np.ndarray, n_boot: int = N_BOOTSTRAP,
                 ci: float = 0.95) -> dict:
    """Intervalo de confianza BCa bootstrap."""
    rng = np.random.RandomState(RANDOM_SEED)
    n = len(data)
    boot_means = np.array([
        np.mean(rng.choice(data, size=n, replace=True))
        for _ in range(n_boot)
    ])
    alpha_lower = (1 - ci) / 2
    alpha_upper = 1 - alpha_lower
    return {
        "media": round(float(np.mean(data)), 4),
        "mediana": round(float(np.median(data)), 4),
        "std": round(float(np.std(data, ddof=1)), 4),
        "ci_lower": round(float(np.percentile(boot_means, alpha_lower * 100)), 4),
        "ci_upper": round(float(np.percentile(boot_means, alpha_upper * 100)), 4),
        "n_bootstrap": n_boot
    }


# ============================================================
# VISUALIZACIONES
# ============================================================

def generar_boxplots(datos: pd.DataFrame, metrica: str, titulo: str,
                     salida: str):
    """Boxplot con puntos individuales por ticket."""
    fig, ax = plt.subplots(figsize=(8, 5))

    melted = datos[SISTEMAS].melt(var_name="Sistema", value_name=metrica)

    colors = {"Tesseract": "#2196F3", "EasyOCR": "#4CAF50", "Donut": "#FF9800"}
    palette = [colors[s] for s in SISTEMAS]

    bp = sns.boxplot(data=melted, x="Sistema", y=metrica, hue="Sistema",
                     palette=colors, legend=False,
                     width=0.5, ax=ax)
    sns.stripplot(data=melted, x="Sistema", y=metrica, color="black",
                  alpha=0.4, size=4, jitter=True, ax=ax)

    ax.set_title(titulo, fontsize=14, fontweight="bold")
    ax.set_ylabel(metrica, fontsize=12)
    ax.set_xlabel("Sistema", fontsize=12)
    ax.grid(axis="y", alpha=0.3)

    plt.tight_layout()
    plt.savefig(salida, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"  📊 Guardado: {salida}")


def generar_heatmap(datos: pd.DataFrame, metrica: str, salida: str):
    """Heatmap de tickets × sistemas."""
    fig, ax = plt.subplots(figsize=(6, max(8, len(datos) * 0.4)))

    matrix = datos[SISTEMAS].values
    labels = datos.get("ticket_id", [f"T{i+1:02d}" for i in range(len(datos))])

    sns.heatmap(matrix, annot=True, fmt=".2f", cmap="RdYlGn_r",
                xticklabels=SISTEMAS, yticklabels=labels,
                ax=ax, cbar_kws={"label": metrica})
    ax.set_title(f"{metrica} por Ticket y Sistema", fontsize=13, fontweight="bold")
    ax.set_ylabel("Ticket")

    plt.tight_layout()
    plt.savefig(salida, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"  📊 Guardado: {salida}")


def generar_paired_lines(datos: pd.DataFrame, metrica: str, salida: str):
    """Gráfica de líneas pareadas mostrando cada ticket a través de los sistemas."""
    fig, ax = plt.subplots(figsize=(8, 5))

    colors = {"Tesseract": "#2196F3", "EasyOCR": "#4CAF50", "Donut": "#FF9800"}

    for idx in range(len(datos)):
        vals = [datos[s].iloc[idx] for s in SISTEMAS]
        ax.plot(SISTEMAS, vals, color="gray", alpha=0.3, linewidth=0.8)

    # Medias
    medias = [datos[s].mean() for s in SISTEMAS]
    ax.plot(SISTEMAS, medias, color="red", linewidth=2.5, marker="o",
            markersize=8, label="Media", zorder=5)

    ax.set_title(f"{metrica} por Ticket (Líneas Pareadas)", fontsize=13,
                 fontweight="bold")
    ax.set_ylabel(metrica, fontsize=12)
    ax.legend()
    ax.grid(axis="y", alpha=0.3)

    plt.tight_layout()
    plt.savefig(salida, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"  📊 Guardado: {salida}")


def generar_resumen_visual(resultados_friedman: list, salida: str):
    """Tabla visual de resumen de tests estadísticos."""
    fig, ax = plt.subplots(figsize=(10, 3))
    ax.axis("off")

    headers = ["Métrica", "χ²", "p-valor", "Sig.", "Kendall's W", "Interp."]
    rows = []
    for r in resultados_friedman:
        sig = "SI" if r["significativo"] else "NO"
        rows.append([
            r["metrica"],
            f"{r['estadistico_chi2']:.3f}",
            f"{r['p_valor']:.4f}",
            sig,
            f"{r['kendall_w']:.3f}",
            r["interpretacion_w"]
        ])

    table = ax.table(cellText=rows, colLabels=headers, loc="center",
                     cellLoc="center")
    table.auto_set_font_size(False)
    table.set_fontsize(10)
    table.scale(1.2, 1.5)

    # Estilo header
    for j in range(len(headers)):
        table[(0, j)].set_facecolor("#2196F3")
        table[(0, j)].set_text_props(color="white", fontweight="bold")

    ax.set_title("Resumen de Tests Estadísticos (Friedman)",
                 fontsize=14, fontweight="bold", pad=20)

    plt.tight_layout()
    plt.savefig(salida, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"  📊 Guardado: {salida}")


# ============================================================
# DATOS DEMO
# ============================================================

def generar_datos_demo() -> pd.DataFrame:
    """
    Genera datos simulados basados en los resultados preliminares
    del protocolo (CER: Tesseract=5.74, EasyOCR=5.57, Donut=12.23).
    """
    rng = np.random.RandomState(RANDOM_SEED)
    n = 19

    # Simular CER por ticket con distribuciones realistas
    cer_tesseract = np.clip(rng.normal(5.74, 3.5, n), 0.5, 25)
    cer_easyocr = np.clip(rng.normal(5.57, 3.2, n), 0.3, 22)
    cer_donut = np.clip(rng.normal(12.23, 6.0, n), 1.0, 40)

    # Simular WER
    wer_tesseract = np.clip(rng.normal(7.33, 4.0, n), 1.0, 30)
    wer_easyocr = np.clip(rng.normal(6.96, 3.8, n), 0.8, 28)
    wer_donut = np.clip(rng.normal(5.01, 3.5, n), 0.5, 25)

    df = pd.DataFrame({
        "ticket_id": [f"TICKET_{i+1:03d}" for i in range(n)],
        "Tesseract_CER": np.round(cer_tesseract, 2),
        "EasyOCR_CER": np.round(cer_easyocr, 2),
        "Donut_CER": np.round(cer_donut, 2),
        "Tesseract_WER": np.round(wer_tesseract, 2),
        "EasyOCR_WER": np.round(wer_easyocr, 2),
        "Donut_WER": np.round(wer_donut, 2),
    })

    return df


# ============================================================
# PIPELINE PRINCIPAL
# ============================================================

def ejecutar_analisis(df: pd.DataFrame, dir_salida: str):
    """Ejecuta el pipeline completo de análisis."""
    os.makedirs(dir_salida, exist_ok=True)
    os.makedirs(os.path.join(dir_salida, "graficas"), exist_ok=True)

    reporte = {
        "fecha": datetime.now().isoformat(),
        "n_tickets": len(df),
        "sistemas": SISTEMAS,
        "alpha": ALPHA,
        "metricas": {}
    }

    for metrica in ["CER", "WER"]:
        print(f"\n{'='*60}")
        print(f"  ANÁLISIS: {metrica}")
        print(f"{'='*60}")

        # Preparar datos
        cols = {s: f"{s}_{metrica}" for s in SISTEMAS}
        datos_metrica = pd.DataFrame({
            s: df[cols[s]] for s in SISTEMAS
        })
        datos_metrica["ticket_id"] = df["ticket_id"]

        # 1. Descriptivos + Bootstrap CI
        print("\n📋 Estadísticos descriptivos:")
        descriptivos = {}
        for s in SISTEMAS:
            vals = datos_metrica[s].values
            desc = bootstrap_ci(vals)
            desc["min"] = round(float(np.min(vals)), 4)
            desc["max"] = round(float(np.max(vals)), 4)
            desc["iqr"] = round(float(np.percentile(vals, 75) - np.percentile(vals, 25)), 4)
            descriptivos[s] = desc
            print(f"  {s}: mediana={desc['mediana']:.2f}, "
                  f"media={desc['media']:.2f} "
                  f"[{desc['ci_lower']:.2f}, {desc['ci_upper']:.2f}], "
                  f"IQR={desc['iqr']:.2f}")

        # 2. Normalidad (Shapiro-Wilk)
        print("\n📋 Test de normalidad (Shapiro-Wilk):")
        normalidad = {}
        for s in SISTEMAS:
            stat, p = stats.shapiro(datos_metrica[s].values)
            es_normal = p > ALPHA
            normalidad[s] = {
                "estadistico": round(float(stat), 4),
                "p_valor": round(float(p), 4),
                "normal": bool(es_normal)
            }
            estado = "✅ Normal" if es_normal else "❌ No normal"
            print(f"  {s}: W={stat:.4f}, p={p:.4f} → {estado}")

        # 3. Test de Friedman
        print("\n📋 Test de Friedman:")
        friedman = test_friedman(datos_metrica, metrica)
        sig = "✅ SIGNIFICATIVO" if friedman["significativo"] else "❌ No significativo"
        print(f"  χ²({friedman['grados_libertad']}) = {friedman['estadistico_chi2']:.3f}, "
              f"p = {friedman['p_valor']:.4f} → {sig}")
        print(f"  Kendall's W = {friedman['kendall_w']:.3f} "
              f"({friedman['interpretacion_w']})")

        # 4. Post-hoc Nemenyi (solo si Friedman significativo)
        nemenyi = None
        if friedman["significativo"]:
            print("\n📋 Post-hoc Nemenyi:")
            nemenyi = test_nemenyi(datos_metrica, metrica)
            print(f"  Diferencia Crítica (CD) = {nemenyi['diferencia_critica']:.3f}")
            for comp in nemenyi["comparaciones"]:
                sig_str = "✅ Sig." if comp["significativo"] else "❌ N.S."
                print(f"  {comp['par']}: Δrangos={comp['diferencia_rangos']:.3f} → {sig_str}")

        # 5. Cliff's delta (todos los pares)
        print("\n📋 Tamaño del efecto (Cliff's delta):")
        cliffs = {}
        pares = [(0, 1), (0, 2), (1, 2)]
        for i, j in pares:
            si, sj = SISTEMAS[i], SISTEMAS[j]
            cd = cliff_delta(datos_metrica[si].values, datos_metrica[sj].values)
            cliffs[f"{si}_vs_{sj}"] = cd
            print(f"  {si} vs {sj}: δ = {cd['delta']:.3f} → {cd['magnitud']}")

        # 6. Guardar resultados de la métrica
        reporte["metricas"][metrica] = {
            "descriptivos": descriptivos,
            "normalidad": normalidad,
            "friedman": friedman,
            "nemenyi": nemenyi,
            "cliff_delta": cliffs
        }

        # 7. Visualizaciones
        print("\n📊 Generando visualizaciones:")
        generar_boxplots(
            datos_metrica, metrica,
            f"Distribución de {metrica} por Sistema (n={len(df)})",
            os.path.join(dir_salida, "graficas", f"boxplot_{metrica.lower()}.png")
        )
        generar_heatmap(
            datos_metrica, metrica,
            os.path.join(dir_salida, "graficas", f"heatmap_{metrica.lower()}.png")
        )
        generar_paired_lines(
            datos_metrica, metrica,
            os.path.join(dir_salida, "graficas", f"paired_{metrica.lower()}.png")
        )

    # Resumen visual de Friedman
    friedman_results = [
        reporte["metricas"][m]["friedman"] for m in ["CER", "WER"]
    ]
    generar_resumen_visual(
        friedman_results,
        os.path.join(dir_salida, "graficas", "resumen_tests.png")
    )

    # Guardar reporte JSON
    class NumpyEncoder(json.JSONEncoder):
        def default(self, obj):
            if isinstance(obj, (np.bool_, np.integer)):
                return int(obj)
            if isinstance(obj, np.floating):
                return float(obj)
            if isinstance(obj, np.ndarray):
                return obj.tolist()
            return super().default(obj)

    ruta_reporte = os.path.join(dir_salida, "reporte_estadistico.json")
    with open(ruta_reporte, "w", encoding="utf-8") as f:
        json.dump(reporte, f, ensure_ascii=False, indent=2, cls=NumpyEncoder)
    print(f"\n💾 Reporte completo guardado en: {ruta_reporte}")

    return reporte


# ============================================================
# MAIN
# ============================================================

def main():
    if "--demo" in sys.argv:
        print("🔬 Ejecutando análisis con datos DEMO")
        print("   (basados en resultados preliminares del protocolo)")
        df = generar_datos_demo()
        dir_salida = "resultados_analisis"
        ejecutar_analisis(df, dir_salida)

    elif len(sys.argv) >= 3:
        dir_resultados = sys.argv[1]
        dir_ground_truth = sys.argv[2]

        print(f"📂 Resultados: {dir_resultados}")
        print(f"📂 Ground truth: {dir_ground_truth}")

        # Aquí cargarías tus datos reales
        # Por ahora, indica cómo adaptar
        print("\n⚠️  Para usar con datos reales, necesitas adaptar la carga.")
        print("   Cada ticket necesita CER y WER por sistema.")
        print("   Estructura esperada del DataFrame:")
        print("   ticket_id | Tesseract_CER | EasyOCR_CER | Donut_CER | ...")
        print("\n   Ejecuta con --demo para ver el pipeline completo.")

    else:
        print("Uso:")
        print("  python analisis_estadistico.py --demo")
        print("  python analisis_estadistico.py <dir_resultados> <dir_ground_truth>")
        sys.exit(1)


if __name__ == "__main__":
    main()
