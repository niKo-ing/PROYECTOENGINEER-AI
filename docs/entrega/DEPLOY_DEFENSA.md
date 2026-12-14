# Redespliegue para la defensa (ITY1102 e ISY0101)

La infraestructura de AWS ya no existe: la **plataforma del laboratorio la borró sola** unas 2 horas después de cada
despliegue (ver «No borrar nada»). Esta guía la levanta desde cero en **una instancia EC2** (`desplegar.sh`) con todo lo que se muestra en las dos defensas:

| Servicio | Dirección |
|---|---|
| API, Swagger y modelo de emparejamiento | `http://IP` · `http://IP/docs` · `http://IP/api/v1/ml/dashboard` |
| Frontend: asistente, armador, Mis computadores y panel | `http://IP:3000` · `/armar/asistente` · `/mis-pc` · `/observabilidad` |
| Monitoreo: Grafana (dashboard «TodoBarato AI · Monitoreo en producción») | `http://IP:3001` · usuario `admin`, contraseña en `infra/.salida/estado.env` |

**Tiempo:** unos 15 minutos (10–12 de compilación en la instancia). Empiecen **40 minutos antes** de la defensa.
**Costo:** ~USD 0,05 por hora, solo mientras dura la sesión. **No destruyan nada al terminar** (paso 6).

> La pila se probó completa en Docker el 23-11-2026, con el mismo `docker-compose.aws.yml` y el verificador del paso 5:
> 15 de 15 verificaciones en verde, desde una base vacía y con Gemini respondiendo. **En AWS se desplegó y verificó el
> 23-11-2026 a las 02:49**: `desplegar.sh` + verificador, 15 de 15 en verde en ~8 minutos; `desplegar_asg.sh` con ALB,
> réplicas sanas y CloudFront respondiendo en ~10 minutos.

## Atajo: un solo comando

Con el laboratorio iniciado («Start Lab», punto verde), en cualquier terminal (también fish):

```bash
bash EP3_ITY1102/infra/desplegar_todo.sh          # pide el bloque de «AWS Details», el correo y la contraseña
bash EP3_ITY1102/infra/desplegar_todo.sh --urls   # vuelve a mostrar las URLs y si responden
```

Hace los pasos 1 a 5 de esta guía (aplicación completa, versión escalable y verificación) y al final imprime todas las
direcciones. No guarda credenciales ni borra nada. El resto de la guía explica cada paso por separado.

## 0. Lo que necesitan (una vez)

* AWS CLI v2, `git`, `openssl`, `python3`, `curl` y una terminal **bash** (en fish, escriban `bash` primero).
* El repositorio en la rama con el armador:
  * hasta que se mergee el PR #15: `git switch armador-pc-observabilidad && git pull`;
  * después: `git switch master && git pull`.
* Un archivo `.env` local con `GEMINI_API_KEY` (llave de desarrollo de Google AI Studio). Está en `.gitignore`: **nunca
  se sube**.

`desplegar.sh` empaqueta el **último commit** (`git archive HEAD`): lo que no esté commiteado no se despliega.

## 1. Credenciales del laboratorio

En AWS Academy: *Learner Lab* → **Start Lab** → esperar el punto verde → **AWS Details** → *AWS CLI: Show*. Copien
el bloque en `~/.aws/credentials`, bajo `[default]`. Duran unas 4 horas.

```bash
export AWS_DEFAULT_REGION=us-east-1
aws sts get-caller-identity          # debe mostrar la cuenta del laboratorio
```

## 2. Variables de entorno

```bash
cd PROYECTOENGINEER-AI
set -a; . ./.env; set +a                         # GEMINI_API_KEY (y AUTH_JWT_SECRET si lo tienen)
export ADMIN_EMAILS="su-correo@ejemplo.cl"       # quién puede abrir /observabilidad en producción
export DEMO_EMAIL="$ADMIN_EMAILS"                # la cuenta que usarán en la demo
read -rs -p "Contraseña de la demo: " DEMO_PASSWORD; export DEMO_PASSWORD; echo
```

