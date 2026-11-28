# Turn an old Kindle into a personal dashboard

Have an old Kindle lying around? This project turns it into a small, always-available desk display. Check your to-do list, see the time and weather, and mark tasks as done directly on the e-ink screen.

You manage the dashboard from a web page on your computer or phone. The Kindle connects to a small server on your home Wi-Fi. You do not need an Amazon web browser, a TRMNL subscription, or a public website.

![Example Kindle Todo dashboard with the Muse tab](docs/assistant-previews/todo-briefing.png)

## What can it do?

- **Todo:** create, view, complete and reopen tasks. Changes appear in both the web app and on the Kindle.
- **Clock and weather:** see the time, date, and local weather.
- **Prayer times (optional):** display Fajr, Sunrise, Dhuhr, Asr, Maghrib and Isha.
- **Deadlines:** manage upcoming deadlines in the web app.
- **Muse (optional):** show a short briefing of up to six priorities. Briefings are published through the optional assistant API; the web app can preview or clear them.
- **Sleep:** use the physical power button or the on-screen power icon. The selected dashboard page and frontlight return to their previous state when you wake the Kindle.

The Calendar and Pomodoro tabs are currently previews, not complete calendar or timer applications. An external cloud assistant such as Meta Muse needs an additional connection; none is required for normal dashboard use.

## Before you start

This version has been physically tested on a **Kindle Paperwhite 2 (6th generation, 2013), firmware 5.12.2**, with KOReader. Other Kindles may work, but have not been verified. The landscape layout is 1024 × 758.

You will need:

1. A compatible Kindle that is jailbroken, with KUAL and KOReader installed.
2. A Linux computer, home server, NAS or Raspberry Pi that can stay powered on. The original setup used Ubuntu with Python 3.12, Node.js, npm and Git. Raspberry Pi and other Linux distributions have not been tested.
3. Both devices on the same trusted home Wi-Fi or local network.
4. Internet access when installing dependencies and, optionally, when fetching weather and prayer schedules.

Already have KOReader running? Skip the jailbreak instructions.

