#!/bin/sh
set -eu

source=/var/tmp/kindle-dashboard.log
directory=/mnt/us/kindle-dashboard
mkdir -p "$directory"
temporary=$(mktemp "$directory/.launcher-debug.XXXXXX")
trap 'rm -f "$temporary"' EXIT
if [ -s "$source" ]; then
    cat "$source" > "$temporary"
else
    printf '%s\n' 'No Kindle Dashboard launcher log was present or it was empty.' > "$temporary"
fi
mv -f "$temporary" "$directory/launcher-debug.log"