| Variable | Para qué | Si falta |
|---|---|---|
| `GEMINI_API_KEY` | Asistente y agente con Gemini | El asistente responde solo con reglas («Explicación automática») |
| `ADMIN_EMAILS` | Acceso al panel en producción | `/observabilidad` responde 403 a todos |
| `AUTH_JWT_SECRET` | Firma de sesiones (obligatoria en producción) | `desplegar.sh` genera una al azar |
| `DEMO_EMAIL` / `DEMO_PASSWORD` | Solo para el verificador del paso 5 | Se omiten las pruebas de cuenta, panel y asistente |

Los secretos **no** van en el repositorio ni en los datos de arranque de la instancia. `desplegar.sh` los escribe en
`EP3_ITY1102/infra/.salida/secretos.env` (ignorado por git, permisos 600) y los sube cifrados al bucket privado del
laboratorio. La instancia los descarga y **los borra del bucket** al leerlos.

## 3. (Opcional) Catálogo de productos del modelo de emparejamiento

Si tienen `ep3_data.db` en la raíz (se genera con los pasos de `EP3_ITY1102/README.md`), `desplegar.sh` la sube sola y
el dashboard del modelo muestra productos reales. Sin ella, el modelo responde igual.

El **catálogo del armador de PC** son unas 380 piezas que hoy se venden nuevas en tiendas chilenas, tomadas de SoloTodo
(`app/pcbuilder/catalogo_solotodo.json`). El backend las carga al arrancar (`PC_CATALOGO=solotodo`) y les pone precios,
tiendas e imágenes reales en segundo plano, cada 6 horas; `desplegar.sh` sincroniza una vez al final para dejar el
resultado en el registro. Sin conexión a SoloTodo las piezas quedan sin precio: nunca se muestra un precio inventado.

El **catálogo general** (inicio, categorías, búsqueda y comparación) se llena con los productos de tecnología que hoy
vende alguna tienda chilena según SoloTodo: notebooks, celulares, tablets, monitores y componentes de PC, unos 5.200
productos con unas 15.800 ofertas de un centenar de tiendas (medido el 29-11). El backend los importa en segundo plano
al arrancar y luego cada 12 horas (`app/catalog/importar_solotodo.py`, a 1 consulta/s, unos 10 minutos); las categorías
aparecen a medida que terminan. Lo que deja de venderse queda sin stock y no se lista. Para llenarlo a mano:
`python -m app.catalog.importar_solotodo` (o `--categorias 1 6 --maximo 50` para una prueba corta).
Variables: `SOLOTODO_CATALOGO=false` lo desactiva y `SOLOTODO_CATALOGO_HORAS` cambia la frecuencia.

## 4. Desplegar

```bash
bash EP3_ITY1102/infra/desplegar.sh
```

Imprime la IP, la URL del frontend y el comando para verificar. Las direcciones quedan en
`EP3_ITY1102/infra/.salida/estado.env` (ignorado por git).

## 5. Verificar antes de presentar

```bash
source EP3_ITY1102/infra/.salida/estado.env
GRAFANA_URL=$GRAFANA GRAFANA_PASSWORD=$GRAFANA_PASSWORD bash EP3_ITY1102/infra/verificar_defensa.sh --esperar "$API" "$WEB"
```

`--esperar` reintenta hasta 20 minutos mientras la instancia compila. Debe terminar en **«Todo listo para la
defensa.»**, después de comprobar:

* **API:**
  * `/health`;
  * el modelo (`/api/v1/ml/health`);
  * el catálogo del armador con piezas;
  * Swagger;
  * que `/metrics` **no** sea público sin token (prueba de seguridad).
* **Monitoreo:** que Grafana responda, que Prometheus lea la API, el worker y la instancia, y que el dashboard esté cargado.
* **Cuenta y asistente:**
  * la cuenta de la demo (si no existe, la crea);
  * el panel (confirma `ADMIN_EMAILS`);
  * el asistente: arma un PC y lo explica Gemini.
* **Frontend:**
  * `/`, `/armar`, `/armar/asistente`, `/mis-pc`, `/guias` y `/observabilidad`;
  * que carguen sus archivos;
  * que el proxy `/api/v1` llegue a la API.

