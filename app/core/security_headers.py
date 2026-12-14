"""Cabeceras de seguridad HTTP en todas las respuestas de la API.

Encontradas como faltantes en el escaneo dinámico de la EFT (OWASP ZAP baseline / ``escaneo_dinamico.py``):

* ``X-Content-Type-Options: nosniff``: el navegador no reinterpreta un JSON como HTML o script.
* ``X-Frame-Options: DENY``: el dashboard y Swagger no se pueden incrustar en otra página (clickjacking).
* ``Referrer-Policy: no-referrer``: las URL de la API no se filtran a otros sitios.
* ``Cache-Control: no-store`` en ``/api/``: respuestas con datos de usuarios o llaves no quedan en cachés intermedias.

No se agrega CSP porque Swagger (``/docs``) carga sus archivos desde un CDN; HSTS lo pone CloudFront, que termina TLS.
"""

from __future__ import annotations

HEADERS = [(b"x-content-type-options", b"nosniff"), (b"x-frame-options", b"DENY"), (b"referrer-policy", b"no-referrer")]


class SecurityHeadersMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        api = scope.get("path", "").startswith("/api/")

        async def send_wrapper(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                present = {name.lower() for name, _ in headers}
                headers += [(n, v) for n, v in HEADERS if n not in present]
                if api and b"cache-control" not in present:
                    headers.append((b"cache-control", b"no-store"))
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, send_wrapper)
