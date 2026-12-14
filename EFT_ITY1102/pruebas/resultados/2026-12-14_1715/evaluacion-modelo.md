# Evaluación del modelo · 2026-12-14 17:16 UTC

Modelo `20261116` · 97 pares de prueba reservados · umbral binario 0,5

| Criterio | Valor | Aceptación | Resultado |
|---|---|---|---|
| F1 en prueba | 0.9076 | ≥ 0.85 | ✔ |
| Precisión (evitar mezclar productos distintos) | 0.9153 | ≥ 0.9 | ✔ |
| Mejora de F1 sobre la línea base | 0.0755 | ≥ +0.05 | ✔ |
| Latencia p95 de un par (ms) | 4.9554 | ≤ 50.0 | ✔ |
| Robustez ante mayúsculas, espacios y orden | 0.9828 | ≥ 0.95 | ✔ |

| Métrica | Modelo | Línea base (similitud ≥ 0,65) |
|---|---|---|
| accuracy | 0.8866 | 0.7629 |
| precision | 0.9153 | 0.7403 |
| recall | 0.9000 | 0.9500 |
| f1 | 0.9076 | 0.8321 |

Matriz de confusión: TP = 54, FP = 5, FN = 6, TN = 32.
Lote de 64 pares: 12.7 ms (0.20 ms por par).

| Tipo de par | n | Aciertos |
|---|---|---|
| negativo_azar | 8 | 100% |
| negativo_color | 5 | 100% |
| negativo_marca | 9 | 100% |
| negativo_variante | 15 | 67% |
| positivo | 60 | 90% |
