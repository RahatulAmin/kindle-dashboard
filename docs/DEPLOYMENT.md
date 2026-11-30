# Optional Linux service and backups

The [README](../README.md) installs and starts the app in a terminal. Once that
works, you can use systemd to start it automatically and schedule backups. Use
the same unprivileged Linux account that installed the app.

## Storage

By default, the checkout contains `data/db/dashboard.sqlite3`, `data/backups/`
and `logs/`. When upgrading a version that kept data beside the checkout, put
the existing absolute paths in `.env` before starting the updated app.

```dotenv
PERSISTENT_DATA_DIR=/path/to/existing/data
LOG_DIR=/path/to/existing/logs
# DATABASE_PATH=/path/to/existing/data/db/dashboard.sqlite3
```

Use `DATABASE_PATH` if the database is outside the default `db/` subdirectory.
Keep `.env` private and run `bash scripts/prepare-storage.sh` before startup.
For an external disk, make sure it is mounted before starting the service.
Keep any mount checks already installed on an existing deployment.

## Install the user units

After stopping the foreground server, run from the checkout. This example
assumes the checkout path has no spaces or shell metacharacters.

```bash
install -d -m 700 "$HOME/.config/systemd/user"
for unit in deploy/systemd/kindle-dashboard*; do
  sed "s|@PROJECT@|$PWD|g" "$unit" > "$HOME/.config/systemd/user/${unit##*/}"
done
systemctl --user daemon-reload
systemctl --user enable --now kindle-dashboard.service kindle-dashboard-backup.timer
```

If your Linux configuration allows it, `loginctl enable-linger "$(id -un)"`
keeps the user manager active after logout and starts it at boot.

## Manage the service

```bash
systemctl --user status kindle-dashboard.service
systemctl --user restart kindle-dashboard.service
journalctl --user -u kindle-dashboard.service -n 50
systemctl --user list-timers kindle-dashboard-backup.timer
systemctl --user start kindle-dashboard-backup.service
```

The timer runs daily at 03:30 in the server's local timezone and catches up
after downtime. SQLite backups are checked before replacing the daily copy.
See the [database guide](DATABASE.md) for snapshots and rollback.

## Optional Docker Compose

The bundled Compose configuration uses Linux host networking. Set `APP_UID`
and `APP_GID` in `.env` to the account that owns the host directories and
create the configured data and log directories before starting. By default
these are `./data` and `./logs`. Compose always stores its database at
`db/dashboard.sqlite3` inside the data directory. Set a private device token
and trusted LAN address as described in the README.

```bash
umask 077
mkdir -p data/db logs
docker compose build
docker compose run --rm app python -m app.setup_admin admin
docker compose up -d
```
