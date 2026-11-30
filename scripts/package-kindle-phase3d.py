"""Build the PW2 staging bundle with the compiler and KindleTool supplied locally."""
from argparse import ArgumentParser
from pathlib import Path
from subprocess import run
from sys import executable
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
BOOKLET = ROOT / "kindle-koreader/booklet"
MAIN_CLASS = "org.kindledashboard.DashboardBooklet"


def write_zip(output, files):
    with ZipFile(output, "w", compression=ZIP_DEFLATED) as archive:
        for name, data in files.items():
            entry = ZipInfo(name, (2026, 1, 1, 0, 0, 0))
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, data, compress_type=ZIP_DEFLATED)


def package(args):
    with TemporaryDirectory() as directory:
        work = Path(directory)
        stub = work / "AbstractBooklet.java"
        # KOL links against this built-in Amazon class. Only the constructor is
        # used. The compile-time stub stays out of the shipped JAR.
        stub.write_text("package com.amazon.kindle.booklet; public abstract class AbstractBooklet {}\n")
        run([args.java, "-jar", args.ecj, "-source", "1.4", "-target", "1.4",
             "-bootclasspath", args.rt, "-proc:none", "-d", directory,
             stub, BOOKLET / "DashboardBooklet.java"], check=True)
        class_path = MAIN_CLASS.replace(".", "/") + ".class"
        bytecode = (work / class_path).read_bytes()
        if bytecode[:8] != bytes.fromhex("cafebabe00000030"):
            raise ValueError("Expected Java 1.4 booklet bytecode")

        payloads = {}
        for action in ("install", "uninstall"):
            folder = work / action
            folder.mkdir()
            for name in (f"{action}.sh", f"{action}.sql"):
                destination = folder / name
                destination.write_bytes((BOOKLET / name).read_bytes())
                if name.endswith(".sh"):
                    destination.chmod(0o755)
            if action == "install":
                # KindleTool treats every .sh member as an update script.
                (folder / "launch.txt").write_bytes((BOOKLET / "launch.sh").read_bytes())
                write_zip(folder / "KindleDashboardBooklet.jar", {
                    "META-INF/MANIFEST.MF": f"Manifest-Version: 1.0\r\nMain-Class: {MAIN_CLASS}\r\n\r\n".encode(),
                    class_path: bytecode,
                })
            update = work / f"Update_KindleDashboard_PW2_{action}.bin"
            run([args.kindletool, "create", "ota2", "-d", "paperwhite2",
                 "-s", "3556150002", "-C", folder, update], check=True)
            prefix = "mrpackages" if action == "install" else "rollback"
            payloads[f"{prefix}/{update.name}"] = update.read_bytes()

        plugin = work / "plugin.zip"
        run([executable, ROOT / "scripts/package-kindle-landscape.py", "--output", plugin], check=True)
        with ZipFile(plugin) as archive:
            for name in archive.namelist():
                payloads[f"koreader/plugins/{name}"] = archive.read(name)
        for name in ("config.xml", "menu.json", "export-log.sh"):
            payloads[f"extensions/kindle-dashboard-diagnostics/{name}"] = (
                BOOKLET / "kual-diagnostics" / name
            ).read_bytes()
        payloads["LICENSE"] = (ROOT / "LICENSE").read_bytes()
        payloads["INSTALL.md"] = (ROOT / "docs/PHASE3D.md").read_bytes()
        write_zip(args.output, payloads)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("java", "ecj", "rt", "kindletool", "output"):
        parser.add_argument(f"--{name}", required=True, type=Path)
    package(parser.parse_args())
