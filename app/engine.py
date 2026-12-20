#!/usr/bin/env python3
"""Motor de análisis del Hevy Coach IA v2 (cualquier cuenta de Hevy).

Mejoras v2:
- Historial por exercise_template_id: si Hevy renombra una plantilla
  (ES/EN), el historial NO se parte en dos.
- Balance por grupo muscular real (plantillas de la API), en series de
  los últimos 60 días, además del balance por nombre de rutina.
- Cada estancamiento trae una acción numérica calculada del historial
  del propio ejercicio (incremento típico, reps logradas, objetivo).
- Score semanal 0-100: consistencia 40 + racha 15 + balance 25 +
  progreso 20 (fórmula documentada en score()).
- Veredicto narrativo: la capa de lenguaje del coach, generada desde
  las señales del motor.
"""
import json
import urllib.request
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta

API = "https://api.hevyapp.com/v1"

PUSH = ("pecho", "push", "empuje", "chest", "p/t/h")
PULL = ("espalda", "pull", "jalón", "jalon", "back", "e/b/a")
LEGS = ("pierna", "leg", "p/p", "cuádriceps", "cuadriceps")
CARDIO = ("caminadora", "elíptica", "eliptica", "escaladora", "cardio",
          "treadmill", "cycling", "ciclismo", "run", "correr")

MUSCLE_GROUP = {
    "chest": "empuje", "triceps": "empuje", "shoulders": "empuje",
    "back": "jalón", "upper_back": "jalón", "lats": "jalón",
    "lower_back": "jalón", "biceps": "jalón", "forearms": "jalón",
    "traps": "jalón",
    "quadriceps": "pierna", "hamstrings": "pierna", "glutes": "pierna",
    "calves": "pierna", "adductors": "pierna", "abductors": "pierna",
    "abdominals": "core",
}


def classify(title):
    t = (title or "").lower()
    if any(k in t for k in CARDIO):
        return "cardio"
    if any(k in t for k in LEGS) or t.startswith("p/p"):
        return "pierna"
    if any(k in t for k in PULL) or t.startswith("e/b/a"):
        return "jalón"
    if any(k in t for k in PUSH) or t.startswith("p/t/h"):
        return "empuje"
    return "otro"


def _get(path, api_key, bearer=False):
    headers = {"Accept": "application/json"}
    if bearer:
        headers["Authorization"] = f"Bearer {api_key}"
    else:
        headers["api-key"] = api_key
    req = urllib.request.Request(f"{API}{path}", headers=headers)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def fetch_workouts(api_key, bearer=False):
    workouts, page = [], 1
    while True:
        batch = _get(f"/workouts?page={page}&pageSize=10", api_key,
                     bearer).get("workouts", [])
        workouts.extend(batch)
        if len(batch) < 10:
            return workouts
        page += 1


def fetch_templates(api_key, extra_ids=(), bearer=False):
    """id de plantilla -> grupo muscular primario (para el balance real).

    El listado paginado no siempre incluye las plantillas personalizadas
    del usuario; los ids que falten se resuelven uno por uno.
    """
    templates, page = {}, 1
    while True:
        data = _get(f"/exercise_templates?page={page}&pageSize=100", api_key,
                    bearer)
        for t in data.get("exercise_templates", []):
            templates[t["id"]] = t.get("primary_muscle_group")
        if page >= data.get("page_count", 1):
            break
        page += 1
    for tid in extra_ids:
        if tid and tid not in templates:
            try:
                t = _get(f"/exercise_templates/{tid}", api_key, bearer)
                templates[tid] = t.get("primary_muscle_group")
            except Exception:
                pass
    return templates


