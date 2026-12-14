"""Paso 7 del proceso de testeo: validación del modelo contra criterios de aceptación fijados antes de probar.

    python EFT_ITY1102/pruebas/evaluar_modelo.py [--salida resultados/evaluacion-modelo.md]

Recalcula las métricas del modelo desplegado (``EP3_ITY1102/modelo/match_model.joblib``) sobre el conjunto de prueba
reservado (``pares_prueba.csv``, partición por producto: ningún producto de prueba se vio al entrenar), las compara con
la línea base y con los umbrales de aceptación, mide la latencia de inferencia y revisa la robustez ante entradas
alteradas (mayúsculas, espacios, orden). Sale con código 1 si algún criterio no se cumple.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import statistics
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))

from ml.model import MatchModel  # noqa: E402

MODELO = RAIZ / "EP3_ITY1102" / "modelo"
# Criterios de aceptación (definidos en el paso 1 del plan de pruebas, EFT_ITY1102/pruebas/PLAN_10_PASOS.md)
CRITERIOS = {"f1": 0.85, "precision": 0.90, "mejora_f1_vs_linea_base": 0.05, "latencia_p95_ms_un_par": 50.0, "robustez": 0.95}


def metricas(y: list[int], pred: list[int]) -> dict[str, float]:
    tp = sum(1 for a, b in zip(y, pred) if a == 1 and b == 1)
    fp = sum(1 for a, b in zip(y, pred) if a == 0 and b == 1)
    fn = sum(1 for a, b in zip(y, pred) if a == 1 and b == 0)
    tn = sum(1 for a, b in zip(y, pred) if a == 0 and b == 0)
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"accuracy": (tp + tn) / len(y), "precision": precision, "recall": recall, "f1": f1, "tp": tp, "fp": fp, "fn": fn, "tn": tn}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--salida")
    args = parser.parse_args()

    model = MatchModel.load(MODELO / "match_model.joblib")
    filas = list(csv.DictReader(open(MODELO / "pares_prueba.csv", encoding="utf-8")))
    pares = [(f["titulo_a"], f["titulo_b"]) for f in filas]
    y = [int(f["etiqueta"]) for f in filas]

    pred = model.predict_many(pares)
    # Para las métricas binarias se usa el umbral de 0,5 sobre la probabilidad (igual que metrics.json del entrenamiento);
    # en producción la zona 0,35–0,70 queda «ambiguous» para revisión.
    binaria = [1 if p["probability"] >= 0.5 else 0 for p in pred]
    m = metricas(y, binaria)
    base = json.loads((MODELO / "metrics.json").read_text())["linea_base"]

    # Latencia de un par (100 repeticiones) y de un lote de 64 pares
    tiempos = []
    for par in pares[:100]:
        t = time.perf_counter(); model.predict_many([par]); tiempos.append((time.perf_counter() - t) * 1000)
    p95 = statistics.quantiles(tiempos, n=20)[18]
    t = time.perf_counter(); model.predict_many(pares[:64]); lote = (time.perf_counter() - t) * 1000

    # Robustez: la decisión no debe cambiar por mayúsculas, espacios extra ni por invertir el orden del par
    variantes = [lambda a, b: (a.upper(), b.upper()), lambda a, b: (f"  {a}  ", b.replace(" ", "  ")), lambda a, b: (b, a)]
    estables = total = 0
    for (a, b), original in zip(pares, pred):
        for v in variantes:
            total += 1
            estables += model.predict_many([v(a, b)])[0]["decision"] == original["decision"]
    robustez = estables / total

    por_tipo = {}
    for f, yp, yt in zip(filas, binaria, y):
        d = por_tipo.setdefault(f["tipo"], [0, 0]); d[0] += 1; d[1] += yp == yt

    checks = [
        ("F1 en prueba", m["f1"], f"≥ {CRITERIOS['f1']}", m["f1"] >= CRITERIOS["f1"]),
        ("Precisión (evitar mezclar productos distintos)", m["precision"], f"≥ {CRITERIOS['precision']}", m["precision"] >= CRITERIOS["precision"]),
        ("Mejora de F1 sobre la línea base", m["f1"] - base["f1"], f"≥ +{CRITERIOS['mejora_f1_vs_linea_base']}", m["f1"] - base["f1"] >= CRITERIOS["mejora_f1_vs_linea_base"]),
        ("Latencia p95 de un par (ms)", p95, f"≤ {CRITERIOS['latencia_p95_ms_un_par']}", p95 <= CRITERIOS["latencia_p95_ms_un_par"]),
        ("Robustez ante mayúsculas, espacios y orden", robustez, f"≥ {CRITERIOS['robustez']}", robustez >= CRITERIOS["robustez"]),
    ]
    lines = [f"# Evaluación del modelo · {dt.datetime.now().astimezone():%Y-%m-%d %H:%M %Z}", "",
             f"Modelo `{model.version}` · {len(pares)} pares de prueba reservados · umbral binario 0,5", "",
             "| Criterio | Valor | Aceptación | Resultado |", "|---|---|---|---|"]
    lines += [f"| {n} | {v:.4f} | {c} | {'✔' if ok else '✘'} |" for n, v, c, ok in checks]
    lines += ["", "| Métrica | Modelo | Línea base (similitud ≥ 0,65) |", "|---|---|---|"]
    lines += [f"| {k} | {m[k]:.4f} | {base[k]:.4f} |" for k in ("accuracy", "precision", "recall", "f1")]
    lines += ["", f"Matriz de confusión: TP = {m['tp']}, FP = {m['fp']}, FN = {m['fn']}, TN = {m['tn']}.",
              f"Lote de 64 pares: {lote:.1f} ms ({lote / 64:.2f} ms por par).", "", "| Tipo de par | n | Aciertos |", "|---|---|---|"]
    lines += [f"| {t} | {n} | {ok / n:.0%} |" for t, (n, ok) in sorted(por_tipo.items())]
    report = "\n".join(lines) + "\n"
    print(report)
    if args.salida:
        Path(args.salida).write_text(report, encoding="utf-8")
    return 0 if all(c[3] for c in checks) else 1


if __name__ == "__main__":
    sys.exit(main())
