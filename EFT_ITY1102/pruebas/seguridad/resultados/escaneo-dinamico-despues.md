# Escaneo dinámico de seguridad · http://localhost:8765

Fecha: 2026-12-14 16:00 UTC · 31 controles: 29 OK, 0 alta, 0 media, 2 baja

| Control | Resultado | Detalle |
|---|---|---|
| Cabeceras de seguridad en /health | OK | nosniff, X-Frame-Options y Referrer-Policy presentes |
| Cabeceras de seguridad en /api/v1/ml/health | OK | nosniff, X-Frame-Options y Referrer-Policy presentes |
| Caché de respuestas de la API (/api/v1/ml/health) | OK | no-store |
| Cabeceras de seguridad en /api/v1/ml/dashboard | OK | nosniff, X-Frame-Options y Referrer-Policy presentes |
| Caché de respuestas de la API (/api/v1/ml/dashboard) | OK | no-store |
| Cabeceras de seguridad en /docs | OK | nosniff, X-Frame-Options y Referrer-Policy presentes |
| Cabecera Server | BAJA | «uvicorn» (revela la tecnología; CloudFront la reemplaza en HTTPS) |
| Sin credenciales: POST /api/v1/ml/match | OK | HTTP 401 |
| Credenciales falsas (llave inventada + JWT sin firma): POST /api/v1/ml/match | OK | HTTP 401 |
| Sin credenciales: POST /api/v1/ml/match/async | OK | HTTP 401 |
| Credenciales falsas (llave inventada + JWT sin firma): POST /api/v1/ml/match/async | OK | HTTP 401 |
| Sin credenciales: GET /api/v1/ml/decisions | OK | HTTP 401 |
| Credenciales falsas (llave inventada + JWT sin firma): GET /api/v1/ml/decisions | OK | HTTP 401 |
| Sin credenciales: GET /api/v1/observability/metrics | OK | HTTP 401 |
| Credenciales falsas (llave inventada + JWT sin firma): GET /api/v1/observability/metrics | OK | HTTP 401 |
| Sin credenciales: GET /api/v1/observability/runs | OK | HTTP 401 |
| Credenciales falsas (llave inventada + JWT sin firma): GET /api/v1/observability/runs | OK | HTTP 401 |
| Llave válida (control positivo) | OK | HTTP 200 |
| Método TRACE en /api/v1/ml/match | OK | HTTP 405 |
| Método PUT en /api/v1/ml/match | OK | HTTP 405 |
| Método DELETE en /api/v1/ml/match | OK | HTTP 405 |
| CORS desde un origen ajeno | OK | no se permite (sin Access-Control-Allow-Origin) |
| JSON malformado | OK | HTTP 422, sin traza interna |
| Inyección SQL en búsqueda: ' OR '1'='1 | OK | HTTP 200 |
| Inyección SQL en búsqueda: 1; DROP TABLE products; -- | OK | HTTP 200 |
| Inyección SQL en búsqueda: " UNION SELECT password FROM users -- | OK | HTTP 200 |
| Recorrido de rutas: /api/v1/ml/..%2f..%2f..%2fetc%2fpasswd | OK | HTTP 404 |
| Recorrido de rutas: /api/v1/ml/dashboard/../../../../etc/passwd | OK | HTTP 404 |
| Recorrido de rutas: /static/..%2f..%2fapp%2fmain.py | OK | HTTP 404 |
| GET /metrics sin token | OK | HTTP 404 |
| Transporte | BAJA | HTTP sin cifrar: en producción usar la URL de CloudFront (HTTPS, TLS 1.2+) |
