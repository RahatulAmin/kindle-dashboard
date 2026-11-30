#!/bin/sh
(
    set -eu
    sqlite3 /var/local/appreg.db < uninstall.sql
    rm -f "/mnt/us/documents/Kindle Dashboard.kdash" \
        /mnt/us/kindle-dashboard/launch.sh \
        /opt/amazon/ebook/booklet/KindleDashboardBooklet.jar
)
