# Home Assistant

Owlet Dashboard already exposes a small read-only JSON summary that Home
Assistant can poll with its built-in
[RESTful integration](https://www.home-assistant.io/integrations/rest/). No
add-on or custom component is needed.

This is for convenience automations around the device, such as a reminder that
the sock is off its charger at bedtime. It is not an alarm: Home Assistant polls
on a timer, either side can be offline, and a missed poll looks the same as "all
fine". Keep relying on the Owlet app and Base Station for alerts.

## 1. Turn on the read-only share token

Set `OWLET_SHARE_TOKEN` to a long random value (at least 20 characters) and
restart the dashboard. For example:

```bash
openssl rand -hex 24
```

Anyone who has the token can read the shared data, so treat it like a password
and keep both servers on a private network or tailnet.

The summary is then available at:

```text
http://<dashboard-host>:<port>/share/<token>/api/widget?hours=1
```

It returns the latest values (`battery`, `battery_minutes`, `charging`,
`sock_reporting`, `signal_strength`, `oxygen_now`, `heart_rate`, `updated_at`)
plus a few summary fields. When collection stops it keeps returning the last known
values, so always check `updated_at` before acting on them, as below. A value the
sock did not report is `null`.

## 2. Add the sensors

Keep the URL out of `configuration.yaml`, because it contains the token. In
`secrets.yaml`:

```yaml
owlet_widget_url: "http://<dashboard-host>:<port>/share/<token>/api/widget?hours=1"
```

In `configuration.yaml`:

```yaml
rest:
  - resource: !secret owlet_widget_url
    scan_interval: 60
    timeout: 15
    sensor:
      - name: "Owlet sock battery"
        unique_id: owlet_dashboard_sock_battery
        value_template: "{{ value_json.battery }}"
        device_class: battery
        unit_of_measurement: "%"
      - name: "Owlet sock battery time left"
        unique_id: owlet_dashboard_sock_battery_minutes
        value_template: "{{ value_json.battery_minutes }}"
        unit_of_measurement: "min"
      - name: "Owlet last reading"
        unique_id: owlet_dashboard_last_reading
        value_template: "{{ value_json.updated_at }}"
        device_class: timestamp
    binary_sensor:
      - name: "Owlet sock charging"
        unique_id: owlet_dashboard_sock_charging
        value_template: "{{ value_json.charging }}"
        device_class: battery_charging
      - name: "Owlet sock reporting"
        unique_id: owlet_dashboard_sock_reporting
        value_template: >-
          {{ value_json.sock_reporting
             and as_timestamp(now()) - as_timestamp(value_json.updated_at, 0) < 600 }}
        device_class: connectivity
      - name: "Owlet data is recent"
        unique_id: owlet_dashboard_data_recent
        value_template: >-
          {{ as_timestamp(now()) - as_timestamp(value_json.updated_at, 0) < 600 }}
```

Restart Home Assistant. The entities become `unavailable` when the dashboard
cannot be reached. When the dashboard answers but has had no reading for ten
minutes, "Owlet data is recent" and "Owlet sock reporting" turn off, while the
battery keeps its last known value.

`oxygen_now` and `heart_rate` are in the same response if you want them on a
dashboard card. Building automations on them is not recommended, for the
reasons above.

## 3. Example: bedtime charging reminder

```yaml
automation:
  - alias: "Owlet sock needs charging before bedtime"
    triggers:
      - trigger: time
        at: "18:30:00"
    conditions:
      - condition: state
        entity_id: binary_sensor.owlet_data_is_recent
        state: "on"
      - condition: numeric_state
        entity_id: sensor.owlet_sock_battery
        below: 60
      - condition: state
        entity_id: binary_sensor.owlet_sock_charging
        state: "off"
    actions:
      - action: notify.notify
        data:
          message: "The Owlet sock is off its charger and below 60%."
```

It stays silent when there is no recent data, so no reminder does not mean the
sock is charged.
