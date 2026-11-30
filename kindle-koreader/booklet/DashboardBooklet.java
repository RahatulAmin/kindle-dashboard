package org.kindledashboard;

import com.amazon.kindle.booklet.AbstractBooklet;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;

/** KOL-style booklet entry point for the framework-preserving launcher. */
public final class DashboardBooklet extends AbstractBooklet {
    private static final String MKK_SU = "/var/local/mkk/su";
    private static final String LAUNCH =
        "/bin/sh /mnt/us/kindle-dashboard/launch.sh </dev/null >/dev/null 2>&1 &";

    private static void trace(String message) {
        try {
            FileOutputStream log = new FileOutputStream("/var/tmp/kindle-dashboard.log", true);
            try {
                log.write((message + "\n").getBytes("US-ASCII"));
            } finally {
                log.close();
            }
        } catch (IOException ignored) {
        } catch (SecurityException ignored) {
        }
    }

    public DashboardBooklet() {
        trace("Booklet: constructor invoked");
        try {
            String[] command;
            if ("root".equals(System.getProperty("user.name"))) {
                trace("Booklet: invoking launcher directly as root");
                command = new String[] { "/bin/sh", "-c", LAUNCH };
            } else {
                if (!new File(MKK_SU).exists()) {
                    trace("Booklet: MKK privilege helper is missing");
                    return;
                }
                trace("Booklet: invoking launcher through MKK");
                command = new String[] { MKK_SU, "-s", "/bin/ash", "-c", LAUNCH };
            }
            Runtime.getRuntime().exec(command, null, new File("/mnt/us/koreader"));
        } catch (IOException error) {
            trace("Booklet: could not invoke shell");
            throw new RuntimeException("Could not start Kindle Dashboard: " + error);
        } catch (SecurityException error) {
            trace("Booklet: shell invocation denied");
            throw error;
        }
    }
}
