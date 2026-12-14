# Guion del demo funcional · EFT ITY1102 (video de 5 a 8 minutos)

Qué debe verse: el sistema funcionando en AWS, el consumo de las APIs, un dashboard en tiempo real, al menos 8 de los 10 pasos de testeo,
Grafana y las pruebas de seguridad. El guion dura ~7 min. **Grabar apenas termine el despliegue**: AWS Academy borra la cuenta ~2 h después.

## Antes de grabar (fuera del video, ~25 min)

```bash
bash EP3_ITY1102/infra/desplegar_todo.sh            # ~15-20 min; al final imprime las URLs, la llave y la contraseña de Grafana
bash EP3_ITY1102/infra/desplegar_todo.sh --urls     # vuelve a mostrarlas
source EP3_ITY1102/infra/.salida/estado.env         # deja $API, $WEB, $API_KEY, $GRAFANA y $GRAFANA_PASSWORD en la terminal
```

1. Abrir en pestañas: la web (`$WEB`), Swagger (`$API/docs`), el dashboard del modelo (`$API/api/v1/ml/dashboard`), Grafana (`$GRAFANA`, usuario `admin`)
   y la consola de AWS en EC2 (instancia `todobarato-ep3`) y en Auto Scaling.
2. En Postman, importar `EP3_ITY1102/api-pruebas/EP3.postman_collection.json` y poner `$API` y la llave en las variables.
3. Dejar la terminal en la raíz del repositorio, con letra grande. No mostrar la llave ni las credenciales de AWS en pantalla: si aparecen, cortarlas al editar.
4. Generar tráfico de fondo para que Grafana tenga datos (10 min):
   `ML_API_KEYS=$API_KEY .venv/bin/locust -f EP3_ITY1102/pruebas/locustfile.py --headless -u 20 -r 2 -t 600s --host $API --only-summary &`

## Guion

| Tiempo | Pantalla | Qué mostrar | Qué decir (idea, no leer) | Indicador |
|---|---|---|---|---|
| 0:00–0:30 | Web | Portada de TodoBarato con un producto y sus precios por tienda | Problema: emparejar ofertas de tiendas distintas; el modelo propio decide si son el mismo producto | IE1, IE2 |
| 0:30–1:15 | Consola AWS | Instancia EC2 en ejecución, ASG con 2 réplicas, ALB sano, CloudFront; abrir la URL HTTPS | Arquitectura desplegada (figura 5 del informe); disponibilidad en dos zonas | IE20, IE13 |
| 1:15–2:30 | Postman o Swagger | `POST /api/v1/ml/match` con «iPhone 13 128GB» vs «iPhone 13 256GB» → `no_match` con la razón; luego un par que sí coincide → `match`. Sin llave → 401 | El modelo con datos reales responde con probabilidad y razones; la API está protegida | IE18, IE21, IE22 |
| 2:30–3:15 | Postman + dashboard del modelo | `POST /api/v1/ml/match/async` → 202 con `request_id`; en el dashboard aparece la decisión y la cola baja a 0 | Comunicación entre servicios: API → RabbitMQ → worker → modelo → base de datos | IE21, IE22 |
| 3:15–4:30 | Grafana | Dashboard «TodoBarato AI · Monitoreo en producción»: tasa de solicitudes, p95 frente al objetivo de 500 ms, errores, predicciones por decisión, latencia del modelo, CPU. Abrir *Alerting* y mostrar las 7 reglas | Monitoreo en tiempo real; los paneles se mueven con el tráfico de fondo | IE16, IE15 |
| 4:30–6:15 | Terminal | `bash EFT_ITY1102/pruebas/ejecutar_10_pasos.sh $API $API_KEY` (dura ~4 min: acelerar el video) y abrir el `RESUMEN.md` generado | Los 10 pasos: objetivos, plan, entorno (en `PLAN_10_PASOS.md`) y 4 a 10 ejecutados contra AWS | IE23, IE25 |
| 6:15–7:00 | Terminal | En el resumen, la fila del paso 9; mostrar `escaneo-dinamico.md` y la prueba de 429 (`pytest tests/seguridad -k rate_limit -v`) | Seguridad: autenticación, roles, límite de tasa, inyección SQL y de instrucciones, cabeceras; 0 hallazgos altos | IE16 |
| 7:00–7:30 | GitHub | Pestaña *Actions*: el job «Escaneo de seguridad» y el de pruebas en verde | CI/CD: build, test y escaneo antes de publicar la imagen | IE7 |

## Si algo falla durante la grabación

* **Grafana sin datos:** esperar 30 s (Prometheus raspa cada 15 s) y revisar que el tráfico de fondo siga corriendo.
* **El paso 6 falla porque la web aún compila:** `bash EP3_ITY1102/infra/verificar_defensa.sh --esperar $API $WEB` y repetir.
* **La cuenta se cerró:** volver a correr `desplegar_todo.sh`. Plan B local en `docs/entrega/DEPLOY_DEFENSA.md` (decir en el video que es local).
* **ZAP:** `bash EFT_ITY1102/pruebas/seguridad/zap_baseline.sh $API` deja el informe en `pruebas/seguridad/resultados/`; es opcional para el video.

## Después de grabar

* Copiar `EFT_ITY1102/pruebas/resultados/<fecha>/` (la corrida contra AWS) al repositorio y hacer commit: es la evidencia de los 10 pasos en AWS.
* Tomar una captura de Grafana en AWS y guardarla como `EFT_ITY1102/evidencia/grafana-aws.png`; cambiar la figura 6 del informe y regenerar el PDF con `bash EFT_ITY1102/documento/pdf.sh`.