TEXTS = {
    "es": {
        "strat_long": "Lleva más de 6 meses: cambia la variante o el agarre por 3–4 semanas y regresa a intentar el récord.",
        "strat_direct": "Sobrecarga directa: el peso ya está dominado a esas reps.",
        "action": "Intenta {t} {u} buscando {tr} reps sólidas. Si no sale, trabaja a {b} {u} por {br} reps y reintenta en 2 semanas. {s}",
        "f_plateau": "Tu mayor fuga de progreso es {e}: {kg} {u} sin mejorar en {d} días ({n} sesiones). ",
        "f_leg": "La pierna es solo el {p}% de tu trabajo reciente; con una sesión semanal fija, el balance y el volumen total se corrigen solos.",
        "f_vol": "El volumen cayó {p}% en 28 días con la misma cantidad de sesiones: no es constancia, es intensidad por sesión.",
        "f_prs": "No todo es alerta: rompiste {n} récords en 30 días, el más reciente {e} con {kg} {u}.",
        "f_ghost": "Tienes {n} ejercicios fantasma que antes eran fijos y llevan más de 60 días sin aparecer, como {e} (última vez el {d}).",
        "verdict_stuck": "Score {s}/100. Constancia de {w} semanas seguidas, con {n} ejercicios estancados que ya tienen plan de ataque.",
        "verdict_clean": "Score {s}/100. Constancia de {w} semanas seguidas, sin estancamientos claros: a seguir empujando.",
        "cap_ceiling_text": "Ya estás en el techo de tu equipo ({c} {u}): aquí el progreso ya no es peso, es reps — trabaja a {c} {u} buscando {tr} reps o cambia a una variante con más recorrido.",
        "cap_clamp": "Objetivo limitado por tu equipo (máx. {c} {u}).",
        "f_caps": "{n} ejercicio(s) ya están en el techo de su equipo, como {e} ({c} {u}): ahí el plan es reps y variantes, no más peso.",
        "g_achieved": "Meta alcanzada 🎉 — súbela cuando quieras.",
        "g_eta": "Vas en {p}% — a tu ritmo de los últimos 90 días (~{r} {u}/semana) llegas en ~{w} semanas ({d}).",
        "g_stalled": "Vas en {p}% — pero este ejercicio está estancado: primero hay que romper el estancamiento (ver el plan arriba) para retomar el camino.",
        "g_noprog": "Vas en {p}% — sin avance en los últimos 90 días, así que no hay pronóstico honesto todavía.",
        "g_long": "Vas en {p}% — a tu ritmo reciente es meta de largo plazo (más de un año), así que un pronóstico fino no sería honesto. Meta intermedia sugerida: {m} {u}.",
        "f_adh": "Cumplimiento de tu propio plan en 8 semanas: {g} es la fuga — hiciste {d} de {p} sesiones que tu patrón marca ({pc}%).",
    },
    "en": {
        "strat_long": "Over 6 months stuck: switch the variation or grip for 3–4 weeks, then come back for the record.",
        "strat_direct": "Direct overload: the weight is already mastered at those reps.",
        "action": "Try {t} {u} for {tr} solid reps. If it doesn't move, work at {b} {u} for {br} reps and retry in 2 weeks. {s}",
        "f_plateau": "Your biggest progress leak is {e}: {kg} {u} unimproved for {d} days ({n} sessions). ",
        "f_leg": "Legs are only {p}% of your recent work; one fixed leg session a week fixes the balance and the total volume on its own.",
        "f_vol": "Volume dropped {p}% in 28 days with the same number of sessions: it's not consistency, it's per-session intensity.",
        "f_prs": "Not all alerts: you set {n} PRs in 30 days, the latest {e} at {kg} {u}.",
        "f_ghost": "You have {n} ghost exercises that used to be staples and haven't shown up in over 60 days, like {e} (last done {d}).",
        "verdict_stuck": "Score {s}/100. {w} straight weeks of consistency, with {n} stalled exercises that now have an attack plan.",
        "verdict_clean": "Score {s}/100. {w} straight weeks of consistency and no clear stalls: keep pushing.",
        "cap_ceiling_text": "You're at your equipment ceiling ({c} {u}): progress here is reps, not weight — work at {c} {u} for {tr} reps or switch to a variation with more room.",
        "cap_clamp": "Target limited by your equipment (max {c} {u}).",
        "f_caps": "{n} exercise(s) are already at their equipment ceiling, like {e} ({c} {u}): the plan there is reps and variations, not more weight.",
        "g_achieved": "Goal reached 🎉 — raise it whenever you want.",
        "g_eta": "You're at {p}% — at your last-90-days pace (~{r} {u}/week) you get there in ~{w} weeks ({d}).",
        "g_stalled": "You're at {p}% — but this lift is stalled: break the plateau first (see the plan above) to get back on track.",
        "g_noprog": "You're at {p}% — no progress in the last 90 days, so there's no honest ETA yet.",
        "g_long": "You're at {p}% — at your recent pace this is a long-term goal (over a year), so a fine-grained ETA wouldn't be honest. Suggested milestone: {m} {u}.",
        "f_adh": "Adherence to your own plan over 8 weeks: {g} is the leak — you did {d} of {p} planned sessions ({pc}%).",
    },
}


