# Proceso de testeo en 10 pasos · 2026-12-14 16:06 UTC

Commit `648f2c0` · objetivo: http://localhost:8765

| Paso | Qué se prueba | Resultado | Evidencia |
|---|---|---|---|
| 1 | Objetivos y criterios de aceptación | ✔ definidos | `PLAN_10_PASOS.md` §1 |
| 2 | Plan, niveles y herramientas | ✔ definidos | `PLAN_10_PASOS.md` §2 |
| 3 | Entorno y datos de prueba | ✔ SQLite aislada, pares reservados, sin red | `PLAN_10_PASOS.md` §3 |
| 4 | Pruebas unitarias (características, modelo, autenticación, métricas) | ✔ 21 passed, 1 warning in 3.86s | `unitarias.txt`, `unitarias.xml` |
| 5 | Pruebas de integración (API → cola → worker → modelo → BD; eventos SNS) | ✔ 19 passed in 3.83s | `integracion.txt`, `integracion.xml` |
| 6 | Funcionales E2E en AWS | ✘ 9 fallaron | `funcionales.txt` |
| 7 | Validación del modelo (F1, precisión, línea base, latencia, robustez) | ✔ 5/5 criterios | `evaluacion-modelo.md` |
| 8 | Rendimiento con Locust (20 usuarios, 30 s; aceptación: ≤ 1 % de fallos) | ✔ 2088 solicitudes, 0 fallos, 70 req/s, p50 96 ms, p95 220 ms | `carga.html`, `carga_stats.csv` |
| 9 | Seguridad: pruebas de la API (auth, roles, 429, 422, SQLi, prompt injection, cabeceras) | ✔ 31 passed in 3.60s | `seguridad.txt`, `seguridad.xml` |
| 9 | Seguridad: análisis estático (bandit) | ✔ 0 altas; 9 bajas/medias revisadas | `bandit.txt` |
| 9 | Seguridad: dependencias (pip-audit) | ✔ sin vulnerabilidades conocidas | `pip-audit.txt` |
| 9 | Seguridad: escaneo dinámico de la API desplegada | ✔ 31 controles: 30 OK, 0 alta, 0 media, 1 baja | `escaneo-dinamico.md` |
| 10 | Regresión completa (suite entera, igual que el CI) | ✔ 1160 passed, 5 skipped, 1 warning in 107.72s (0:01:47) | `regresion.txt`, `regresion.xml` |

**Resultado: 1 paso(s) con fallas.**

> Corrida local (contenedor de desarrollo, API con uvicorn en `localhost:8765`, sin frontend ni acceso a SoloTodo).
> El paso 6 falla aquí por diseño: verifica el frontend (puerto 3000) y el catálogo con precios reales, que solo existen
> en el despliegue de AWS. Se repite contra AWS con `ejecutar_10_pasos.sh http://IP LLAVE` antes de grabar el demo.
