# Proceso de testeo en 10 pasos · TodoBarato AI (EFT ITY1102)

Cómo se valida la funcionalidad y el rendimiento del sistema de IA, de los objetivos a la operación. Los pasos 4 a 10 se
ejecutan con un comando y dejan su evidencia en `resultados/<fecha>/`:

```bash
bash EFT_ITY1102/pruebas/ejecutar_10_pasos.sh                    # local
bash EFT_ITY1102/pruebas/ejecutar_10_pasos.sh http://IP LLAVE    # contra el despliegue de AWS (todos los pasos)
```

| # | Paso | Herramienta | Evidencia | Estado |
|---|---|---|---|---|
| 1 | Objetivos y criterios de aceptación | Requisitos del caso | §1 de este documento | ✔ |
| 2 | Plan: niveles, alcance y herramientas | pytest, Locust, bandit, pip-audit, ZAP | §2 | ✔ |
| 3 | Entorno y datos de prueba | SQLite en memoria, pares reservados, Docker | §3 | ✔ |
| 4 | Pruebas unitarias | pytest | `unitarias.xml` | ✔ 21 |
| 5 | Pruebas de integración | pytest + TestClient + broker | `integracion.xml` | ✔ 19 |
| 6 | Pruebas funcionales de punta a punta | `verificar_defensa.sh`, Postman | `funcionales.txt` | AWS |
| 7 | Validación del modelo de IA | `evaluar_modelo.py` | `evaluacion-modelo.md` | ✔ 5/5 |
| 8 | Rendimiento y escalabilidad | Locust, Auto Scaling | `carga.html` | ✔ |
| 9 | Seguridad | pytest, bandit, pip-audit, escaneo dinámico, ZAP | `seguridad.xml`, `escaneo-dinamico.md` | ✔ 31 + 0 altas |
| 10 | Regresión continua y monitoreo en producción | GitHub Actions, Prometheus, Grafana | `regresion.xml`, dashboard | ✔ 1.160 |

## 1. Objetivos y criterios de aceptación

Se fijaron **antes** de ejecutar, a partir de los requisitos del caso y de los objetivos de calidad del arc42:

| Objetivo | Criterio de aceptación | Paso que lo verifica |
|---|---|---|
| El modelo decide bien si dos ofertas son el mismo producto | F1 ≥ 0,85 y precisión ≥ 0,90 en el conjunto reservado; F1 ≥ línea base + 0,05 | 7 |
| La decisión no depende de detalles de formato | ≥ 95 % de decisiones iguales con mayúsculas, espacios extra u orden invertido | 7 |
| Respuesta rápida | Inferencia de un par p95 ≤ 50 ms; API del modelo p95 < 500 ms con la carga de diseño | 7, 8 |
| Soporta la carga esperada sin errores | ≤ 1 % de fallos con 50 usuarios concurrentes; escala de 2 a 4 réplicas con CPU > 50 % | 8 |
| Solo clientes autorizados usan la API | 401 sin credenciales o con credenciales falsas; 403 sin rol; 429 al superar el límite | 9 |
| Sin vulnerabilidades conocidas | 0 hallazgos altos en bandit, pip-audit y escaneo dinámico | 9 |
| Nada se rompe al cambiar el código | Suite completa en verde en cada PR y antes de cada despliegue (CI) | 10 |
| Los problemas en producción se detectan | Alertas de errores, latencia, modelo y servicio caídos visibles en Grafana en < 5 min | 10 |

## 2. Plan: niveles, alcance y herramientas

| Nivel | Qué cubre | Fuera de alcance |
|---|---|---|
| Unitario | Características del texto, modelo, umbrales, explicaciones, tokens, métricas | — |
| Integración | API → RabbitMQ (o broker en memoria) → worker → modelo → base de datos; eventos SNS firmados | RabbitMQ real (lo cubre el paso 6) |
| Funcional E2E | La pila desplegada: API, modelo, catálogo, frontend, asistente, Grafana | Navegadores distintos de Chromium |
| Modelo | Métricas, línea base, latencia, robustez, errores por tipo de par | Pares reales entre tiendas (limitación del dataset) |
| Rendimiento | Throughput y latencia con 20–150 usuarios; escalado del ASG | Pruebas de días (soak) |
| Seguridad | OWASP API Top 10 aplicable: autenticación, autorización, límite de tasa, validación, inyección SQL y de instrucciones, exposición de datos, configuración | Pentest manual |

Herramientas: pytest 9, FastAPI TestClient, Locust 2, bandit, pip-audit, OWASP ZAP baseline, `escaneo_dinamico.py`,
GitHub Actions, Prometheus y Grafana.

## 3. Entorno y datos de prueba

* **Aislamiento:** cada prueba usa SQLite en memoria (`StaticPool`) y el broker en memoria; no toca la base real ni la red.
* **Datos del modelo:** 97 pares reservados (`EP3_ITY1102/modelo/pares_prueba.csv`), con partición por producto: ningún
  producto de prueba se vio al entrenar. Incluye negativos difíciles (otra variante, otro color, otra marca).
* **Datos de seguridad:** llaves y JWT de prueba (válidos, falsificados, vencidos, sin firma), cargas de inyección SQL y de
  instrucciones, cuerpos malformados.
* **Entorno desplegado:** la misma pila de `docker-compose.aws.yml` en EC2 t3.medium (us-east-1) y, para escalado,
  ALB + ASG 2–4 réplicas (`desplegar_asg.sh`).

## 4 a 10. Ejecución y resultados

Corrida local del 14-12-2026: [`resultados/local-2026-12-14/RESUMEN.md`](resultados/local-2026-12-14/RESUMEN.md).

* **4 · Unitarias (21):** características (conflicto de capacidad, color y código de modelo), predicción y explicación,
  JWT propio, métricas Prometheus por ruta.
* **5 · Integración (19):** autenticación, validación y límite de tasa de la API del modelo; flujo asíncrono cola → worker →
  modelo → BD; cola de mensajes fallidos (DLQ) tras 3 intentos; receptor de eventos SNS con firma.
* **6 · Funcionales E2E:** `verificar_defensa.sh` en AWS: salud, modelo, catálogo con precios reales, Swagger, `/metrics`
  no público, cuenta, panel, asistente con Gemini, las 6 páginas del frontend y Grafana con Prometheus leyendo todo.
* **7 · Modelo:** F1 0,908, precisión 0,915 (línea base 0,832 / 0,740), p95 de un par 8 ms, robustez 98 %; punto débil:
  variantes sin capacidad en el título (67 % de aciertos). [`evaluacion-modelo.md`](resultados/local-2026-12-14/evaluacion-modelo.md)
* **8 · Rendimiento:** en AWS (EP3), 0 fallos con 20/50/100 usuarios (39 → 80 → 102 req/s) y, con ASG, 96.700 solicitudes
  con 0 fallos a 230 req/s, escalando de 2 a 4 réplicas (`EP3_ITY1102/pruebas/resultados/`). La carga encontró un defecto
  real de concurrencia en `/ml/match/async` (11,4 % de errores 500) que se corrigió.
* **9 · Seguridad:** ver [`seguridad/INFORME_SEGURIDAD.md`](seguridad/INFORME_SEGURIDAD.md).
* **10 · Regresión y monitoreo:** 1.160 pruebas en cada PR (GitHub Actions: `Backend CI` + job `seguridad`) y como
  requisito del despliegue (`cd.yml`); en producción, Prometheus evalúa 7 alertas y Grafana las muestra.