def _typical_step(hist, best_kg):
    weights = sorted({kg for _, _, _, ws in hist for kg in ws if kg})
    # Incremento típico: la diferencia más común entre pesos distintos,
    # redondeada a 0.5 kg (el mínimo crudo sale de ruido de registro,
    # p. ej. conversiones de lb: 45.01 kg).
    diffs = [round((b - a) * 2) / 2 for a, b in zip(weights, weights[1:])
             if 0.5 <= b - a <= best_kg * 0.25]
    return (Counter(diffs).most_common(1)[0][0] if diffs
            else 1.0 if best_kg < 20 else 2.5)


def _w(x, units):
    """Convierte un peso en kg a la unidad de exhibición (los textos)."""
    return round(x * 2.20462, 1) if units == "lb" else x


def _plateau_action(hist, best_kg, days_stuck, lang="es", cap=None, units="kg"):
    """Acción numérica desde el historial del ejercicio.

    hist: [(fecha, mejor_kg, mejores_reps_a_ese_kg, [pesos de la sesión])]
    cap: límite del equipo para este ejercicio (kg) o None. Si el objetivo
    calculado pasa del límite, el plan cambia: reps en el techo, no peso.
    """
    T = TEXTS[lang]
    step = _typical_step(hist, best_kg)
    reps_at_best = [r for _, kg, r, _ in hist if kg == best_kg and r]
    typical_reps = Counter(reps_at_best).most_common(1)[0][0] if reps_at_best else 8
    target_kg = round(best_kg + step, 2)
    target_reps = max(4, typical_reps - 2)
    strategy = T["strat_long"] if days_stuck >= 180 else T["strat_direct"]
    text = T["action"].format(t=_w(target_kg, units), tr=target_reps,
                              b=_w(round(best_kg * 0.9, 1), units),
                              br=typical_reps + 4, s=strategy, u=units)
    capped = False
    if cap and target_kg > cap:
        capped = True
        if best_kg >= cap:
            target_kg, target_reps = cap, typical_reps + 4
            strategy = T["cap_ceiling_text"].format(c=_w(cap, units),
                                                    tr=target_reps, u=units)
            text = strategy
        else:
            target_kg = cap
            text = (T["action"].format(t=_w(target_kg, units), tr=target_reps,
                                        b=_w(round(best_kg * 0.9, 1), units),
                                        br=typical_reps + 4, s=strategy, u=units)
                    + " " + T["cap_clamp"].format(c=_w(cap, units), u=units))
    return {
        "target_kg": target_kg, "target_reps": target_reps,
        "typical_reps_at_best": typical_reps,
        "backoff_kg": round(best_kg * 0.9, 1),
        "strategy": strategy, "text": text,
        "capped": capped, "cap_kg": cap if capped else None,
    }


def score(consistency_ratio, streak, shares, prs_count, vol_change):
    """0-100. Consistencia 40 (vs. tu propio ritmo típico), racha 15
    (llena a las 10 semanas), balance 25 (qué tan cerca de tercios
    iguales empuje/jalón/pierna) y progreso 20 (récords + volumen)."""
    c = 40 * max(0.0, min(1.0, consistency_ratio))
    s = min(15.0, streak * 1.5)
    if shares:
        dev = sum(abs(shares.get(k, 0) - 1 / 3) for k in ("empuje", "jalón", "pierna"))
        b = 25 * (1 - dev / (4 / 3))
    else:
        b = 0.0
    p = min(20.0, 2.5 * prs_count + 5 + (max(-10.0, min(10.0, vol_change or 0)) * 0.5))
    parts = {"consistencia": round(c), "racha": round(s),
             "balance": round(b), "progreso": round(p)}
    return {"total": round(c + s + b + p), "parts": parts}


