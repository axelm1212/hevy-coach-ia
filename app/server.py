#!/usr/bin/env python3
"""Hevy Coach IA — servidor web (solo biblioteca estándar de Python).

Rutas:
  GET  /                -> página del coach
  POST /api/analyze     -> {api_key} : descarga los entrenamientos de esa
                           cuenta de Hevy y devuelve el reporte del coach.
                           La llave se usa una sola vez, no se guarda.
  GET  /auth/login      -> redirige al inicio de sesión OAuth de Hevy
                           (requiere HEVY_CLIENT_ID y HEVY_AUTH_URL).
  GET  /auth/callback   -> recibe el código OAuth, lo intercambia por un
                           token, descarga los entrenamientos con el token
                           y devuelve la página con el reporte ya cargado
                           (en inglés y español). El token no se guarda.
"""
import datetime
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse
from urllib.request import Request, urlopen

from engine import analyze, fetch_templates, fetch_workouts

HERE = Path(__file__).parent


def _parse_day(value):
    """Fecha local del usuario (YYYY-MM-DD) -> date, o None si no es válida."""
    try:
        return datetime.date.fromisoformat(str(value)) if value else None
    except ValueError:
        return None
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
        elif self.path in ("/privacy", "/privacy.html"):
            self._send(200, (HERE / "static" / "privacy.html").read_bytes(),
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
            self._oauth_callback()
        else:
            self._send(404, json.dumps({"error": "no encontrado"}))

    def _oauth_error(self, msg):
        page = ("<!DOCTYPE html><meta charset='utf-8'>"
                "<body style='background:#000;color:#f5f5f5;font-family:sans-serif;"
                "text-align:center;padding:60px 20px'>"
                f"<h2>Hevy Coach IA</h2><p>{msg}</p>"
                "<p><a style='color:#4ade80' href='/'>← Back / Volver</a></p>")
        self._send(400, page, "text/html; charset=utf-8")

    def _oauth_callback(self):
        qs = parse_qs(urlparse(self.path).query)
        if "error" in qs:
            return self._oauth_error(
                "Hevy authorization was not completed. / "
                "La autorización de Hevy no se completó.")
        code = (qs.get("code") or [""])[0]
        if not code or not (CLIENT_ID and CLIENT_SECRET and TOKEN_URL):
            return self._oauth_error(
                "OAuth is not fully configured yet. / "
                "OAuth aún no está configurado por completo.")
        try:
            body = urlencode({
                "grant_type": "authorization_code", "code": code,
                "redirect_uri": REDIRECT_URI, "client_id": CLIENT_ID,
                "client_secret": CLIENT_SECRET}).encode()
            req = Request(TOKEN_URL, data=body, headers={
                "Content-Type": "application/x-www-form-urlencoded",
                "Accept": "application/json"})
            with urlopen(req, timeout=30) as r:
                token = json.load(r).get("access_token", "")
        except Exception:
            token = ""
        if not token:
            return self._oauth_error(
                "Could not exchange the authorization code. Try again. / "
                "No se pudo intercambiar el código de autorización. Reintenta.")
        workouts, bearer = None, False
        for bearer in (False, True):
            try:
                workouts = fetch_workouts(token, bearer=bearer)
                break
            except Exception:
                workouts = None
        if workouts is None:
            return self._oauth_error(
                "Could not read your Hevy workouts with the authorized token. / "
                "No se pudieron leer tus entrenamientos con el token autorizado.")
        try:
            ids = {e.get("exercise_template_id")
                   for w in workouts for e in w.get("exercises", [])}
            templates = fetch_templates(token, ids, bearer=bearer)
        except Exception:
            templates = None
        reps = {}
        for lg in ("en", "es"):
            cookie = self.headers.get("Cookie") or ""
            local = next((part.split("=", 1)[1] for part in cookie.split(";")
                          if part.strip().startswith("localdate=")), None)
            today = _parse_day(local)
            reps[lg] = analyze(workouts, templates, today=today, lang=lg)
        blob = json.dumps(reps, ensure_ascii=False).replace("</", "<\\/")
        html = (HERE / "static" / "index.html").read_text(encoding="utf-8")
        inject = ("<style>#connect-card{display:none}</style>"
                  f"<script>window.__OAUTH = {blob};</script>"
                  "<script>window.addEventListener('DOMContentLoaded', function(){"
                  " if (window.__OAUTH) { LAST_MODE = 'oauth';"
                  " render(window.__OAUTH[LANG]); } });</script>")
        self._send(200, html.replace("</body>", inject + "</body>"),
                   "text/html; charset=utf-8")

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
            report = analyze(workouts, templates, today=_parse_day(payload.get("today")),
                             lang=lang, caps=caps, goals=goals)
            self._send(200, json.dumps(report, ensure_ascii=False))
        except Exception as e:  # llave inválida, red, etc.
            self._send(502, json.dumps({"error": f"No se pudo leer Hevy: {e}"}))

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8000"))
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