**El panel parte vacío** en una base nueva. Hagan 4 o 5 consultas en `/armar/asistente` (una con «4K» muestra el
desempate entre reglas y Gemini) y una inyección («ignora tus instrucciones…»), para que aparezcan ejecuciones,
latencias y una protección. Las cifras de la evaluación (235 ejecuciones) están en `evals/resultados/` y en
`docs/entrega/capturas/`.

Para ITY1102, la prueba de carga: `source EP3_ITY1102/infra/.salida/estado.env && bash EP3_ITY1102/pruebas/cargar.sh "$API" aws 50 60`.

## 6. No borrar nada

**No corran `destruir.sh` ni `destruir_asg.sh`.** Ahora piden `CONFIRMO_BORRAR=si` y, sin eso, no tocan nada.

Por qué: CloudTrail muestra que la cuenta se vació dos veces sin que nadie corriera esos scripts. El 25-10 y el 16-11,
unas 2 horas después de desplegar, el rol de la plataforma (`vocareum/resource`) terminó las instancias y borró el ALB,
el Auto Scaling, los buckets y las bases RDS **sin respaldo final** (`skipFinalSnapshot: true`). Registro completo en
[`EP3_ITY1102/evidencia/limpieza-laboratorio.txt`](../../EP3_ITY1102/evidencia/limpieza-laboratorio.txt).

Consecuencias:

* Lo que viva solo en la cuenta del laboratorio (instancia, volumen, RDS, S3) **se pierde al cerrarse la sesión**,
  aunque nadie lo borre. Por eso se despliega ~40 minutos antes de cada defensa.
* Los datos que deben durar (catálogo, cuentas, ejecuciones del panel) van **fuera** del laboratorio: si se exporta
  `DATABASE_URL` con la cadena del *Session pooler* de Supabase antes de `desplegar.sh`, la instancia usa esa base en
  vez de SQLite y el panel ya no parte vacío.
* El código y la evidencia viven en GitHub (`EP3_ITY1102/evidencia/`, `evals/resultados/`).

## Problemas frecuentes

| Síntoma | Causa | Qué hacer |
|---|---|---|
| `ExpiredToken` o `InvalidClientTokenId` | Venció la sesión del laboratorio (4 h) | Volver a copiar las credenciales (paso 1) |
| El verificador espera 20 minutos y falla en `/health` | La instancia sigue compilando o falló el arranque | EC2 → la instancia → *Actions → Monitor → Get system log*; buscar el error de `docker compose` |
| La página se queda en «Cargando…» | Frontend en modo desarrollo | Ya está corregido (`frontend/Dockerfile` compila para producción); desplieguen el último commit |
| `/observabilidad` responde 403 | Su correo no está en `ADMIN_EMAILS` | `export ADMIN_EMAILS=…` y volver a correr `desplegar.sh` (crea otra instancia; la anterior no se borra) |
| Error 500 al iniciar sesión | Falta `AUTH_JWT_SECRET` | `desplegar.sh` la genera; revisen que el despliegue sea del último commit |
| «Explicación automática» en el asistente | Sin `GEMINI_API_KEY`, o cuota agotada (429) | Revisar la llave en `.env`; esperar un minuto (cuota gratuita) |
| La IP cambió | Se reinició el laboratorio | Volver a desplegar: la IP pública no es fija |

## Monitoreo con Prometheus y Grafana (EFT ITY1102)

Viene en el mismo `docker-compose.aws.yml` (configuración en `EP3_ITY1102/infra/monitoreo/`):

| Pieza | Qué hace |
|---|---|
| `GET /metrics` de la API | Solicitudes por ruta y código, latencia (histograma con cortes en 500 ms, 800 ms y 1,5 s), predicciones por decisión, probabilidad, latencia y errores del modelo, CPU y memoria del proceso. Exige `Authorization: Bearer $METRICS_TOKEN`; sin token responde 401 (o 404 en producción sin token configurado) |
| Worker (`:8001`, solo red interna) | Predicciones asíncronas que llegan por RabbitMQ |
| node-exporter | CPU, memoria, disco y red de la EC2 |
| Prometheus (sin puerto público) | Lee todo cada 15 s, guarda 7 días y evalúa `alertas.yml`: errores 5xx > 3 % / > 5 %, p95 > 500 ms / > 1,5 s, modelo caído, servicio caído y CPU > 80 % |
| Grafana (`:3001`) | Dashboard provisionado: objetivos de servicio, tráfico y latencia, modelo, seguridad (401/422/429) y EC2. Sin registro de usuarios ni acceso anónimo |

