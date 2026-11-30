# Paperwhite 2 Home launcher

The launcher was physically verified on a jailbroken Kindle Paperwhite 2 (6th generation) with
firmware 5.12.2, the `kindlepw2` build of KOReader and a working MRPI
installation. The existing KUAL and KOReader launchers can stay installed.
Use a staging server with a private LAN address, a temporary device key and
sample tasks. The app uses its existing landscape API.

The booklet uses the [standard KOL launch path](https://github.com/yparitcher/KUAL_Booklet/tree/v1.5)
with an independent application ID, document type and USB launcher. KOReader
starts in its file manager and opens the dashboard automatically. A long press
exits the booklet session through KOReader's normal file manager shutdown.
When opened from KOReader's Tools menu, a long press returns to KOReader.
When the Kindle framework runs the booklet as an unprivileged user, it
uses the installed MKK helper as KOL does. The launcher checks its effective
UID before starting KOReader and records it in the launcher log.

## Install on the Kindle

1. Exit KOReader and back up the existing `koreader/plugins/trmnl.koplugin`
   folder and `koreader/settings/trmnl.lua` if present. Keep the backups off
   the device. If an `apikey.txt` lives in the plugin folder, save it
   privately and use a staging key for this trial.
2. Extract the installation ZIP on your computer. Replace the Kindle's
   `koreader/plugins/trmnl.koplugin` folder with the included folder. Copy
   only `Update_KindleDashboard_PW2_install.bin` from `mrpackages/` to the
   Kindle's `mrpackages/`. Keep the `rollback/` package on your computer.
3. Eject USB. On Kindle Home, enter `;log mrpi` in Search and wait for MRPI
   to finish. In the local library, look for **Kindle Dashboard**. If it
   does not appear, check that MRPI reported success and restart normally
   before checking the library again.
4. Open **normal KOReader** from your existing KUAL or KOReader launcher.
   Configure **Tools → TRMNL Display → Configure TRMNL** with the staging
   Base URL and key. If a plugin `apikey.txt` is present, it takes
   precedence over the key entered here. Confirm that **Start interactive
   landscape dashboard** works, then exit KOReader.
5. Open **Kindle Dashboard** from the Kindle library. If it starts without
   network access and has no frame yet, KOReader shows its file manager
   while the plugin waits. Once a frame has loaded, an outage leaves the
   last good frame and selected page in memory. Task updates need a
   connection.

While a dashboard frame is active, the client pauses KOReader's automatic
suspend and resets the Kindle native idle timer every four minutes while
awake. It stops resetting the timer during suspend. If native Keep alive is
active, the client temporarily clears it so native power-button handling can
run. Exiting releases the dashboard policy and restores the previous values.

## Physical acceptance checklist

Record the Kindle firmware, KOReader revision, staging ZIP SHA-256,
auto-suspend timeout, Keep alive setting and results for each run.

- [ ] With KOReader closed, launch **Kindle Dashboard** from the local
  library. Confirm that it opens directly to the interactive landscape
  dashboard. Check task completion against a sample task on staging.
- [ ] Use a short KOReader auto-suspend timeout and turn Keep alive off.
  Unplug USB and external power. Leave the dashboard untouched for at least
  30 minutes and beyond the configured auto-suspend timeout. Confirm it
  remains visible and refreshes. Repeat with the staging server unreachable
  after first loading a frame.
- [ ] Repeat the idle and power checks with Keep alive on. After exit,
  verify its original setting and behavior in normal KOReader. Repeat with
  Keep alive off to verify restoration of that state and the idle timeout.
- [ ] From a non-default page, run three sleep/wake cycles using the physical
  button to sleep and three using the on-screen button. Wake with the
  physical button. Each should show the same landscape moon, turn off the
  frontlight in sleep, restore its previous setting on wake and keep the
  selected page. Include cycles with the frontlight initially off. Confirm
  refresh resumes without a duplicate request.
- [ ] Disconnect Wi-Fi with a frame already visible. Check both sleep paths,
  wake and long-press exit while offline. Reconnect in a separate trial and
  verify automatic refresh on the same page. Try a cold offline booklet
  launch and verify normal KOReader exit is available while waiting.
- [ ] Long-press after a booklet launch and confirm Kindle Home or the
  library returns. Launch normally through KUAL, open the dashboard from
  Tools and long-press. Confirm it returns to KOReader and normal reading,
  rotation, and the regular sleep timeout work.
- [ ] Apply the rollback below. Confirm **Kindle Dashboard** disappears and
  the existing KOReader and KUAL entries still work.

If a check fails, capture the KOReader revision and relevant
`koreader/crash.log` lines after removing any private settings. Keep the
candidate on staging until every physical check passes.

## Rollback

1. Exit KOReader. Copy only `Update_KindleDashboard_PW2_uninstall.bin` from
   `rollback/` into the Kindle's `mrpackages/`. Eject and run `;log mrpi`.
   This removes the dashboard registration, its library entry and its
   launcher. Reboot normally if the library has not refreshed.
2. With KOReader closed, restore the backed-up TRMNL plugin folder and
   settings file. Restore the original key source, if any. Open normal
   KOReader through KUAL, verify the existing dashboard connection and check
   your usual idle timeout and Keep alive setting.

## Export the Home launcher log without SSH

1. With KOReader closed, update the plugin and run the PW2 installer from
   this ZIP using steps 2 and 3 above. Copy the ZIP's
   `extensions/kindle-dashboard-diagnostics/` folder into the Kindle's
   `extensions/` folder over USB.
2. Restart the Kindle normally so the framework loads the updated booklet.
   Tap **Kindle Dashboard** in the library to reproduce the problem.
3. Open **KUAL → Export Kindle Dashboard log**. Connect over USB and retrieve
   `kindle-dashboard/launcher-debug.log`. If no startup marker was recorded,
   the exported file says that the source log was missing or empty.

The trace records fixed startup messages and KOReader's exit status.
The installer moves any earlier log aside before collecting the new trace.
After collecting the log, remove `extensions/kindle-dashboard-diagnostics/`
from the Kindle to remove the temporary KUAL action.

## Build the staging ZIP

Run `scripts/package-kindle-phase3d.py` with Python and Pillow from the
backend environment. Provide `--java` (Java 8 executable), `--rt` (its
`rt.jar`), `--ecj` (Eclipse compiler JAR supporting Java 1.4 output),
`--kindletool` (the KindleTool executable) and `--output` (ZIP path).
The builder emits distinct PW2 install and rollback packages. It uses the
constructor signature of the built-in Amazon booklet class at compile time
and packages only the dashboard class.
