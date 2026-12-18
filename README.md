<div align="center">

<img src="docs/fork/hero.png" alt="More from your Owlet Dashboard: push alerts with the app closed, a printable report, a care log, daily backups and Grafana" width="100%">

# Owlet Dashboard · community fork

**Push alerts, a printable report, a care log, backups and more.**<br>
Built on [Paul Bozzay](https://github.com/pbozzay)'s [Owlet Dashboard](https://github.com/pbozzay/owlet-dashboard), and offered back to it.

![4 merged into the original](https://img.shields.io/badge/merged_into_the_original-4-15803d?style=for-the-badge)
![8 features](https://img.shields.io/badge/features-8-6d28d9?style=for-the-badge)
![2 guides](https://img.shields.io/badge/guides-2-8b5cf6?style=for-the-badge)
![16 fixes](https://img.shields.io/badge/fixes-16-8b5cf6?style=for-the-badge)
![every branch tested](https://img.shields.io/badge/every_branch-tested-15803d?style=for-the-badge)
![optional features are off by default](https://img.shields.io/badge/optional_features-off_by_default-44403c?style=for-the-badge)

[What's new](#whats-new) · [All branches](#all-branches) · [How it was tested](#how-it-was-tested) · [Thanks](#thanks)

</div>

> **Thank you, Paul.** Owlet Dashboard has been a real help to our family: a calm way to read a night, and a private home for data we care about. This fork is our way of giving something back.

> ✅ **Four of these are now part of the original.** Paul reviewed, polished and merged Web Push ([#19](https://github.com/pbozzay/owlet-dashboard/pull/19)), the resilient collector ([#22](https://github.com/pbozzay/owlet-dashboard/pull/22)), the live-oxygen line on Tonight ([#23](https://github.com/pbozzay/owlet-dashboard/pull/23)) and the full-history CSV export ([#24](https://github.com/pbozzay/owlet-dashboard/pull/24)). Thank you for the care you put into each one.

## What's new

<table>
  <tr>
    <td width="33%" valign="top">
      <a href="https://github.com/pbozzay/owlet-dashboard/pull/19"><img src="docs/fork/card-web-push.png" alt="Settings: push notifications and low-oxygen alerts for this device, as first proposed"></a><br>
      <b>Push alerts, app closed</b> · merged ✅<br>
      Now in the original, with per-device choices. The image shows the first proposal.
    </td>
    <td width="33%" valign="top">
      <a href="https://github.com/claroscuro24/owlet-dashboard/tree/feature/printable-report"><img src="docs/fork/card-printable-report.png" alt="Printable report with a summary, one row per day and alerts grouped by day"></a><br>
      <b>A report you can print</b><br>
      7, 14 or 30 days on one page. Print it or save it as PDF.
    </td>
    <td width="33%" valign="top">
      <a href="https://github.com/claroscuro24/owlet-dashboard/tree/feature/more-care-events"><img src="docs/fork/card-care-log.png" alt="Care log sheet with diaper, medicine, bath, weight and note"></a><br>
      <b>Care log</b><br>
      Diaper, medicine, bath, weight and notes, next to feeds.
    </td>
  </tr>
  <tr>
    <td width="33%" valign="top">
      <a href="https://github.com/claroscuro24/owlet-dashboard/tree/feature/charge-reminder"><img src="docs/fork/card-charge-reminder.png" alt="Charge reminder setting with a time picker"></a><br>
      <b>Charge reminder</b><br>
      A nudge at bedtime if the sock is off its charger and low.
    </td>
    <td width="33%" valign="top">
      <a href="https://github.com/pbozzay/owlet-dashboard/pull/23"><img src="docs/fork/card-measured-night.png" alt="Tonight stats, including the share of the night that was measured"></a><br>
      <b>How much was measured</b> · merged ✅<br>
      Now one line on Tonight: live five-minute blocks and the longest gap. The image shows the first proposal.
    </td>
    <td width="33%" valign="top">
      <a href="https://github.com/claroscuro24/owlet-dashboard/tree/feature/prometheus-metrics"><img src="docs/fork/card-grafana.png" alt="Sample Grafana dashboard with pulse rate, SpO2, battery and time since the last reading"></a><br>
      <b>Grafana and Prometheus</b><br>
      An opt-in <code>/metrics</code> endpoint and a ready-made dashboard.
    </td>
  </tr>
</table>

<sub>Every screenshot uses simulated data. Click one to open its branch or pull request.</sub>

## All branches

`main` is an unmodified copy of the original and can be behind it. Each change lives **on its own branch**, in one or two small commits, so each can become its own pull request. Every branch merges cleanly into v0.2.0 by itself. A few add lines in the same places (settings, the health check and the README), so after one is merged I rebase the others. Four have been merged into the original so far (#19, #22, #23 and #24) and were removed from the list below.

### Features

| | Branch | What you get | Default |
|:-:|---|---|:-:|
| 🔋 | [`charge-reminder`](https://github.com/claroscuro24/owlet-dashboard/tree/feature/charge-reminder) | A daily reminder to charge the sock, only when it is needed. Sent to the devices that chose battery alerts. | Off |
| 🖨️ | [`printable-report`](https://github.com/claroscuro24/owlet-dashboard/tree/feature/printable-report) | `/report`: sleep, pulse rate, SpO₂ and alerts by day, ready to print. | On |
| 📝 | [`more-care-events`](https://github.com/claroscuro24/owlet-dashboard/tree/feature/more-care-events) | Care log on Today: diaper, medicine, bath, weight, notes. | On |
| 😴 | [`sleep-sessions`](https://github.com/claroscuro24/owlet-dashboard/tree/feature/sleep-sessions) | One saved sleep summary per day, at `/api/sleep-days`. | On |
| 💾 | [`database-backups`](https://github.com/claroscuro24/owlet-dashboard/tree/feature/database-backups) | A verified copy of the database every day, keeping the newest N. | Off |
| 💓 | [`heartbeat`](https://github.com/claroscuro24/owlet-dashboard/tree/feature/heartbeat) | Pings an external monitor only while readings keep arriving. | Off |
| 🩺 | [`docker-healthcheck`](https://github.com/claroscuro24/owlet-dashboard/tree/feature/docker-healthcheck) | `docker ps` shows when the dashboard stops answering. | On |
| 📈 | [`prometheus-metrics`](https://github.com/claroscuro24/owlet-dashboard/tree/feature/prometheus-metrics) | `/metrics` behind a token, a setup guide and a Grafana dashboard. | Off |

### Guides

| | Branch | What it covers |
|:-:|---|---|
| 🔒 | [`tailscale-guide`](https://github.com/claroscuro24/owlet-dashboard/tree/docs/tailscale-guide) | Private access from your own devices, and adding the app to an iPhone Home Screen. |
| 🏠 | [`home-assistant-guide`](https://github.com/claroscuro24/owlet-dashboard/tree/docs/home-assistant-guide) | Sock battery and state in Home Assistant, with a bedtime charging automation. |

### Fixes

All sixteen are also on **one branch, [`fixes-for-0.2.0`](https://github.com/claroscuro24/owlet-dashboard/tree/fixes-for-0.2.0)**: one commit per fix on top of v0.2.0, most important first. Each commit passes the tests on its own, so any part of it can be taken.

| Branch | What it fixes |
|---|---|
| [`today-stale-readings`](https://github.com/claroscuro24/owlet-dashboard/tree/fix/today-stale-readings) | Today no longer shows the last vitals as live after the sock stops reporting or the server cannot be reached. |
| [`missed-alerts`](https://github.com/claroscuro24/owlet-dashboard/tree/fix/missed-alerts) | Low-oxygen alerts that were never sent (a dip that outlasts the 10-minute limit, a failed write, a dip still there after an outage) are sent. The level and the limit are unchanged. |
| [`tonight-timeline`](https://github.com/claroscuro24/owlet-dashboard/tree/fix/tonight-timeline) | Tonight's timeline is drawn for a night starting at any minute, and a server error shows as an error. |
| [`oxygen-state-window`](https://github.com/claroscuro24/owlet-dashboard/tree/fix/oxygen-state-window) | Supplemental oxygen switched on more than two weeks ago still shows as on. |
| [`rhythms-week-average`](https://github.com/claroscuro24/owlet-dashboard/tree/fix/rhythms-week-average) | The weekly SpO₂ average on Rhythms covers one week by date, not the last 336 rows. |
| [`push-slow-devices`](https://github.com/claroscuro24/owlet-dashboard/tree/fix/push-slow-devices) | An unreachable phone no longer delays pushes to the other devices and accounts. |
| [`history-import-lock`](https://github.com/claroscuro24/owlet-dashboard/tree/fix/history-import-lock) | A long history import no longer holds up live readings while it writes. |
| [`account-settings-kept`](https://github.com/claroscuro24/owlet-dashboard/tree/fix/account-settings-kept) | Two settings saved at once both stay; relinking keeps the poll interval and the desktop login. |
| [`startup-network-failure`](https://github.com/claroscuro24/owlet-dashboard/tree/fix/startup-network-failure) | Starting without network no longer asks you to sign in again; collection resumes by itself (also with `OWLET_EMAIL`/`OWLET_PASSWORD`), and disconnecting or relinking meanwhile is respected. |
| [`readiness-report-retry`](https://github.com/claroscuro24/owlet-dashboard/tree/fix/readiness-report-retry) | A failed write no longer skips that day's evening report. |
| [`challenge-timestamps`](https://github.com/claroscuro24/owlet-dashboard/tree/fix/challenge-timestamps) | Oxygen-challenge times without a time zone, or with a mistyped year, no longer break pages. |
| [`share-page-chart`](https://github.com/claroscuro24/owlet-dashboard/tree/fix/share-page-chart) | The share link finishes loading and draws its chart again. |
| [`malformed-requests`](https://github.com/claroscuro24/owlet-dashboard/tree/fix/malformed-requests) | Malformed JSON gets a 400 and a malformed share token a 404, not a 500. |
| [`oversized-integers`](https://github.com/claroscuro24/owlet-dashboard/tree/fix/oversized-integers) | Oversized page offsets, ids and account numbers get a 422, not a 500. |
| [`ios-touch-icons`](https://github.com/claroscuro24/owlet-dashboard/tree/fix/ios-touch-icons) | The iOS Home Screen icon loads (it returned 404). |
| [`docs-and-leftovers`](https://github.com/claroscuro24/owlet-dashboard/tree/fix/docs-and-leftovers) | Desktop redirect script and outdated notes in the docs. |

## How it was tested

- ✅ **Every branch passes the original test suite.** New behaviour has its own tests, each confirmed to fail when the change is removed.
- 🧩 **All branches together:** merged onto v0.2.0, 413 Python and 43 JavaScript tests pass.
- 📱 **Web Push end to end** on a locked iPhone (Home Screen app) and in Chrome, with a simulated sock, including the merged revision.
- 🖥️ **Interface changes** checked in a real browser against simulated data.
- 📈 **Metrics** validated with `promtool`, scraped by Prometheus and charted in Grafana.
- ⚠️ **Not tested:** Android, the Home Assistant guide on a live install, and the charge reminder on a phone.

## Safety first

This project shows trends. **It is not a medical monitor.** Push alerts and reminders can arrive late or not at all: they complement the Owlet app and the Base Station alarms and never replace them. Nothing here adds clinical thresholds, scores or assessments.

## Thanks

- **[Paul Bozzay](https://github.com/pbozzay)** — for creating Owlet Dashboard, for the care in its design, and for sharing it openly. Everything here stands on his work.
- **[Alberto Minetti](https://github.com/albertominetti)**, **[Cosmin Nechifor](https://github.com/CosminNechifor)** and **[tthom289](https://github.com/tthom289)** — whose contributions to the original (reading rollups, history backfill, baby pronouns) these branches build on.
- **[pywebpush](https://github.com/web-push-libs/pywebpush)** and **[pyowletapi](https://pypi.org/project/pyowletapi/)** — and the other libraries credited below.

<sub>Other branches in this repository (`release/*`, `multi-user`, `feature/desktop-mini-mode`, …) come from the original. The original README follows.</sub>

---

# Owlet Dashboard

The missing Owlet desktop app — an **unofficial**, open-source, provided-as-is history
collector and dashboard for Owlet Dream Sock / Smart Sock data. Not affiliated with or
endorsed by Owlet Baby Care.

Owlet Dashboard stores local historical vitals from the unofficial Owlet cloud API and shows oxygen, heart-rate, movement, and sleep/wake trends in a private web dashboard. It is designed for parents who want retrospective history beyond the short recent window shown in the Owlet app.

The Owlet app only exposes a short recent window. This server polls Owlet's unofficial cloud API via [`pyowletapi`](https://pypi.org/project/pyowletapi/), stores readings locally, and serves a simple historical dashboard.

> Safety note: this is for retrospective trend viewing only. Do **not** use it as a medical alerting system or as a replacement for the Owlet app/base station.

## Baby profile settings

The dashboard imports available name, birth date, and gender from the Owlet account
profile API when an account connects. One profile is selected automatically; if
there are several, choose the correct child under **Settings → Baby**.

You can still edit the name, date of birth, and she/he/they pronouns yourself.
Manual edits take precedence and survive **Refresh from Owlet**. Choose
**Use Owlet details instead of my edits** to clear those overrides. Missing or
unavailable profile data never prevents live readings from being collected.

## Screenshots

**Today** — live vitals with personal baselines, touch/drag/zoom charts, sleep at a glance,
and one-tap supplemental-O₂ logging:

![Today page](docs/screenshots/today.png)

| **Tonight** — the narrative night report | **Rhythms** — the pattern reader |
| --- | --- |
| ![Tonight page](docs/screenshots/tonight.png) | ![Rhythms page](docs/screenshots/rhythms.png) |

## Try it in two minutes — the Windows app

The fastest way in: **[download the desktop app from the releases
page](https://github.com/pbozzay/owlet-dashboard/releases/latest)**, run the installer.
On first launch it asks how you want to use it — no account, nothing to configure:

![The first-launch chooser](docs/screenshots/launcher.png)

There are three ways to run Owlet Dashboard, and the app can be any of them:

- **Standalone app — _Collect on this PC._** The app polls Owlet and stores everything
  locally (`%LOCALAPPDATA%\owlet-dashboard`), no server needed. The catch: it only
  records **while the app is open and the PC is awake**, so a closed laptop or sleeping
  PC leaves gaps in the full-detail data. Next time it runs, [history backfill](#history-backfill)
  fills them with Owlet's 10-minute averages. Great for trying it out or for travel.
- **Always-on server — the [Docker/Unraid deployment](#run-with-docker-recommended).** Runs 24/7
  and never sleeps, so you get gapless history. Reach it from any browser.
- **Connected viewer app — _Connect to a live server._** Point the desktop app at your
  always-on server's URL and it becomes a pure **viewer**: full 24/7 history, nothing
  lost when your PC sleeps, and **native Windows toast alerts** on your machine — without
  running a second collector. This is the best of both worlds if you already run the
  server.

Only run one collector per Owlet login: two collectors refresh the same Owlet token and
sign each other out. So if you have the server, use **Connect to a live server** rather
than _Collect on this PC_. You can switch modes anytime from the window's **Instance** menu.

Prefer to compile it yourself? Build steps live in
[`desktop/README.md`](desktop/README.md) (PyInstaller sidecar + Tauri shell).

## What it stores

Each poll stores:

- timestamp
- device serial
- heart rate
- oxygen saturation / SpO₂
- movement
- sleep state, when available
- battery
- skin temperature, when available
- raw normalized payload for future fields

## History backfill

The live feed only remembers the last few minutes, so time the collector was off used to be
lost. Owlet's own app draws its History screen from separate services that keep **10-minute
averages** of heart rate, SpO₂ and movement, plus minute-by-minute sleep states, for weeks.
Each collector now pulls those about a minute after it starts, then once a day:

**Settings → Device → Fill gaps from Owlet history** is on by default for each
linked account. Turning it off cancels its pending import and keeps existing data.
The status shows the last check and whether history was imported, already covered
by live readings, unavailable, or could not be fetched. `HISTORY_BACKFILL=false`
disables automatic imports for the entire server after restart and disables the
account toggles. The explicit command-line import below remains a manual action.

Empty responses do not mark the initial scan complete. Live readings take priority
even if they arrive during or after an import; adjacent averaged rows are removed.

- The first run reaches back `HISTORY_BACKFILL_DAYS` (default 365). Later runs refresh
  the last week, or the time since the last successful run plus overlap after a longer
  outage, capped at `HISTORY_BACKFILL_DAYS`. An increased lookback triggers a full rescan
  before returning to daily refreshes; the largest lookback already covered is remembered,
  so lowering and re-raising the setting does not rescan twice. Existing explicit
  settings are respected. Sleep requests use the account's explicit IANA timezone, or its
  stored UTC offset when the zone is left on "Auto"; imported timestamps remain UTC.
- Choose the correct child under **Settings → Baby** before backfilling. No profile
  means no import; the first child in an account is never assumed. If you need to
  change children after importing, remove the old backfilled rows first with the
  account-scoped `--remove` command below. Live readings are kept.
- Each window is stored as **one reading per minute** carrying the window's averages and
  that minute's sleep state, so the charts draw continuous (stepped) lines rather than dots.
  The window's min/max and sample count go in `raw_json`.
- Backfilled rows are tagged `raw_json.source = "owlet_history_backfill"`. They never replace
  a live reading, and minutes with live data in the same or an adjacent minute are skipped, so
  full-detail data always wins. Re-runs update earlier backfilled minutes in place and never
  delete older nights.
- Sign-in reuses the stored Firebase refresh token: no password, and the live Ayla session is
  untouched, so it does not count as a second collector.
- A run that fails (Owlet outage, rate limit) is retried within the hour, not the next day.

| Setting | Default | |
| --- | --- | --- |
| `HISTORY_BACKFILL` | `true` | set `false` to turn it off |
| `HISTORY_BACKFILL_DAYS` | `365` | how far back the first run reaches |
| `HISTORY_BACKFILL_INTERVAL_HOURS` | `24` | how often it runs |

Run it by hand, or undo it:

```bash
python -m app.owlet_history                 # backfill every linked sock now
python -m app.owlet_history --days 30
python -m app.owlet_history --remove        # delete backfilled rows; live readings stay
python -m app.owlet_history --account 2 --remove
# in Docker (run as the app's user, so the database files stay writable by it):
docker exec -u 1000 owlet-dashboard python -m app.owlet_history
```

Caveats: these are undocumented Owlet services, so they can change. They hold averages only,
so brief SpO₂ dips inside a 10-minute window aren't visible in backfilled time, and averaged
movement rarely crosses the awake threshold, so movement-based figures run low there. It was
verified with an EU Dream Sock (the requests send `version=smartSock4`); older socks may
reject that, in which case the job logs the error and live collection carries on.

## Run with Docker (recommended)

```bash
docker run -d --name owlet-dashboard \
  -p 8888:8888 \
  -v /path/to/appdata/owlet-dashboard:/data \
  ghcr.io/pbozzay/owlet-dashboard:latest
```

Images are published to the GitHub Container Registry
(`ghcr.io/pbozzay/owlet-dashboard:latest`, rebuilt on every push to main; each build is
also tagged with its commit SHA if you want to pin one).

The container stores everything in `/data` (SQLite database + WAL). It starts as
root only long enough to make that volume writable for the runtime user, then drops
privileges. By default it runs as uid/gid `1000:1000`; set `PUID`/`PGID` to match
your host share's owner if you prefer (on **Unraid**, the appdata share is usually
`nobody:users` = `99:100`):

```bash
docker run -d --name owlet-dashboard \
  -e PUID=99 -e PGID=100 \
  -p 8888:8888 \
  -v /mnt/user/appdata/owlet-dashboard:/data \
  ghcr.io/pbozzay/owlet-dashboard:latest
```

Put your reverse proxy (nginx, Nginx Proxy Manager, ...) in front of port 8888 with
HTTPS; the app trusts `X-Forwarded-*` headers. On Unraid: add a container using the
GHCR image, map `/data` to an appdata share, map the port, and (optionally) add
`PUID=99` / `PGID=100` variables so the database files are owned by `nobody:users`.
The container fixes `/data` ownership on startup, so a fresh install initializes its
own database with no manual `chown` needed.

Open the site, create an account (the first signup adopts any data from a
pre-multi-user database), and link your Owlet login on the onboarding page. Owlet
passwords are verified once with Owlet and never stored — only access tokens.
Region options: `world` (typical US/global account) or `europe` (EU account).

## Local development

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"   # .venv/bin/... on mac/linux
.venv/Scripts/python -m uvicorn app.main:app --host 127.0.0.1 --port 8888
```

Open:

- Sign in / sign up: <http://127.0.0.1:8888/>
- Health: <http://127.0.0.1:8888/api/health>
- All readings JSON (session required): <http://127.0.0.1:8888/api/readings>
- Recent readings JSON: <http://127.0.0.1:8888/api/readings?hours=24>
- Summary JSON: <http://127.0.0.1:8888/api/summary>

Dashboard features:

- installable PWA shell with manifest, icons, service worker, and an in-app install button
- live auto-refresh every 15 seconds with the countdown folded into the Refresh button
- first-load overlay that shows progress while readings load and charts draw, so the dashboard does not feel frozen during startup
- primary full-width vitals trace with synchronized drag/pan/zoom, plus a dotted red 85% SpO₂ reference line for spotting deeper drops
- top-bar device selector with `device=<serial>` URL filtering, compact mobile sock labels, and a one-row mobile control strip with live pulse, notification badge, O₂ challenge shortcut, battery, and refresh icon
- range, smoothing, overlay toggles, and export inside a single grouped main graph toolbar; raw points are the default, and smoothed lines keep offline/no-signal points at zero without letting them contribute to averages
- mobile defaults to a 6-hour range and uses direct horizontal touch-drag panning on time-series charts; desktop drag-select still zooms
- compact `O₂+` menu in the main graph header for creating oxygen challenges from the current graph window or manually entered times
- at-a-glance sleep card shows the current sleep/wake state with duration, while retaining 24h light/deep/awake totals underneath
- oxygen challenge tracking for marked off-oxygen windows, shown as blue chart bands and excluded from normal averages/stats
- mobile-safe oxygen challenge modal with an explicit Add new O₂ challenge form, editable start/end times, notes, delete action, per-challenge duration, avg/min O₂, avg HR, low/critical O₂ samples, sleep/awake time, and same-length prior-window comparison
- compact sleep/wake accessory strip directly under the main vitals trace with aligned time labels, time-based hover mapping, and hover-highlighted sleep-phase bands on the main chart
- optional full-height sleep/wake highlights on the main chart, with exact state windows or a "guess sleep windows" mode
- ballpark sleep/wake highlights exclude exact disconnected/no-signal spans and treat meaningful movement bursts as awake evidence
- compact O₂ trend companion chart inside the main vitals card, calculated after the primary dashboard renders, using a MACD-style 30m average vs 4h baseline signal with darker, thicker red/green bars and visible gaps across offline/missing-data periods
- synchronized horizontal time scrollbar for panning the visible window across all aligned charts, with extra history loaded behind the default range, lazy older-history loading near the left edge, and refreshes that preserve the current zoom/pan window unless the scrollbar is already at the latest edge
- grey disconnected/offline bands when Owlet reports zero-valued vitals or explicit sock disconnected/off flags, including stale nonzero vitals held during disconnects
- offline/no-signal readings are zeroed in the dashboard trace/table, kept in raw payloads for debugging, and excluded from averages, trends, and sleep analysis
- Owlet alert/notification capture for low oxygen, sock disconnect/off, heart-rate, battery, and base-power alerts emitted by Owlet/API data; measured SpO₂ dips are shown in stats/challenges/graphs but do not create notification-pane alerts
- BTC/ETH/XMR price glance powered by CoinGecko, plus an optional hidden-by-default BTC price overlay on the main vitals chart
- "today at a glance" latest vitals card plus top-bar battery indicator with percent and remaining-time tooltip when available
- breathing trend card comparing recent vs prior oxygen averages
- sleep/awake estimate using Owlet sleep-state codes (`1=awake`, `8=light sleep`, `15=deep sleep`)
- 5m/15m/30m/1h/6h/12h/daily drill-down averages for oxygen, HR, sleep, and awake time
- compact mobile layout with true fixed modals for notifications and oxygen challenges
- click a row to inspect that normalized reading
- CSV download for the current filtered view

Analytics endpoints:

- Insights: <http://127.0.0.1:8888/api/insights?hours=24>
- Hourly rollups: <http://127.0.0.1:8888/api/rollups?bucket=hour&hours=24>
- Daily rollups: <http://127.0.0.1:8888/api/rollups?bucket=day&hours=168>
- Notifications: <http://127.0.0.1:8888/api/notifications?hours=24>
- Oxygen challenges: <http://127.0.0.1:8888/api/oxygen-challenges?hours=24>
- Compact widget JSON: <http://127.0.0.1:8888/api/widget?hours=24>

The same compact widget payload is available on the tokenized share path at `/share/<token>/api/widget?hours=24`. iOS PWAs cannot create native Home Screen or Lock Screen widgets, but apps like Widgy or Scriptable can poll this JSON URL for a private glanceable widget.

## Internet access

Any HTTPS reverse proxy works; every page requires sign-in, so exposure is gated by
the app's own auth. Deployment notes live in [`docs/deployment.md`](docs/deployment.md).

## Run tests

```bash
.venv/Scripts/python -m pytest -q   # .venv/bin/... on mac/linux
```

## Built with

Credit to the open-source libraries this project stands on:

- [FastAPI](https://fastapi.tiangolo.com/) + [Uvicorn](https://www.uvicorn.org/) — web framework and ASGI server
- [pyowletapi](https://pypi.org/project/pyowletapi/) — unofficial Owlet cloud client
- [aiosqlite](https://github.com/omnilib/aiosqlite) — async SQLite storage
- [Pydantic](https://docs.pydantic.dev/) + [pydantic-settings](https://docs.pydantic.dev/latest/concepts/pydantic_settings/) — models and configuration
- [Chart.js](https://www.chartjs.org/) + [chartjs-plugin-zoom](https://www.chartjs.org/chartjs-plugin-zoom/latest/) + [Hammer.js](https://hammerjs.github.io/) — charts with drag/pan/zoom
- [argon2-cffi](https://argon2-cffi.readthedocs.io/) — password hashing
- [pytest](https://docs.pytest.org/) + [HTTPX](https://www.python-httpx.org/) + [Ruff](https://docs.astral.sh/ruff/) — tests and linting

## Notes on Owlet API fragility

Owlet has no documented public API for this. This project intentionally isolates the unofficial dependency in `app/owlet_client.py`, so if Owlet changes auth/endpoints, the storage/API/dashboard should remain intact and only the adapter should need updates.

Libraries I checked while scaffolding:

- `pyowletapi` — current PyPI package, used here.
- `jlamendo/ha-sensor.owlet` — Home Assistant integration using the modern API.
- `hmostafa17/owlet-dream-logger` — real-time logger/dashboard with more aggressive reconnect logic.
- `edfincham/owlet-sock-scraper` — Go + Postgres + Grafana approach.

## Next improvements

- Web Push for low-O₂ alerts on phones (works on iOS 16.4+ when the app is
  added to the Home Screen as a PWA): a service-worker push handler, push
  subscriptions stored per device, and the server sending a signed push
  (VAPID) when the poller writes a low-O₂ alert. Very buildable on top of
  what exists — the alert already creates a server-side notification row, so
  it's "send a push at that moment" plus a subscribe button.
- Retention/downsampling job so cold rollup computes stay fast as readings grow.
- Add daily sleep rollups in a `sessions` table.
- Add CSV export endpoint.
- Add Grafana/Prometheus option if you want more powerful charts.
