# Grafana and Prometheus (optional)

The dashboard's own pages are enough for most families. If you already run
Prometheus and Grafana at home and want your own charts, Owlet Dashboard can
expose its latest readings in the Prometheus text format.

> This is for looking at trends. Prometheus and Grafana can both send alerts,
> but a scrape can be late or missing and neither knows why a value is absent.
> Do not build medical alerting on it. It does not replace the Owlet app or the
> Base Station alarms.

## 1. Turn the endpoint on

It is off until you set a token of at least 20 characters. Generate one:

```bash
openssl rand -hex 32
```

Put the value it prints in `.env` (or in the container's environment) and restart.
Paste the value itself: `.env` files do not run commands.

```text
METRICS_TOKEN=<the value printed above>
```

`/metrics` then answers only to `Authorization: Bearer <token>`; without
`METRICS_TOKEN` the path does not exist.

```bash
curl -H "Authorization: Bearer <token>" http://127.0.0.1:8888/metrics
```

## 2. What it exposes

One sample per linked account, labelled with the account's numeric id only.
No names, e-mail addresses or device serials are exposed. The token gives
access to every linked account, so treat it like the share token.

| Metric | Meaning |
|---|---|
| `owlet_heart_rate_bpm` | Pulse rate from the latest reading |
| `owlet_oxygen_saturation_percent` | SpO₂ from the latest reading |
| `owlet_oxygen_saturation_10_reading_average_percent` | Owlet's smoothed SpO₂ |
| `owlet_movement`, `owlet_skin_temperature` | As reported by the sock |
| `owlet_battery_percent`, `owlet_battery_remaining_seconds` | Sock battery |
| `owlet_signal_strength` | Sock to Base Station signal |
| `owlet_sock_charging`, `owlet_sock_off`, `owlet_sock_disconnected` | 1 or 0 |
| `owlet_last_reading_timestamp_seconds` | When the newest reading was stored |
| `owlet_collecting`, `owlet_linked_accounts`, `owlet_dashboard_info` | The dashboard itself |

Values are left out, not repeated, when the newest reading is more than five
minutes old, and pulse rate, SpO₂, movement and temperature are also left out
while the sock is off or disconnected. A gap in a chart means "no fresh
reading", which is what you want to see.

## 3. Scrape it

```yaml
# prometheus.yml
scrape_configs:
  - job_name: owlet-dashboard
    scrape_interval: 15s
    metrics_path: /metrics
    authorization:
      type: Bearer
      credentials_file: /etc/prometheus/owlet_metrics_token
    static_configs:
      - targets: ["owlet-dashboard:8888"]
```

Keep the token in a file readable only by Prometheus rather than in the
config. Prometheus then holds a second copy of the readings: give it the same
care as the dashboard's database, and keep both off the public internet.

## 4. Import the dashboard

In Grafana choose **Dashboards → New → Import**, upload
[`docs/grafana/owlet-dashboard.json`](grafana/owlet-dashboard.json) and pick
your Prometheus data source. It shows the latest pulse rate, SpO₂, battery and
time since the last reading, and their history. It has no thresholds, colours
or alert rules on purpose.
