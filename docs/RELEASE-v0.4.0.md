# Kindle Dashboard v0.4.0

Open the interactive dashboard directly from the Kindle library on the tested Paperwhite 2 configuration. You can still launch it from KOReader's Tools menu. The Home launcher uses the installed MKK helper when the Kindle framework starts it as an unprivileged user.

- Todo supports completing and reopening tasks on the Kindle. The dashboard shows a local clock and optional weather, prayer times and Muse briefings.
- The hardware power button and on-screen power control support sleep and wake. The booklet restores KOReader's previous power settings on exit.
- Set your timezone in web Settings. The clock, deadlines and prayer schedule use it.
- New Linux installs default to project-local data and log directories. Keep your existing paths when upgrading and [back up SQLite first](DATABASE.md).
- The bundle includes a rollback installer and an optional USB log exporter for Home startup diagnostics. KOReader’s built-in Wi-Fi SSH server is also supported for this check.
- The Muse tab uses project-created replacement artwork.

## Install

Follow the [beginner setup guide](../README.md). Use the [Paperwhite 2 installation ZIP](../kindle-koreader/kindle-dashboard-pw2-v0.4.0.zip). Its Home installer is intended for a jailbroken **Kindle Paperwhite 2 (6th generation) on firmware 5.12.2**, with KOReader `kindlepw2`, KUAL, MRPI and MKK already installed.

The corrected launcher was physically verified from the Kindle library on that setup. Other Kindle models, firmware and KOReader builds need device testing. See the [verification record](VERIFICATION.md) for the scope of software checks.

The installation ZIP SHA-256 is `31cc32b91131541ccefb8a9865ea224437e1dd13959cc2c525a8cbbfe3494f84`.

## Experiments

Calendar and Pomodoro tabs are previews. The legacy native KUAL full-screen extension is experimental and ships separately from the installation ZIP. External cloud assistant relays are outside this release.

Project code uses the [MIT License](../LICENSE). The upstream TRMNL plugin and Noto Sans retain their own license notices.