def _goal_report(hist, target, today, is_stalled, lang="es", units="kg"):
    """Estado de una meta de peso: % de avance y pronóstico desde el ritmo real."""
    T = TEXTS[lang]
    best = max(kg for _, kg, _, _ in hist)
    pct = round(best / target * 100) if target else 0
    base = {"target_kg": target, "best_kg": best, "pct": min(pct, 100)}
    if best >= target:
        return {**base, "status": "achieved", "eta_weeks": None,
                "eta_date": None, "text": T["g_achieved"]}
    d90 = today - timedelta(days=90)
    past = [kg for d, kg, _, _ in hist if d <= d90]
    best90 = max(past) if past else hist[0][1]
    gain = best - best90
    if is_stalled:
        return {**base, "status": "stalled", "eta_weeks": None,
                "eta_date": None, "text": T["g_stalled"].format(p=pct)}
    if gain > 0:
        rate = gain / 13.0
        weeks = (target - best) / rate
        if weeks > 52:
            milestone = round((best + (target - best) * 0.25) * 2) / 2
            return {**base, "status": "long_term", "eta_weeks": None,
                    "eta_date": None,
                    "text": T["g_long"].format(p=pct, m=_w(milestone, units),
                                               u=units)}
        eta = today + timedelta(weeks=weeks)
        return {**base, "status": "on_track", "eta_weeks": round(weeks),
                "eta_date": eta.isoformat(),
                "text": T["g_eta"].format(p=pct, r=_w(round(rate, 1), units),
                                          w=round(weeks), d=eta.isoformat(),
                                          u=units)}
    return {**base, "status": "no_progress", "eta_weeks": None,
            "eta_date": None, "text": T["g_noprog"].format(p=pct)}