If not, first check your Kindle model and firmware, then follow the device-specific [Kindle jailbreaking guide](https://kindlemodding.org/jailbreaking/) and [KOReader installation guide](https://github.com/koreader/koreader/wiki/Installation-on-Kindle-devices). Download a matching KOReader build from its [releases](https://github.com/koreader/koreader/releases). For the tested Paperwhite 2 firmware, choose the compatible `kindlepw2` build. Do not flash unrelated firmware or attempt an incompatible jailbreak. Back up your Kindle files before modifying the device.

> **Current release status:** This guide matches the physically tested v0.4.0 implementation (commit `19a5e0e`). The published stable tag is still [v0.3.1](https://github.com/RahatulAmin/kindle-dashboard/releases/tag/v0.3.1). The commands below select the hardware-tested v0.4.0 code and its matching plugin, rather than an older release. The date, clock, deadline calculations and prayer schedule currently use America/Toronto; general time-zone support still needs work.

## Step 1 — Install the server

Do this on your Linux computer, **not** on the Kindle.

Open a terminal. Make sure these commands report installed versions:

```bash
git --version
python3.12 --version
node --version
npm --version
```

Install missing tools using the instructions for your Linux distribution. Python 3.12 and Node.js 24 or newer are recommended (the original installation uses Python 3.12 and Node 26).

For a new installation, copy and run:

```bash
mkdir -p ~/kindle-dashboard
cd ~/kindle-dashboard
git clone --branch feature/assistant-integration https://github.com/RahatulAmin/kindle-dashboard.git project
cd project
git switch --detach 19a5e0ecfe67537d81c30c801860d33af545b406
umask 077
python3.12 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
npm --prefix frontend ci
npm --prefix frontend run build
```

This installs the Python server and builds the web interface. Docker is not necessary. If you already have this project installed, do not overwrite the existing installation; see the [upgrade and database backup guide](docs/DATABASE.md).

## Step 2 — Tell the dashboard where to run

Still in the project terminal, find your server's local network address:

```bash
hostname -I
```

Look for the IPv4 address of the network your Kindle is connected to (for example, `192.168.1.25`). Ignore Docker or VPN addresses. Use your own address, not the example.

Run the following once for a fresh installation. Enter the server's local IPv4 address when prompted. It creates a private configuration file and a random key specifically for your Kindle.

```bash
umask 077
read -rp "Server's local IPv4 address: " LAN_IP
if [ ! -e .env ]; then
  DEVICE_KEY=$(.venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(32))')
  cat > .env <<EOF
APP_HOST=$LAN_IP
APP_PORT=8765
ADMIN_COOKIE_SECURE=false
TRMNL_ACCESS_TOKEN=$DEVICE_KEY
EOF
  unset DEVICE_KEY
else
  echo "Your .env already exists. Keep it and review its settings."
fi
```

**Security:** This is a simple trusted-home-network configuration. It uses HTTP, so anyone who can observe or interfere with network traffic could see credentials and dashboard data. Keep the service off public Wi-Fi and the internet. Do not forward port 8765 on your router. For secure remote administration use HTTPS and keep `ADMIN_COOKIE_SECURE=true`. More details are in the [security guide](docs/SECURITY.md).

Your settings and database stay on your own computer. The default data and log folders are siblings of the project directory. Do not upload your private `.env`, database or backup files to GitHub.

## Step 3 — Create your account and start the dashboard

Run:

```bash
bash scripts/prepare-storage.sh
umask 077
PYTHONPATH=backend .venv/bin/python -m app.setup_admin admin
```

Choose a unique password with at least 12 characters. You will be asked to type it twice. The username in this example is `admin`; you can choose a different one. This step is only needed once.

Now start the dashboard:

```bash
PYTHONPATH=backend .venv/bin/python -m app
```

Leave this terminal running. Open a browser on your computer or phone and go to:

```text
http://YOUR_SERVER_IP:8765/
```

Replace `YOUR_SERVER_IP` with the address you identified in Step 2, then sign in.

- In **Settings**, enable **Show dashboard data on the Kindle page** and save.
- In **Tasks**, create a first task with **Show on Kindle** selected.
- In **Widgets**, enable the tasks you want to display. Configure weather and prayer-time location if desired.

The dashboard is now running. If you stop the server with Ctrl+C, the Kindle will keep its last good image but cannot receive updates until the server is started again.

## Step 4 — Install the Kindle dashboard plugin

The Kindle should already be able to launch KOReader.

1. Exit KOReader.
2. Connect the Kindle to your computer using USB.
3. [Download the matching Muse landscape plugin ZIP](https://github.com/RahatulAmin/kindle-dashboard/raw/19a5e0ecfe67537d81c30c801860d33af545b406/kindle-koreader/trmnl-landscape-muse.zip).
4. Extract the ZIP and copy the included `trmnl.koplugin` folder into `koreader/plugins/` on the Kindle. If you already have a TRMNL plugin, back it up outside that directory first, including any `apikey.txt` and your TRMNL settings.
5. Check the file structure:

```text
Kindle USB drive/
  koreader/
    plugins/
      trmnl.koplugin/
        main.lua
        _meta.lua
        landscape.lua
        sleep.lua
        sleep.png
        LICENSE
```

6. Safely eject the Kindle, then open KOReader through KUAL.

You do **not** need the experimental full-screen KUAL extension stored in this repository. The recommended dashboard runs inside KOReader.

## Step 5 — Connect the Kindle to your server

In a **private** terminal on the server, from the project directory, retrieve your device key:

```bash
grep '^TRMNL_ACCESS_TOKEN=' .env
```

Do not share that value. On the Kindle, open **Tools → TRMNL Display → Configure TRMNL** and enter:

| Setting | What to enter |
| --- | --- |
| Base URL | `http://YOUR_SERVER_IP:8765` |
| API Key | The value of `TRMNL_ACCESS_TOKEN` (without the variable name) |
| MAC address header name | ID |
| MAC address | Leave blank |

If a file named `apikey.txt` is already in the plugin folder, it takes precedence over the key entered in KOReader. Back up and remove that old file if you use the settings dialog.

Leave KOReader's **Keep alive** feature disabled, so physical sleep and wake can work. If you want the dashboard to stay awake until you press Power, disable automatic suspension in **Settings → Device** if available in your KOReader build.

Choose **Start interactive landscape dashboard** from the TRMNL Display menu.

That's it! An automatic refresh occurs approximately every 30 seconds. Try checking off your sample task, then look at the web admin to see the change. Long-press the dashboard to exit. Press the power button to sleep or wake.

## Optional features

**Prayer times:** Use the web admin's Prayer Times page to choose your location and Asr convention. Enable the strip and save. Prayer-time data comes from AlAdhan. Weather data comes from Open-Meteo. Location requests go to these services; the dashboard does not require an account with either service. Note the current America/Toronto limitation above.

**Muse:** Enable Briefing in Widgets. The Muse tab stays empty until a briefing is published through the optional [assistant API](docs/ASSISTANT_API.md). The admin's Briefing page can preview or clear it. A hosted Muse account cannot connect directly to your private IP address; the cloud relay is not part of this release.

**Run automatically after reboot:** For an always-on Linux server with a separate mounted data drive, follow the [systemd service and automatic backup guide](docs/DEPLOYMENT.md). Its mount preflight is specific to that type of installation. If your project is on your Linux system drive, don't copy the mount-specific systemd unit unchanged. For now the foreground command in Step 3 works on either type of installation.

## If something doesn't work

| Problem | What to check |
| --- | --- |
| Web page will not open | Is the server running? Is the address and port correct? Try the health page at `http://YOUR_SERVER_IP:8765/api/v1/health`. |
| Login does not persist | If you deliberately chose trusted-LAN HTTP, ensure `ADMIN_COOKIE_SECURE=false` in the private server configuration. Restart the app after changes. For HTTPS use the secure setting instead. |
| Kindle cannot reach server | Both devices must be on the same private network. Check the server IP, firewall and Wi-Fi. The Base URL starts with `http://` for this setup; do not use a public URL. |
| Unauthorized / 401 | Use the Kindle device key, not the admin password or an assistant API token. Check whether an old `apikey.txt` is overriding the settings. |
| No tasks | Enable sharing in Settings and tasks in Widgets. Mark each intended task Show on Kindle. |
| Plugin doesn't appear | Verify the folder structure, close and restart KOReader, and check you're using a compatible KOReader build. |
| Power or wake is not working | Keep alive must be off. Test sleep in KOReader outside the dashboard. Look for `TRMNL landscape:` lines in `koreader/crash.log`. |
| Weather or prayer times unavailable | Check internet access and location settings. The dashboard uses available cached data during service outages. |

For a basic LAN connection test without the plugin, visit `http://YOUR_SERVER_IP:8765/kindle/test` in a browser. Do not post private credentials, task details or complete configuration files when reporting a problem.

## Backups and updates

Back up your database before updating the app. From the same project directory, using the same configuration:

```bash
umask 077
PYTHONPATH=backend .venv/bin/python -m app.backup_database --snapshot
```

The [database guide](docs/DATABASE.md) explains how to restore a backup. Automatic startup and scheduled backups are optional.

## More documentation

- [Project roadmap](IMPLEMENTATION_PLAN.md)
- [Kindle compatibility and earlier experiments](KINDLE_COMPATIBILITY.md)
- [Server deployment and backup setup](docs/DEPLOYMENT.md)
- [Assistant API](docs/ASSISTANT_API.md)
- [Technical verification](docs/VERIFICATION.md)
- [Security](docs/SECURITY.md)

## Credits

Built with FastAPI, React, SQLite and Pillow, and the [TRMNL plugin for KOReader](https://github.com/usetrmnl/trmnl-koreader). The bundled upstream plugin includes its [MIT license](kindle-koreader/upstream/LICENSE). The bundled Noto Sans font includes its [SIL Open Font License](backend/app/rendering/fonts/OFL.txt). The project does not have a top-level software license yet.
