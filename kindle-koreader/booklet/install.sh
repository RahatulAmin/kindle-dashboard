#!/bin/sh
(
    set -eu
    test -f /mnt/us/koreader/koreader.sh
    test -f /mnt/us/koreader/plugins/trmnl.koplugin/power.lua
    mkdir -p /mnt/us/kindle-dashboard /mnt/us/documents
    cp launch.txt /mnt/us/kindle-dashboard/launch.sh
    cp KindleDashboardBooklet.jar /opt/amazon/ebook/booklet/KindleDashboardBooklet.jar
    sqlite3 /var/local/appreg.db < install.sql
    if [ -e /var/tmp/kindle-dashboard.log ]; then
        mv /var/tmp/kindle-dashboard.log /var/tmp/kindle-dashboard.previous.log
    fi
    touch "/mnt/us/documents/Kindle Dashboard.kdash"
)
