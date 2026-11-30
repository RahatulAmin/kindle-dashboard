# SQLite and Alembic

Startup applies the Alembic upgrade before serving requests. Revision `0001` establishes Alembic bookkeeping. Revision `0002` adds administrator accounts and sessions, tasks, deadlines, and dashboard preferences. Revision `0003` adds prayer settings and schedules. Revision `0004` adds assistant credentials, audit metadata and briefings. An immediate SQLite transaction serializes upgrades and preserves the existing database if an upgrade fails. Future SQLAlchemy models should inherit the shared Base in `app.db.database`, live in domain modules and be imported by the Alembic environment before autogeneration. SQLAlchemy connections enforce foreign keys. Request code should acquire sessions with a context manager and keep write transactions short. Operate one application replica while startup owns migration.

From the project root, check or apply the revision explicitly using the same settings as the app.

```bash
.venv/bin/alembic -c backend/alembic.ini current
.venv/bin/alembic -c backend/alembic.ini upgrade head
```

For a future schema change, generate a revision with `revision --autogenerate -m "description"`, review its upgrade and downgrade, and rehearse the upgrade on a backup copy. Back up the live database before changing versions. Stop the application before a manual upgrade or restore and restart only after validating the result.

For an online backup, run this from the checkout with the same settings as the server.

```bash
umask 077
PYTHONPATH=backend .venv/bin/python -m app.backup_database --snapshot
```

The command verifies and atomically writes a copy under `data/backups/snapshots/`
by default. Omit `--snapshot` for a daily copy and rotation of the latest 14 daily
backups. The [optional systemd timer](DEPLOYMENT.md#manage-the-service) can run
daily backups automatically.

To restore:

1. Stop the application and any scheduled backup jobs. Keep the source backup read-only. Run SQLite `PRAGMA integrity_check` on the chosen backup and require the result `ok`.
2. Move the current database and any SQLite sidecars together into a separate private recovery directory. A previous journal must stay with the database it belongs to.
3. Copy the verified backup to the configured database path with mode 600 and ownership of the service account. Confirm that its Alembic revision matches the app you will start.
4. Start the application and re-enable any scheduled backup jobs. Check health and verify the expected tasks, deadlines, settings, and administrator login before discarding the recovery copy.
