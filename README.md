# Turn an old Kindle into a personal dashboard

Have an old Kindle lying around? This project turns it into a small, always-available desk display. Check your to-do list, see the time and weather, and mark tasks as done directly on the e-ink screen.

You manage the dashboard from a web page on your computer or phone. The Kindle connects to a small server on your home Wi-Fi. You do not need an Amazon web browser, a TRMNL subscription, or a public website.

![Example Kindle Todo dashboard with the Muse tab](docs/assistant-previews/todo-briefing.png)
![Example Kindle Muse briefing with sample priorities](docs/assistant-previews/muse.png)

![Web administration with the interactive Kindle preview (synthetic example data)](docs/admin-previews/desktop.png)

The web workspace also includes a clickable landscape preview, a monthly deadline calendar, and widget settings. [See the workspace guide](docs/admin-workspace.md).

## What can it do?

- **Todo:** create, view, complete and reopen tasks. Changes appear in both the web app and on the Kindle.
- **Clock and weather:** see the time, date, and local weather.
- **Prayer times (optional):** display Fajr, Sunrise, Dhuhr, Asr, Maghrib and Isha.
- **Deadlines:** manage upcoming deadlines in the web app.
- **Muse (optional):** show a short briefing of up to six priorities. Briefings are published through the optional assistant API; the web app can preview or clear them.
- **Sleep:** use the physical power button or the on-screen power icon. The selected dashboard page and frontlight return to their previous state when you wake the Kindle.

Calendar shows a read-only agenda of upcoming Kindle-visible deadlines. A monthly view and the Pomodoro timer remain previews. A Meta Muse account and cloud relay are optional.

## Before you start

The Home-screen launcher was physically verified on a **Kindle Paperwhite 2 (6th generation, 2013), firmware 5.12.2**, with the `kindlepw2` build of KOReader, KUAL, MRPI and the installed MKK jailbreak helper. Other Kindles may work, but have not been verified. The landscape layout is 1024 × 758.

You will need:

1. A compatible Kindle that is jailbroken, with KUAL and KOReader installed.
2. A Linux computer, home server, NAS or Raspberry Pi that can stay powered on. The original setup used Ubuntu with Python 3.12, Node.js, npm and Git. Raspberry Pi and other Linux distributions have not been tested.
3. Both devices on the same trusted home Wi-Fi or local network.
4. Internet access when installing dependencies and, optionally, when fetching weather and prayer schedules.

Already have KOReader running? Skip the jailbreak instructions.

