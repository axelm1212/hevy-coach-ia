# Hevy Coach IA

**Hevy Trainer is for people without a program. This coach is for people who
already have one, and want it audited.**

An AI coach that reads your full Hevy history through the official API and
tells you what the app doesn't: how long you've been stuck on each lift (in
days *and* sessions), whether your split is balanced, whether your volume is
trending up or down, which exercises you quietly abandoned, and what your next
session should look like, weights included.

Built for the **Hevy Labs** competition, category **AI and agents**.

## What it does

- **Coach verdict**: a short written narrative from your data: what's
  working, what's leaking progress, and the week's focus.
- **This week's focus**: the three concrete actions for the week, picked
  from your own data: attack your top plateau, fix your adherence leak,
  and the key target of your next session.
- **Weekly score 0–100**: consistency 40 (vs. your own typical rhythm),
  streak 15, balance 25 (push/pull/legs closeness to equal thirds),
  progress 20 (recent PRs + volume trend).
- **Plateaus with a plan**: every stall ships a numeric action computed from
  that exercise's own history: its typical weight increment, a target weight
  and reps, and a 90% back-off option.
- **Next-session card**: your next workout per your own weekday pattern,
  with a target weight for every exercise.
- **Equipment limits**: set the max weight of any machine at your gym (or
  how much fits on a barbell) and the coach will never recommend past it:
  at the ceiling, the plan switches from weight to reps.
- **Weight goals**: set a target weight for any lift and the coach tracks
  your percentage and estimates when you'll reach it at your real pace
  (or tells you honestly when there's no honest ETA).
- **Progression chart**: your session-best line over time for your most
  trained lifts, PRs marked.
- **Consistency calendar**: a 26-week heatmap of your training days.
- **Bilingual, units included**: switch between English and Spanish and
  everything follows, generated texts included: Spanish shows kilograms,
  English shows pounds.
- **Tabbed deep-dive**: Progress, Consistency and History tabs under the
  always-visible verdict, next session and stalled lifts.
- **Plan adherence**: the coach learns your own weekday pattern and
  reports how many of your planned sessions you actually did, per split.
- **Weekly volume chart**: your last 12 weeks of training volume.
- **Ghost exercises**: lifts that used to be staples and vanished 60+ days
  ago.
- **Real muscle-group balance**: sets per muscle group from the API's
  exercise templates (Hevy calls them `lats` / `upper_back`, not `back`).
- **Rename-proof history**: exercises are tracked by template id, so when
  Hevy renames a template (EN/ES) the history stays in one piece.
- **Demo mode**: one click, no account: a full report from a real athlete's
  (aggregated) history.
- **Shareable score card**: your score, streak and balance as an image.
- **EN / ES**: English by default, Spanish one tap away.
- **Hevy-native look**: blue primary actions, dark rounded cards, the
  weekly score in a blue ring, gold PR markers and a dot consistency
  calendar, so it feels like part of Hevy rather than a separate tool.
  Equipment limits and weight goals live in a Settings panel at the
  bottom of the page, out of the way until you need them.

## Run it locally

No dependencies: Python 3 standard library only.

```bash
cd app
python3 server.py          # http://localhost:8000
```

Open the page and either try the demo or paste your Hevy Pro API key
(Hevy → Settings → Developer). The key is used once to fetch your workouts
and is never stored.

## Deploy

Any Python host works (Render, Railway, Fly.io, a VPS…):

- Start command: `python3 app/server.py` (respects `$PORT`)
- No build step, no dependencies.

## OAuth (public version)

The contest version connects accounts with Hevy OAuth instead of API keys:

1. Create the app at [developers.hevy.com](https://developers.hevy.com).
2. Set the environment variables with the values the portal shows:
   `HEVY_CLIENT_ID`, `HEVY_CLIENT_SECRET`, `HEVY_AUTH_URL`, `HEVY_TOKEN_URL`,
   `HEVY_REDIRECT_URI`.
3. `/auth/login` and `/auth/callback` in `app/server.py` are wired for that
   flow. An unreviewed app works for up to 10 Hevy accounts, enough for the
   Labs judges.

## Hevy Labs entry checklist

- [x] OAuth app created on developers.hevy.com (read-only scopes)
- [x] Live link deployed and the full OAuth flow tested end to end
- [x] This repo public
- [ ] 3 screenshots of the coach panel
- [ ] Intake form submitted at developers.hevy.com/labs before Jan 16, 2027
