#!/bin/sh
set -eu

trace() {
    printf '%s Launcher: %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$1" >> /var/tmp/kindle-dashboard.log || :
}

uid=$(id -u)
trace "started with effective UID $uid"
if [ "$uid" != 0 ]; then
    trace "aborting because KOReader requires root"
    exit 1
fi
if pidof reader.lua >/dev/null 2>&1; then
    trace "KOReader is already running"
    exit 0
fi

if ! cd /mnt/us/koreader || [ ! -r ./koreader.sh ]; then
    trace "KOReader startup script missing or unreadable"
    exit 1
fi
export KINDLE_DASHBOARD_BOOKLET=1
trace "starting KOReader"
status=0
/bin/sh ./koreader.sh --kual --asap /mnt/us </dev/null >/dev/null 2>&1 || status=$?
trace "KOReader exited with status $status"
exit "$status"
