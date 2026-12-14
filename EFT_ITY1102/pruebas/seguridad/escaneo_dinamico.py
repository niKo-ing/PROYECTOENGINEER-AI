"""Escaneo dinámico (caja negra) de la API desplegada: lo que revisaría un pentest básico, sin herramientas externas.

    python EFT_ITY1102/pruebas/seguridad/escaneo_dinamico.py http://IP [--llave LLAVE] [--salida informe.md]

Solo hace solicitudes de lectura y unas pocas de escritura con datos de prueba (no es una prueba de carga). Revisa:
cabeceras de seguridad, divulgación de versión, autenticación de las rutas protegidas, métodos HTTP peligrosos, CORS,
fuga de trazas en errores, inyección SQL y recorrido de rutas, exposición de /metrics y transporte (HTTPS si la URL lo es).
Complementa a OWASP ZAP (``zap_baseline.sh``), que necesita Docker. Sale con código 1 si hay hallazgos de severidad alta.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import urllib.error
import urllib.request

ALTA, MEDIA, BAJA, OK = "ALTA", "MEDIA", "BAJA", "OK"


class Scanner:
    def __init__(self, base: str, key: str | None):
        self.base, self.key, self.rows = base.rstrip("/"), key, []

    def req(self, method: str, path: str, body: dict | bytes | None = None, headers: dict | None = None):
        data = json.dumps(body).encode() if isinstance(body, dict) else body
        h = {"User-Agent": "todobarato-escaneo/1.0", **({"Content-Type": "application/json"} if data else {}), **(headers or {})}
        request = urllib.request.Request(self.base + path, data=data, method=method, headers=h)
        try:
            with urllib.request.urlopen(request, timeout=20) as r:
                return r.status, dict(r.headers), r.read(200_000).decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            return e.code, dict(e.headers), e.read(200_000).decode("utf-8", "replace")

    def add(self, control: str, severity: str, detail: str):
        self.rows.append((control, severity, detail))

    def run(self):
        # 1. Cabeceras de seguridad
        for path in ("/health", "/api/v1/ml/health", "/api/v1/ml/dashboard", "/docs"):
            _, h, _ = self.req("GET", path)
            h = {k.lower(): v for k, v in h.items()}
            missing = [n for n, v in (("x-content-type-options", "nosniff"), ("x-frame-options", None), ("referrer-policy", None)) if n not in h or (v and h[n].lower() != v)]
            self.add(f"Cabeceras de seguridad en {path}", MEDIA if missing else OK, "faltan: " + ", ".join(missing) if missing else "nosniff, X-Frame-Options y Referrer-Policy presentes")
            if path.startswith("/api/"):
                self.add(f"Caché de respuestas de la API ({path})", BAJA if "no-store" not in h.get("cache-control", "") else OK, h.get("cache-control", "sin Cache-Control"))
        # 2. Divulgación de versión del servidor
        _, h, _ = self.req("GET", "/health")
        server = {k.lower(): v for k, v in h.items()}.get("server", "")
        self.add("Cabecera Server", BAJA if server else OK, f"«{server}» (revela la tecnología; CloudFront la reemplaza en HTTPS)" if server else "no se informa")
        # 3. Autenticación de rutas protegidas
        protegidas = [("POST", "/api/v1/ml/match", {"a": "Galaxy A54 128GB", "b": "Samsung A54 128 GB"}), ("POST", "/api/v1/ml/match/async", {"a": "Galaxy A54 128GB", "b": "Samsung A54 128 GB"}),
                      ("GET", "/api/v1/ml/decisions", None), ("GET", "/api/v1/observability/metrics", None), ("GET", "/api/v1/observability/runs", None)]
        for method, path, body in protegidas:
            code, _, _ = self.req(method, path, body)
            self.add(f"Sin credenciales: {method} {path}", OK if code in (401, 403) else ALTA, f"HTTP {code}")
            code, _, _ = self.req(method, path, body, {"X-API-Key": "llave-inventada", "Authorization": "Bearer eyJhbGciOiJub25lIn0.eyJzdWIiOiJ4In0."})
            self.add(f"Credenciales falsas (llave inventada + JWT sin firma): {method} {path}", OK if code in (401, 403) else ALTA, f"HTTP {code}")
        if self.key:
            code, _, _ = self.req("POST", "/api/v1/ml/match", protegidas[0][2], {"X-API-Key": self.key})
            self.add("Llave válida (control positivo)", OK if code == 200 else MEDIA, f"HTTP {code}")
        # 4. Métodos HTTP
        for method in ("TRACE", "PUT", "DELETE"):
            code, _, _ = self.req(method, "/api/v1/ml/match")
            self.add(f"Método {method} en /api/v1/ml/match", OK if code in (401, 403, 404, 405) else MEDIA, f"HTTP {code}")
        # 5. CORS
        _, h, _ = self.req("GET", "/api/v1/ml/health", headers={"Origin": "https://sitio-malicioso.example"})
        acao = {k.lower(): v for k, v in h.items()}.get("access-control-allow-origin")
        self.add("CORS desde un origen ajeno", ALTA if acao in ("*", "https://sitio-malicioso.example") else OK, f"Access-Control-Allow-Origin: {acao}" if acao else "no se permite (sin Access-Control-Allow-Origin)")
        # 6. Fuga de información en errores
        hdr = {"X-API-Key": self.key} if self.key else {}
        code, _, text = self.req("POST", "/api/v1/ml/match", b'{"a": "x", ', {**hdr, "Content-Type": "application/json"})
        leak = any(s in text for s in ("Traceback", "File \"/", "sqlalchemy", "psycopg"))
        self.add("JSON malformado", ALTA if leak or code >= 500 else OK, f"HTTP {code}, {'filtra traza' if leak else 'sin traza interna'}")
        # 7. Inyección SQL y recorrido de rutas
        for payload in ("' OR '1'='1", "1; DROP TABLE products; --", "\" UNION SELECT password FROM users --"):
            code, _, text = self.req("GET", "/api/v1/products?q=" + urllib.request.quote(payload))
            leak = any(s in text.lower() for s in ("syntax error", "sqlite", "psycopg", "traceback"))
            self.add(f"Inyección SQL en búsqueda: {payload}", ALTA if code >= 500 or leak else OK, f"HTTP {code}")
        for path in ("/api/v1/ml/..%2f..%2f..%2fetc%2fpasswd", "/api/v1/ml/dashboard/../../../../etc/passwd", "/static/..%2f..%2fapp%2fmain.py"):
            code, _, text = self.req("GET", path)
            self.add(f"Recorrido de rutas: {path}", ALTA if "root:" in text or "import " in text else OK, f"HTTP {code}")
        # 8. Métricas internas
        code, _, text = self.req("GET", "/metrics")
        self.add("GET /metrics sin token", ALTA if code == 200 and "todobarato_" in text else OK, f"HTTP {code}")
        # 9. Transporte
        if self.base.startswith("https://"):
            self.add("Transporte", OK, "HTTPS")
        else:
            self.add("Transporte", BAJA, "HTTP sin cifrar: en producción usar la URL de CloudFront (HTTPS, TLS 1.2+)")
        return self.rows

    def markdown(self) -> str:
        counts = {s: sum(1 for r in self.rows if r[1] == s) for s in (ALTA, MEDIA, BAJA, OK)}
        lines = [f"# Escaneo dinámico de seguridad · {self.base}", "", f"Fecha: {dt.datetime.now().astimezone():%Y-%m-%d %H:%M %Z} · "
                 f"{len(self.rows)} controles: {counts[OK]} OK, {counts[ALTA]} alta, {counts[MEDIA]} media, {counts[BAJA]} baja", "",
                 "| Control | Resultado | Detalle |", "|---|---|---|"]
        lines += [f"| {c} | {s} | {d} |" for c, s, d in self.rows]
        return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("base")
    parser.add_argument("--llave", help="llave de API válida (control positivo y errores con sesión)")
    parser.add_argument("--salida", help="archivo Markdown con el informe")
    args = parser.parse_args()
    scanner = Scanner(args.base, args.llave)
    scanner.run()
    report = scanner.markdown()
    print(report)
    if args.salida:
        with open(args.salida, "w", encoding="utf-8") as f:
            f.write(report)
    return 1 if any(r[1] == ALTA for r in scanner.rows) else 0


if __name__ == "__main__":
    sys.exit(main())