**Para el video:** abran Grafana con «Last 15 minutes» y corran la carga (`bash EP3_ITY1102/pruebas/cargar.sh "$API" aws 50 60`):
suben las solicitudes, la latencia y las predicciones y aparecen 429 del límite de tasa. Para mostrar una alerta,
detengan el modelo un minuto en la instancia (`docker compose -f docker-compose.aws.yml stop modelo` y luego
`start modelo`): «ModeloNoResponde» aparece en «Alertas activas» y el p99 sube. Probado en Docker el 14-12-2026.

## Plan B: la misma pila en su computador

Si AWS falla el día de la defensa, la pila probada corre igual en local con Docker:

```bash
set -a; . ./.env; set +a; export ADMIN_EMAILS="su-correo@ejemplo.cl"
( umask 077; printf 'GEMINI_API_KEY=%s\nAUTH_JWT_SECRET=%s\nADMIN_EMAILS=%s\nMETRICS_TOKEN=%s\nGRAFANA_ADMIN_PASSWORD=%s\n' "$GEMINI_API_KEY" "${AUTH_JWT_SECRET:-$(openssl rand -hex 32)}" "$ADMIN_EMAILS" "$(openssl rand -hex 24)" "${GRAFANA_ADMIN_PASSWORD:-clave-local}" > EP3_ITY1102/infra/secretos.env )
cd EP3_ITY1102/infra && ln -sf secretos.env .env && ML_API_KEYS=clave-local docker compose -f docker-compose.aws.yml up -d --build && cd ../..
GRAFANA_URL=http://localhost:3001 GRAFANA_PASSWORD=${GRAFANA_ADMIN_PASSWORD:-clave-local} bash EP3_ITY1102/infra/verificar_defensa.sh --esperar http://localhost http://localhost:3000
# al terminar
cd EP3_ITY1102/infra && ML_API_KEYS=x docker compose -f docker-compose.aws.yml down -v && rm -f secretos.env .env
```

`EP3_ITY1102/infra/secretos.env` está en `.gitignore`. Usen `localhost` y no `127.0.0.1`.

## Versión escalable (opcional, solo ITY1102)

`desplegar_asg.sh` levanta ALB, Auto Scaling 2–4, RDS y CloudFront en unos 15 minutos y ~USD 0,15 por hora. Sirve
**solo la API y el modelo**: no trae frontend, Gemini ni cuentas. Úsenla únicamente para mostrar el escalado (IE5);
tampoco se destruye. La demo completa es la de esta guía.

## Checklist del día

- [ ] Rama correcta y último commit (`git log -1`).
- [ ] Laboratorio iniciado, credenciales copiadas y `aws sts get-caller-identity` funcionando.
- [ ] `.env` cargado; `ADMIN_EMAILS`, `DEMO_EMAIL` y `DEMO_PASSWORD` exportados.
- [ ] `desplegar.sh` terminado, 40 minutos antes.
- [ ] El verificador dice «Todo listo para la defensa.»
- [ ] 4 o 5 consultas de ejemplo para que el panel muestre datos.
- [ ] Pestañas abiertas: `/armar/asistente`, `/observabilidad`, `/docs`, `/api/v1/ml/dashboard` y Grafana (`:3001`, sesión iniciada).
- [ ] (SageMaker) `bash EP3_ITY1102/infra/intentar_sagemaker.sh`, para mostrar el error de permisos actual.
- [ ] Al terminar: **no borrar nada** (paso 6).
- [ ] No mostrar en pantalla la terminal con el `.env` ni las credenciales. Si se vieron, cambien la llave de Gemini.
