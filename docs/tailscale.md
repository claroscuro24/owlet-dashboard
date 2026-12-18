# Private access with Tailscale (no public hostname)

If you only want your own phones and computers to reach the dashboard, you do
not need a public hostname or a reverse proxy. [Tailscale](https://tailscale.com)
gives the server a private HTTPS address that works from anywhere, but only on
devices signed in to your own tailnet. Nothing is exposed to the internet.

This is an alternative to the nginx setup in [`deployment.md`](deployment.md).

## What you need

- Tailscale installed and signed in on the machine that runs the container and
  on every phone or computer that will open the dashboard.
- [MagicDNS](https://tailscale.com/kb/1081/magicdns) and
  [HTTPS certificates](https://tailscale.com/kb/1153/enabling-https) enabled
  for your tailnet. Both are required by `tailscale serve`; check them on the DNS
  page of the Tailscale admin console. Read the note about certificate names on that page: the
  machine name becomes part of a public certificate record, so pick a machine
  name you are comfortable with.

## 1. Run the container on localhost only

Publish the port on `127.0.0.1`, so the only way in is through Tailscale:

```bash
docker run -d --name owlet-dashboard \
  --restart unless-stopped \
  -p 127.0.0.1:8888:8888 \
  -v /path/to/appdata/owlet-dashboard:/data \
  ghcr.io/pbozzay/owlet-dashboard:latest
```

## 2. Share it inside your tailnet

On the same machine:

```bash
tailscale serve --bg 8888
```

`--bg` keeps it running after you close the terminal and after a reboot.
`tailscale serve status` prints the address, which looks like
`https://<machine>.<tailnet>.ts.net`. Tailscale terminates HTTPS and forwards
to the container; the app trusts the forwarded headers, so sign-in cookies are
marked `Secure` as they should be.

Use `tailscale serve`, not `tailscale funnel`. Funnel publishes the address to
the whole internet.

To stop sharing: `tailscale serve --https=443 off`.

## 3. First run

Open the address from a device on your tailnet and follow "First run" in
[`deployment.md`](deployment.md): create your account, then link your Owlet
login.

## 4. Add it to an iPhone or iPad

1. Make sure Tailscale is connected on the phone.
2. Open the address in **Safari**.
3. Tap **Share → Add to Home Screen**.
4. Open the dashboard from the new icon and sign in there. The Home Screen app
   keeps its own session, separate from Safari.

The dashboard only loads while Tailscale is connected on that device. If the
icon opens to an error page, check Tailscale first.

## Troubleshooting

- **The address does not load:** check that Tailscale is connected on both
  ends, and that `tailscale serve status` on the server still lists the proxy.
- **Certificate error on first visit:** the certificate is issued on first use
  and can take a few seconds; reload.
- **You are asked to sign in again after adding it to the Home Screen:**
  expected, see step 4.
- **Updating the container:** `tailscale serve` keeps pointing at port 8888,
  so pulling a new image and recreating the container needs no change here.