def analyze(workouts, templates=None, today=None, lang="es", caps=None, goals=None):
    units = "lb" if lang == "en" else "kg"  # la unidad sigue al idioma
    today = today or date.today()
    workouts = sorted(workouts, key=lambda w: w["start_time"])
    sessions = []                       # (fecha, título, grupo, volumen)
    ex = {}                             # clave -> {name, hist:[(f, kg, reps, [pesos])]}
    muscle_sets = Counter()             # grupo (empuje/jalón/...) últimos 60 días
    muscle_detail = Counter()
    for w in workouts:
        d = datetime.fromisoformat(w["start_time"].replace("Z", "+00:00")).date()
        vol = 0.0
        for e in w.get("exercises", []):
            key = e.get("exercise_template_id") or e.get("title", "?")
            best_kg, best_reps, ws = 0.0, 0, []
            for s in e.get("sets", []):
                kg, reps = s.get("weight_kg"), s.get("reps")
                if kg and reps:
                    vol += kg * reps
                    ws.append(kg)
                    if kg > best_kg:
                        best_kg, best_reps = kg, reps
                    elif kg == best_kg:
                        best_reps = max(best_reps, reps)
                if (today - d).days < 60 and templates is not None:
                    mg = MUSCLE_GROUP.get(templates.get(e.get("exercise_template_id")))
                    if mg:
                        muscle_sets[mg] += 1
                        muscle_detail[templates.get(e.get("exercise_template_id"))] += 1
            if best_kg:
                rec = ex.setdefault(key, {"name": e.get("title", "?"), "hist": []})
                rec["name"] = e.get("title", rec["name"])  # nombre más reciente
                rec["hist"].append((d, best_kg, best_reps, ws))
        sessions.append((d, w["title"], classify(w["title"]), vol))

    week_set = {d.isocalendar()[:2] for d, *_ in sessions}
    streak, cursor = 0, today.isocalendar()[:2]
    if cursor not in week_set:
        y, wk = cursor
        cursor = (date.fromisocalendar(y, wk, 1) - timedelta(days=7)).isocalendar()[:2]
    while cursor in week_set:
        streak += 1
        y, wk = cursor
        cursor = (date.fromisocalendar(y, wk, 1) - timedelta(days=7)).isocalendar()[:2]

    last28 = [s for s in sessions if (today - s[0]).days < 28]
    prev28 = [s for s in sessions if 28 <= (today - s[0]).days < 56]
    vol_last = sum(s[3] for s in last28)
    vol_prev = sum(s[3] for s in prev28)
    vol_change = round((vol_last / vol_prev - 1) * 100, 1) if vol_prev else None
    balance = Counter(s[2] for s in sessions
                      if (today - s[0]).days < 60 and s[2] != "cardio")

    # Ritmo típico del usuario: mediana de bloques de 28 días de su historia
    blocks = Counter()
    if sessions:
        start = sessions[0][0]
        for d, *_ in sessions:
            blocks[(d - start).days // 28] += 1
        counts = sorted(blocks.values())
        typical28 = counts[len(counts) // 2] if counts else len(last28)
    else:
        typical28 = len(last28)
    consistency_ratio = len(last28) / typical28 if typical28 else 1.0

    plateaus = []
    plat_by_key = {}
    for key, rec in ex.items():
        hist = rec["hist"]
        if len(hist) < 6:
            continue
        best_ever = max(kg for _, kg, _, _ in hist)
        d_best = max(d for d, kg, _, _ in hist if kg == best_ever)
        since = [h for h in hist if h[0] > d_best]
        days = (today - d_best).days
        if len(since) >= 5 and days >= 45:
            entry = {
                "exercise": rec["name"], "best_kg": best_ever,
                "best_date": str(d_best), "days_stuck": days,
                "sessions_since": len(since), "total_sessions": len(hist),
                "action": _plateau_action(hist, best_ever, days, lang,
                                          (caps or {}).get(rec["name"]), units),
            }
            plateaus.append(entry)
            plat_by_key[key] = entry
    plateaus.sort(key=lambda p: -p["sessions_since"])

    # Ejercicios fantasma: fijos antes (>=8 sesiones) y ausentes >60 días
    ghosts = []
    for rec in ex.values():
        hist = rec["hist"]
        if len(hist) >= 8 and (today - hist[-1][0]).days > 60:
            ghosts.append({"exercise": rec["name"], "sessions": len(hist),
                           "last_date": str(hist[-1][0]),
                           "best_kg": max(kg for _, kg, _, _ in hist)})
    ghosts.sort(key=lambda g: -g["sessions"])

    prs = []
    for rec in ex.values():
        hist = rec["hist"]
        best_ever = max(kg for _, kg, _, _ in hist)
        d_best = max(d for d, kg, _, _ in hist if kg == best_ever)
        if (today - d_best).days <= 30 and len(hist) >= 3:
            prs.append({"exercise": rec["name"], "best_kg": best_ever,
                        "date": str(d_best), "first_kg": hist[0][1],
                        "gain_kg": round(best_ever - hist[0][1], 1)})
    prs.sort(key=lambda p: p["date"], reverse=True)

    total_muscle = sum(muscle_sets.values())
    shares_m = ({k: v / total_muscle for k, v in muscle_sets.items()}
                if total_muscle else {})
    tot_bal = sum(balance.values())
    shares_r = ({k: v / tot_bal for k, v in balance.items()} if tot_bal else {})
    sc = score(consistency_ratio, streak, shares_m or shares_r,
               len(prs), vol_change)

    pattern = defaultdict(Counter)
    for d, title, *_ in sessions:
        if (today - d).days < 70:
            pattern[d.weekday()][title] += 1
    tomorrow = today + timedelta(days=1)
    nxt = pattern.get(tomorrow.weekday(), Counter()).most_common(1)
    routine = nxt[0][0] if nxt and nxt[0][1] >= 2 else None

    # Tarjeta de la siguiente sesión: ejercicios de la última vez que se
    # hizo esa rutina, con peso objetivo calculado por ejercicio.
    detail = []
    if routine:
        last_w = None
        for w in workouts:
            if w["title"] == routine:
                last_w = w
        if last_w:
            for e in last_w.get("exercises", []):
                key = e.get("exercise_template_id") or e.get("title", "?")
                tops = []
                for w2 in workouts:
                    for e2 in w2.get("exercises", []):
                        if (e2.get("exercise_template_id") or e2.get("title", "?")) == key:
                            tk, tr = 0.0, 0
                            for s in e2.get("sets", []):
                                kg, rp = s.get("weight_kg"), s.get("reps")
                                if kg and rp:
                                    if kg > tk:
                                        tk, tr = kg, rp
                                    elif kg == tk:
                                        tr = max(tr, rp)
                            if tk:
                                tops.append((tk, tr))
                if not tops:
                    continue
                last_kg, last_reps = tops[-1]
                prev = tops[-2] if len(tops) > 1 else None
                plat = plat_by_key.get(key)
                # El plan del estancamiento solo aplica si la última vez se
                # entrenó cerca del récord; si no (otra rutina, regreso,
                # registro ambiguo), manda la progresión normal.
                if plat and last_kg >= 0.9 * plat["best_kg"]:
                    t_kg, t_reps = plat["action"]["target_kg"], plat["action"]["target_reps"]
                elif prev and last_kg == prev[0] and last_reps >= prev[1] + 2:
                    t_kg = round(last_kg + _typical_step(ex[key]["hist"], last_kg), 1)
                    t_reps = max(4, last_reps - 2)
                else:
                    t_kg, t_reps = last_kg, last_reps + 1
                cap = (caps or {}).get(e.get("title", key))
                capped = False
                if cap and t_kg > cap:
                    capped = True
                    if last_kg >= cap:
                        t_kg, t_reps = cap, last_reps + 2
                    else:
                        t_kg = cap
                detail.append({"exercise": e.get("title", key),
                               "last_kg": last_kg, "last_reps": last_reps,
                               "target_kg": t_kg, "target_reps": t_reps,
                               "capped": capped,
                               "cap_kg": cap if capped else None})

    # --- Veredicto narrativo (capa de lenguaje del coach) ---
    T = TEXTS[lang]
    findings = []
    if plateaus:
        p0 = plateaus[0]
        findings.append(
            T["f_plateau"].format(e=p0["exercise"], kg=_w(p0["best_kg"], units),
                                  d=p0["days_stuck"], n=p0["sessions_since"],
                                  u=units)
            + p0["action"]["text"])
    leg_share = (shares_m or shares_r).get("pierna", 0)
    if leg_share and leg_share < 0.2:
        findings.append(T["f_leg"].format(p=round(leg_share * 100)))
    if vol_change is not None and vol_change <= -5:
        findings.append(T["f_vol"].format(p=abs(vol_change)))
    at_ceiling = [p for p in plateaus
                  if p["action"].get("capped") and p["best_kg"] >= p["action"]["cap_kg"]]
    if at_ceiling:
        c0 = at_ceiling[0]
        findings.append(T["f_caps"].format(n=len(at_ceiling), e=c0["exercise"],
                                           c=_w(c0["action"]["cap_kg"], units),
                                           u=units))
    if ghosts:
        g0 = ghosts[0]
        findings.append(T["f_ghost"].format(n=len(ghosts), e=g0["exercise"],
                                            d=g0["last_date"]))
    if prs:
        findings.append(T["f_prs"].format(n=len(prs), e=prs[0]["exercise"],
                                          kg=_w(prs[0]["best_kg"], units),
                                          u=units))
    verdict = (T["verdict_stuck"] if plateaus else T["verdict_clean"]).format(
        s=sc["total"], w=streak, n=len(plateaus))

    # --- metas de peso, serie de progresión y actividad (v5) ---
    stalled_names = {p["exercise"] for p in plateaus}
    weight_goals = []
    for gname, gtarget in (goals or {}).items():
        merged = sorted((h for v in ex.values() if v["name"] == gname
                         for h in v["hist"]))
        if merged:
            weight_goals.append({"exercise": gname, **_goal_report(
                merged, float(gtarget), today,
                gname in stalled_names, lang, units)})
    weight_goals.sort(key=lambda g: -g["pct"])

    top_ex = sorted((v for v in ex.values() if len(v["hist"]) >= 8),
                    key=lambda v: -len(v["hist"]))[:3]
    progress_series = []
    for v in top_ex:
        pts = [(d.isoformat(), kg) for d, kg, _, _ in v["hist"]]
        if len(pts) > 48:
            stepn = -(-len(pts) // 48)
            sampled = pts[::stepn]
            if sampled[-1] != pts[-1]:
                sampled.append(pts[-1])
            pts = sampled
        progress_series.append({"exercise": v["name"], "points": pts})

    act_counts = Counter()
    for wk in workouts:
        ds = str(wk.get("start_time", ""))[:10]
        if ds:
            act_counts[ds] += 1
    cutoff = (today - timedelta(days=182)).isoformat()
    activity = {d: c for d, c in sorted(act_counts.items()) if d >= cutoff}

    # --- cumplimiento del propio patrón de días (8 semanas) y volumen semanal ---
    pat_count = defaultdict(Counter)
    for d, _t, g, _v in sessions:
        if g and g != "cardio" and (today - d).days < 84:
            pat_count[d.weekday()][g] += 1
    pattern = {wd: c.most_common(1)[0][0] for wd, c in pat_count.items()
               if sum(c.values()) >= 3}
    sess_by_date = {}
    for d, _t, g, _v in sessions:
        sess_by_date.setdefault(d, set()).add(g)
    adh_map = {}
    cur = today - timedelta(days=55)
    while cur <= today:
        g = pattern.get(cur.weekday())
        if g:
            e = adh_map.setdefault(g, {"group": g, "planned": 0, "done": 0})
            e["planned"] += 1
            if g in sess_by_date.get(cur, set()):
                e["done"] += 1
        cur += timedelta(days=1)
    adherence = []
    for e in adh_map.values():
        if e["planned"] >= 4:
            e["pct"] = round(e["done"] / e["planned"] * 100)
            adherence.append(e)
    adherence.sort(key=lambda e: e["pct"])
    if adherence and adherence[0]["pct"] < 70:
        a0 = adherence[0]
        gname = {"empuje": "push", "jalón": "pull", "pierna": "legs"}.get(
            a0["group"], a0["group"]) if lang == "en" else a0["group"]
        findings.append(T["f_adh"].format(g=gname, d=a0["done"],
                                          p=a0["planned"], pc=a0["pct"]))

    wk_vol = {}
    for d, _t, _g, v in sessions:
        monday = d - timedelta(days=d.weekday())
        wk_vol[monday] = wk_vol.get(monday, 0) + v
    this_monday = today - timedelta(days=today.weekday())
    weekly_volume = [{"week_start": (this_monday - timedelta(weeks=i)).isoformat(),
                      "volume_kg": round(wk_vol.get(this_monday - timedelta(weeks=i), 0))}
                     for i in range(11, -1, -1)]

    return {
        "generated": str(today),
        "units": units,
        "total_workouts": len(sessions),
        "weekly_streak": streak,
        "workouts_last_28d": len(last28),
        "workouts_prev_28d": len(prev28),
        "volume_last_28d_kg": int(vol_last),
        "volume_change_pct": vol_change,
        "balance_last_60d": dict(balance),
        "balance_muscle_60d": dict(muscle_sets),
        "balance_muscle_detail": muscle_detail.most_common(8),
        "plateaus": plateaus[:6],
        "recent_prs": prs[:8],
        "next_session": {"date": str(tomorrow), "routine": routine},
        "next_session_detail": detail,
        "equipment_caps": {p["exercise"]: p["action"]["cap_kg"]
                           for p in plateaus if p["action"].get("capped")},
        "weight_goals": weight_goals,
        "progress_series": progress_series,
        "activity": activity,
        "adherence": adherence,
        "weekly_volume": weekly_volume,
        "ghost_exercises": ghosts[:10],
        "score": sc,
        "verdict": verdict,
        "findings": findings,
        "recent_10": [{"date": str(d), "title": t, "volume_kg": int(v)}
                      for d, t, _, v in sessions[-10:][::-1]],
    }
