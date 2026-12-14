# Guion del demo funcional · EFT ITY1102 (video de 5 a 8 minutos)

Qué debe verse: el sistema funcionando en AWS, el consumo de las APIs, un dashboard en tiempo real, al menos 8 de los 10 pasos de testeo,
Grafana y las pruebas de seguridad. El guion dura ~7 min. **Grabar apenas termine el despliegue**: AWS Academy borra la cuenta ~2 h después.

> **14-12-2026: el curso de AWS Academy se cerró.** El demo se graba con la **misma pila** de AWS (`docker-compose.aws.yml`) en local,
> y la parte de AWS se muestra con la evidencia medida en la EP2 y la EP3. Decirlo al inicio del video, sin rodeos. La variante
> original con AWS queda más abajo por si el docente reabre el curso.

## Variante local (la que corresponde ahora)

### Antes de grabar (~15 min, fuera del video)

Desde `wt-entregas`, con `GEMINI_API_KEY` en `.env`:

```bash
git pull origin master
set -a; . ./.env; set +a
( umask 077; printf 'GEMINI_API_KEY=%s\nAUTH_JWT_SECRET=%s\nMETRICS_TOKEN=%s\nGRAFANA_ADMIN_PASSWORD=clave-local\n' \
  "$GEMINI_API_KEY" "$(openssl rand -hex 32)" "$(openssl rand -hex 24)" > EP3_ITY1102/infra/secretos.env )
cd EP3_ITY1102/infra && ln -sf secretos.env .env && ML_API_KEYS=clave-local docker compose -f docker-compose.aws.yml up -d --build && cd ../..
GRAFANA_URL=http://localhost:3001 GRAFANA_PASSWORD=clave-local bash EP3_ITY1102/infra/verificar_defensa.sh --esperar http://localhost http://localhost:3000
```

Pestañas: web `http://localhost`, Swagger `http://localhost/docs`, dashboard del modelo `http://localhost/api/v1/ml/dashboard`,
Grafana `http://localhost:3001` (admin / clave-local), el informe PDF abierto en el Anexo A y la carpeta `EP3_ITY1102/evidencia/`.
Tráfico de fondo para Grafana:
`ML_API_KEYS=clave-local .venv/bin/locust -f EP3_ITY1102/pruebas/locustfile.py --headless -u 20 -r 2 -t 600s --host http://localhost --only-summary &`

### Guion (~7 min)

| Tiempo | Pantalla | Qué mostrar | Idea a decir | Indicador |
|---|---|---|---|---|
| 0:00–0:30 | Web | Producto con precios por tienda | Problema del emparejamiento y modelo propio | IE1, IE2 |
| 0:30–1:30 | Informe (figura 5 y Anexo A) | Diagrama de despliegue; capturas del dashboard y Swagger en AWS; CloudWatch; tabla del Auto Scaling 2 → 4 | «Esto corrió en AWS el 25-10 y el 16-11; el curso se cerró, así que hoy muestro la misma pila en local» | IE20, IE13 |
| 1:30–2:45 | Postman o Swagger | `POST /api/v1/ml/match` iPhone 128 vs 256 GB → `no_match` con razón; par igual → `match`; sin llave → 401 | Modelo con datos reales y API protegida | IE18, IE21, IE22 |
| 2:45–3:30 | Postman + dashboard | `POST /api/v1/ml/match/async` → 202; la decisión aparece en el dashboard | API → RabbitMQ → worker → modelo → BD | IE21, IE22 |
| 3:30–4:45 | Grafana | Paneles en movimiento y las 7 reglas en *Alerting*; detener el modelo (en `EP3_ITY1102/infra`: `ML_API_KEYS=x docker compose -f docker-compose.aws.yml stop modelo`), esperar ~1 min y mostrar «ModeloNoResponde»; levantarlo con `start modelo` | Monitoreo y alertas en tiempo real | IE16, IE15 |
| 4:45–6:30 | Terminal | `bash EFT_ITY1102/pruebas/ejecutar_10_pasos.sh http://localhost clave-local` (acelerar) y abrir `RESUMEN.md` | 10 pasos de testeo, todos ejecutados | IE23, IE25 |
| 6:30–7:15 | Terminal | Paso 9: `escaneo-dinamico.md` y `pytest tests/seguridad -k rate_limit -v` | Seguridad: 401/403/429, inyecciones, cabeceras; 0 hallazgos altos | IE16 |
| 7:15–7:40 | GitHub Actions | CI y CD en verde en master (pruebas, seguridad, imagen publicada) | Pipeline build → test → seguridad → publicar | IE7 |

Al terminar:
`cd EP3_ITY1102/infra && ML_API_KEYS=x docker compose -f docker-compose.aws.yml down -v && rm -f secretos.env .env`.
Guardar `EFT_ITY1102/pruebas/resultados/<fecha>/` de esta corrida en el repositorio (es la evidencia de los 10 pasos).

## Variante AWS (si se reabre el curso)

### Antes de grabar (fuera del video, ~25 min)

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