If not, first check your Kindle model and firmware, then follow the device-specific [Kindle jailbreaking guide](https://kindlemodding.org/jailbreaking/) and [KOReader installation guide](https://github.com/koreader/koreader/wiki/Installation-on-Kindle-devices). Download a matching KOReader build from its [releases](https://github.com/koreader/koreader/releases). For the tested Paperwhite 2 firmware, choose the compatible `kindlepw2` build. Do not flash unrelated firmware or attempt an incompatible jailbreak. Back up your Kindle files before modifying the device.

This guide describes the v0.5.0 candidate. The [release notes](docs/RELEASE-v0.5.0.md) track staging acceptance and compatibility.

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
git clone --branch v0.5.0 https://github.com/RahatulAmin/kindle-dashboard.git project
cd project
umask 077
python3.12 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
npm --prefix frontend ci
npm --prefix frontend run build
```

The v0.5.0 tag will be available after publication. The previous stable release is v0.4.0.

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

Your settings and database stay on your own computer. The default data and log folders are inside the project directory. Do not upload your private `.env`, database or backup files to GitHub.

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
- In **Widgets**, enable the tasks you want to display. In **Settings**, set your timezone (for example, `Europe/London`). Set your weather coordinates if you want local weather, or turn Weather off in **Widgets**.

The dashboard is now running. If you stop the server with Ctrl+C, the Kindle will keep its last good image but cannot receive updates until the server is started again.

## Step 4 — Install the Kindle dashboard plugin

The Kindle should already be able to launch KOReader.

1. Exit KOReader.
2. Connect the Kindle to your computer using USB.
3. [Download the v0.5.0 Paperwhite 2 installation ZIP](kindle-koreader/kindle-dashboard-pw2-v0.5.0.zip).
4. Extract it on your computer. Copy the extracted `koreader/plugins/trmnl.koplugin/` folder into `koreader/plugins/` on the Kindle. If you already have a TRMNL plugin, back it up outside that directory first, including any `apikey.txt` and your TRMNL settings.
5. Check the file structure:

```text
Kindle USB drive/
  koreader/
    plugins/
      trmnl.koplugin/
        main.lua
        _meta.lua
        landscape.lua
        power.lua
        sleep.lua
        sleep.png
        LICENSE
        LICENSE.project
```

6. Safely eject the Kindle, then open KOReader through KUAL.

Start with the KOReader menu to verify the plugin and server connection. The next steps add the Kindle library shortcut.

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

While the dashboard is visible, it manages KOReader's idle behavior and restores the previous settings on exit. The physical Power button and on-screen power icon both put the device to sleep.

Choose **Start interactive landscape dashboard** from the TRMNL Display menu.

The dashboard refreshes about every 30 seconds. Tap your sample task and check that it updates in the web admin. Long-press to return to KOReader.

## Step 6 — Open Kindle Dashboard from Home

Use these steps on the verified Paperwhite 2 setup with working MRPI and MKK.

1. Exit KOReader fully. Connect the Kindle over USB.
2. Copy `mrpackages/Update_KindleDashboard_PW2_install.bin` from the extracted ZIP to the Kindle's `mrpackages/` folder. Keep the `rollback/` folder on your computer.
3. Safely eject the Kindle. Enter `;log mrpi` in Kindle Home search and wait for the installer to finish. Restart the Kindle normally.
4. In your Kindle library, open **Kindle Dashboard**. Long-press the dashboard to exit the booklet session. To remove the Home entry, follow the [rollback instructions](docs/PHASE3D.md#rollback).

### Optional Wi-Fi SSH diagnostics

KOReader's built-in SSH server can read the launcher log over your trusted home Wi-Fi. The USB log exporter is also available if you prefer to skip SSH. [KOReader SSH plugin](https://github.com/koreader/koreader/blob/master/plugins/SSH.koplugin/main.lua)

1. On your computer, create a dedicated SSH key. Choose a passphrase when prompted.

   ```bash
   ssh-keygen -t ed25519 -f ~/.ssh/your_kindle_key
   ```

2. Connect the Kindle in USB storage mode. On the Kindle drive, create `koreader/settings/SSH/` if needed. Append the single line from `~/.ssh/your_kindle_key.pub` on your computer to `koreader/settings/SSH/authorized_keys` on the Kindle. Keep the private key on your computer.
3. Eject the Kindle and open normal KOReader. Connect it to the same trusted Wi-Fi network as your computer. In KOReader's top menu, open **Settings → Network → SSH server**. Enable **Login with key only**, leave passwordless login and automatic startup disabled, then turn on the SSH server. Note the Kindle's Wi-Fi IP address and SSH port, which defaults to `2222`. If the menu layout differs, look for **SSH server** under the network settings.
4. Replace `YOUR_KINDLE_IP` with the Kindle's Wi-Fi address and use the port shown by KOReader. Verify the Kindle's SSH host key before accepting it.

   ```bash
   ssh -o PasswordAuthentication=no -o IdentitiesOnly=yes -p 2222 \
     -i ~/.ssh/your_kindle_key root@YOUR_KINDLE_IP \
     'tail -n 40 /var/tmp/kindle-dashboard.log'
   ```

5. Turn off the SSH server in KOReader when finished. Keep the port off the public internet.

## Optional features

**Prayer times:** Use the web admin's Prayer Times page to choose your location and Asr convention. Enable the strip and save. Prayer-time data comes from AlAdhan. Weather data comes from Open-Meteo. Location requests go to these services; the dashboard does not require an account with either service. Set the dashboard timezone to match your prayer location. The timezone also controls the clock, local dates and deadline countdowns.

**Muse:** Enable Briefing in Widgets. The Muse tab stays empty until a briefing is published through the optional [assistant API](docs/ASSISTANT_API.md). The admin's Briefing page can preview or clear it. A hosted Muse account cannot connect directly to your private IP address. The optional setup below connects your own Muse account through a Cloudflare relay.

### Connect your own Meta Muse account

You can use the dashboard entirely on your home network. If your Muse account supports Custom Connectors and you want Muse to read or update your tasks, deadlines, or briefing, you can connect it through your own Cloudflare Worker.

1. Start with a staging dashboard and synthetic data. Follow the [relay setup guide](docs/MUSE_CONNECTOR.md) to create your Worker, its D1 queue, and a small poller on the computer running the dashboard. The poller makes an outbound connection. Your dashboard remains on your private network.
2. Open Muse and paste the [connector setup prompt](docs/MUSE_CONNECTOR_PROMPT.md) with your Worker's HTTPS address. Add the **Muse relay token** through the connector's credential field. Keep the poller token, dashboard API token, and Kindle key private.
3. Ask Muse to list staging tasks. Then ask it to make one explicit change to a test task and confirm it in the web dashboard. Enable **Briefing** in the dashboard Widgets settings to show published priorities and their count on the Kindle.
4. Once staging works, use the [production and rollback procedure](docs/MUSE_CONNECTOR.md#production-deployment-after-staging-acceptance) with fresh credentials. To stop the integration, disconnect the custom connector and stop its poller. [Meta's connector help](https://www.meta.com/help/superintelligence/1687253048996149/)

**Run automatically after reboot:** Follow the optional [systemd setup](docs/DEPLOYMENT.md) on Linux. The same checkout can live on your system drive or an external drive.

## If something doesn't work

| Problem | What to check |
| --- | --- |
| Web page will not open | Is the server running? Is the address and port correct? Try the health page at `http://YOUR_SERVER_IP:8765/api/v1/health`. |
| Login does not persist | If you deliberately chose trusted-LAN HTTP, ensure `ADMIN_COOKIE_SECURE=false` in the private server configuration. Restart the app after changes. For HTTPS use the secure setting instead. |
| Kindle cannot reach server | Both devices must be on the same private network. Check the server IP, firewall and Wi-Fi. The Base URL starts with `http://` for this setup; do not use a public URL. |
| Unauthorized / 401 | Use the Kindle device key, not the admin password or an assistant API token. Check whether an old `apikey.txt` is overriding the settings. |
| No tasks | Enable sharing in Settings and tasks in Widgets. Mark each intended task Show on Kindle. |
| Plugin doesn't appear | Verify the folder structure, close and restart KOReader, and check you're using a compatible KOReader build. |
| Home library entry is missing | Confirm MRPI completed then restart normally. Check the local Kindle library. |
| Library entry returns to Home | Exit KOReader fully and retry. If the menu launch works, [export the Home launcher log over USB](docs/PHASE3D.md#export-the-home-launcher-log-without-ssh). |
| Power or wake is not working | Test sleep in normal KOReader and check for `TRMNL landscape:` lines in `koreader/crash.log`. |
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

Built with FastAPI, React, SQLite and Pillow, and the [TRMNL plugin for KOReader](https://github.com/usetrmnl/trmnl-koreader). The bundled upstream plugin includes its [MIT license](kindle-koreader/upstream/LICENSE). The bundled Noto Sans font includes its [SIL Open Font License](backend/app/rendering/fonts/OFL.txt). Project code is released under the [MIT License](LICENSE).
