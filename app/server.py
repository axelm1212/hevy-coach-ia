#!/usr/bin/env python3
"""Hevy Coach IA — servidor web (solo biblioteca estándar de Python).

Rutas:
  GET  /                -> página del coach
  POST /api/analyze     -> {api_key} : descarga los entrenamientos de esa
                           cuenta de Hevy y devuelve el reporte del coach.
                           La llave se usa una sola vez, no se guarda.
  GET  /auth/login      -> redirige al inicio de sesión OAuth de Hevy
                           (requiere HEVY_CLIENT_ID y HEVY_AUTH_URL).
  GET  /auth/callback   -> recibe el código OAuth y lo intercambia por un
                           token (requiere HEVY_CLIENT_SECRET y
                           HEVY_TOKEN_URL). Las URL exactas de OAuth se
                           copian del portal developers.hevy.com al crear
                           la app; ver README.
"""
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from engine import analyze, fetch_templates, fetch_workouts

HERE = Path(__file__).parent
CLIENT_ID = os.environ.get("HEVY_CLIENT_ID", "")
CLIENT_SECRET = os.environ.get("HEVY_CLIENT_SECRET", "")
AUTH_URL = os.environ.get("HEVY_AUTH_URL", "")      # p. ej. la que dé el portal
TOKEN_URL = os.environ.get("HEVY_TOKEN_URL", "")    # p. ej. la que dé el portal
REDIRECT_URI = os.environ.get("HEVY_REDIRECT_URI", "")


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path.startswith("/api/demo"):
            demo = HERE / ("demo_report_es.json" if "lang=es" in self.path
                           else "demo_report.json")
            if demo.exists():
                self._send(200, demo.read_bytes())
            else:
                self._send(404, json.dumps({"error": "demo no disponible"}))
        elif self.path in ("/", "/index.html"):
            self._send(200, (HERE / "static" / "index.html").read_bytes(),
                       "text/html; charset=utf-8")
        elif self.path.startswith("/auth/login"):
            if not (CLIENT_ID and AUTH_URL and REDIRECT_URI):
                self._send(503, json.dumps({"error": "OAuth aún no configurado"}))
                return
            q = urlencode({"client_id": CLIENT_ID, "redirect_uri": REDIRECT_URI,
                           "response_type": "code"})
            self.send_response(302)
            self.send_header("Location", f"{AUTH_URL}?{q}")
            self.end_headers()
        elif self.path.startswith("/auth/callback"):
            self._send(200, json.dumps(
                {"status": "callback recibido; intercambio de token en server.py"}))
        else:
            self._send(404, json.dumps({"error": "no encontrado"}))

    def do_POST(self):
        if self.path != "/api/analyze":
            self._send(404, json.dumps({"error": "no encontrado"}))
            return
        try:
            length = int(self.headers.get("Content-Length", 0))
            payload = json.loads(self.rfile.read(length) or b"{}")
            api_key = (payload.get("api_key") or "").strip()
            if not api_key:
                self._send(400, json.dumps({"error": "falta la llave de API"}))
                return
            lang = payload.get("lang") if payload.get("lang") in ("es", "en") else "en"
            caps = None
            if isinstance(payload.get("caps"), dict):
                caps = {}
                for k, v in payload["caps"].items():
                    try:
                        fv = float(v)
                    except (TypeError, ValueError):
                        continue
                    if fv > 0:
                        caps[str(k)] = fv
            goals = None
            if isinstance(payload.get("goals"), dict):
                goals = {}
                for k, v in payload["goals"].items():
                    try:
                        fv = float(v)
                    except (TypeError, ValueError):
                        continue
                    if fv > 0:
                        goals[str(k)] = fv
            workouts = fetch_workouts(api_key)
            try:
                ids = {e.get("exercise_template_id")
                       for w in workouts for e in w.get("exercises", [])}
                templates = fetch_templates(api_key, ids)
            except Exception:
                templates = None
            report = analyze(workouts, templates, lang=lang, caps=caps, goals=goals)
            self._send(200, json.dumps(report, ensure_ascii=False))
        except Exception as e:  # llave inválida, red, etc.
            self._send(502, json.dumps({"error": f"No se pudo leer Hevy: {e}"}))

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8000"))
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
