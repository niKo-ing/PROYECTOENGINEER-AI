# EFT ITY1102 · TodoBarato AI

Entrega final de Arquitectura de Sistemas de IA (Equipo 1: Nicolás Estefanía, Diego Tapia y Ariel Espinoza).
Caso: TodoBarato AI, aprobado por el docente en lugar de ShopFast.

| Entregable | Dónde |
|---|---|
| Informe técnico arc42 (1.1–1.9), PDF | [`documento/EFT_Equipo1_Estefania_Tapia_Espinoza.pdf`](documento/EFT_Equipo1_Estefania_Tapia_Espinoza.pdf) (fuente: `EFT_ITY1102.html`; regenerar con `bash documento/pdf.sh`) |
| Diagramas C4 de 4 niveles + despliegue | [`diagramas/`](diagramas/) (PlantUML, PNG y SVG) |
| Proceso de testeo en 10 pasos | [`pruebas/PLAN_10_PASOS.md`](pruebas/PLAN_10_PASOS.md) y `pruebas/ejecutar_10_pasos.sh` |
| Pruebas de seguridad | [`pruebas/seguridad/INFORME_SEGURIDAD.md`](pruebas/seguridad/INFORME_SEGURIDAD.md), `tests/seguridad/` |
| Monitoreo (Prometheus + Grafana) | `EP3_ITY1102/infra/monitoreo/` (se despliega con `desplegar_todo.sh`) |
| Guion del demo funcional (video 5–8 min) | [`GUION_DEMO.md`](GUION_DEMO.md) |
| Código fuente, modelo y dataset | `app/`, `ml/`, `EP3_ITY1102/modelo/` (modelo, `productos.csv`, `pares_prueba.csv`, `metrics.json`) |
| Despliegue en AWS | `EP3_ITY1102/infra/desplegar_todo.sh` y `docs/entrega/DEPLOY_DEFENSA.md` |

Pendiente del equipo antes de entregar: revisar los dos recuadros «Para el equipo» del informe (retroalimentación y declaración de uso de IA),
grabar el video con la variante local del guion (el curso de AWS Academy se cerró el 14-12-2026; la evidencia en AWS es de la EP2 y la EP3) y guardar esa corrida de los 10 pasos.
