#!/usr/bin/env python3
import argparse
import importlib.metadata
import re
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote

PYTHON_DISTS = (
    "PySide6",
    "PySide6-Essentials",
    "PySide6-Addons",
    "shiboken6",
    "python-vlc",
    "dbus-next",
    "curl_cffi",
    "cffi",
    "pycparser",
    "certifi",
    "typing_extensions",
    "pyinstaller",
)
LICENSE_NAME_HINTS = ("license", "copying", "notice", "copyright")
PYTHON_LICENSE_FALLBACKS = {
    "pyside6": (
        "licenses/common/LGPL-3.0.txt",
        "licenses/common/GPL-2.0.txt",
        "licenses/common/GPL-3.0.txt",
    ),
    "pyside6-essentials": (
        "licenses/common/LGPL-3.0.txt",
        "licenses/common/GPL-2.0.txt",
        "licenses/common/GPL-3.0.txt",
    ),
    "pyside6-addons": (
        "licenses/common/LGPL-3.0.txt",
        "licenses/common/GPL-2.0.txt",
        "licenses/common/GPL-3.0.txt",
    ),
    "shiboken6": (
        "licenses/common/LGPL-3.0.txt",
        "licenses/common/GPL-2.0.txt",
        "licenses/common/GPL-3.0.txt",
    ),
    "typing-extensions": ("licenses/common/PYTHON-3.10.txt",),
}


def safe_name(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "-", value)


def run(command: list[str]) -> str:
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        return ""
    return result.stdout.strip()


def dist_source(metadata) -> str:
    urls = metadata.get_all("Project-URL") or []
    candidates = []
    for item in urls:
        _, _, url = item.partition(",")
        candidates.append(url.strip())
    homepage = metadata.get("Home-page")
    if homepage:
        candidates.append(homepage.strip())
    for candidate in candidates:
        if candidate:
            return candidate
    return ""


def copy_python_licenses(project: Path, docdir: Path) -> tuple[list[str], list[str]]:
    rows = []
    failures = []
    licensing = docdir / "licenses" / "python"
    licensing.mkdir(parents=True, exist_ok=True)

    for requested in PYTHON_DISTS:
        try:
            dist = importlib.metadata.distribution(requested)
        except importlib.metadata.PackageNotFoundError:
            failures.append(f"Python distribution is not installed: {requested}")
            continue

        metadata = dist.metadata
        name = metadata.get("Name") or requested
        version = metadata.get("Version") or "unknown"
        license_name = (
            metadata.get("License-Expression")
            or metadata.get("License")
            or "See license files"
        )
        dist_dir = licensing / safe_name(f"{name}-{version}")
        copied = []
        for file in dist.files or []:
            relative = str(file)
            if not any(hint in relative.lower() for hint in LICENSE_NAME_HINTS):
                continue
            source = Path(dist.locate_file(file))
            if not source.is_file():
                continue
            destination = dist_dir / Path(relative).name
            if destination.exists():
                destination = dist_dir / f"{destination.stem}-{len(copied)}.txt"
            dist_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
            copied.append(destination.relative_to(docdir).as_posix())

        if not copied:
            canonical = re.sub(r"[-_.]+", "-", name.lower())
            copied = [
                item
                for item in PYTHON_LICENSE_FALLBACKS.get(
                    canonical,
                    (),
                )
            ]
        if not copied:
            failures.append(f"No license text found for Python distribution: {name}")
            copied_text = "No license file found"
        else:
            copied_text = "<br>".join(f"`{item}`" for item in copied)

        rows.append(
            f"| {name} | {version} | {license_name} | "
            f"{copied_text} | {dist_source(metadata)} |"
        )

    return rows, failures


def dpkg_owner(source: Path) -> str:
    candidates = [str(source)]
    text = str(source)
    if text.startswith("/usr/lib/"):
        candidates.append("/lib/" + text[len("/usr/lib/"):])
    elif text.startswith("/lib/"):
        candidates.append("/usr/lib/" + text[len("/lib/"):])
    for candidate in candidates:
        output = run(["dpkg-query", "-S", candidate])
        if not output:
            continue
        first = output.splitlines()[0]
        package = first.split(":", 1)[0].strip()
        return package.split(",", 1)[0].strip()
    return ""


def dpkg_info(package: str) -> tuple[str, str, str]:
    output = run(
        [
            "dpkg-query",
            "-W",
            "-f=${Version}|${Homepage}|${Source}",
            package,
        ]
    )
    fields = output.split("|", 2)
    if len(fields) < 3:
        return "", "", ""
    version, homepage, source = fields
    source = source.split(" ", 1)[0] or package
    return version, homepage, source


def license_names(copyright_path: Path) -> str:
    try:
        text = copyright_path.read_text(errors="replace")
    except OSError:
        return "See copyright"
    names = sorted(set(re.findall(r"^License:\s*(.+)$", text, re.MULTILINE)))
    if not names:
        return "See copyright"
    if len(names) > 4:
        return ", ".join(names[:4]) + ", see copyright for all terms"
    return ", ".join(names)


def copy_native_licenses(project: Path, appdir: Path, docdir: Path, manifest: Path):
    rows = []
    records = []
    failures = []
    licensing = docdir / "licenses" / "native"
    licensing.mkdir(parents=True, exist_ok=True)
    mapped = set()
    copied_packages = set()

    for line in manifest.read_text().splitlines():
        if not line.strip():
            continue
        relative, source_text = line.split("|", 1)
        mapped.add(relative)
        source = Path(source_text)
        package = dpkg_owner(source)
        if not package:
            failures.append(f"No package owner for native library: {relative}")
            continue
        version, _homepage, source_package = dpkg_info(package)
        if not version:
            failures.append(f"No package metadata for native library: {relative}")
            continue
        copyright_path = Path("/usr/share/doc") / package / "copyright"
        if not copyright_path.is_file():
            copyright_path = Path("/usr/share/doc") / source_package / "copyright"
        if not copyright_path.is_file():
            failures.append(f"No copyright file for native library: {relative}")
            continue

        notice_rel = Path("licenses") / "native" / safe_name(package) / "copyright"
        notice_path = docdir / notice_rel
        if package not in copied_packages:
            notice_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(copyright_path, notice_path)
            copied_packages.add(package)

        source_url = (
            f"https://launchpad.net/ubuntu/+source/{source_package}/"
            f"{quote(version, safe=':+.~')}"
        )
        rows.append(
            f"| `{relative}` | {package} | {version} | {license_names(copyright_path)} | "
            f"[source]({source_url}) | `{notice_rel.as_posix()}` |"
        )
        records.append(
            "\t".join(
                (
                    relative,
                    package,
                    version,
                    source_url,
                    notice_rel.as_posix(),
                )
            )
        )

    actual = {
        path.relative_to(appdir).as_posix()
        for path in (appdir / "usr" / "lib").glob("*.so*")
        if path.is_file()
    }
    actual.update(
        path.relative_to(appdir).as_posix()
        for path in (appdir / "usr" / "lib" / "vlc" / "plugins").rglob("*.so")
        if path.is_file()
    )
    for relative in sorted(actual - mapped):
        failures.append(f"Bundled native library has no license mapping: {relative}")
    return rows, records, failures


def write_docs(project: Path, docdir: Path, python_rows, native_rows):
    static_notice = (project / "THIRD_PARTY_NOTICES.md").read_text()
    python_table = "\n".join(
        (
            "| Distribution | Version | License | License files | Source |",
            "|---|---|---|---|---|",
            *python_rows,
        )
    )
    native_table = "\n".join(
        (
            "| Bundled library | Source package | Version | License data | Source | Notice |",
            "|---|---|---|---|---|---|",
            *native_rows,
        )
    )
    python_doc = "# Bundled Python Packages\n\n" + python_table + "\n"
    native_doc = "# Bundled Native Libraries\n\n" + native_table + "\n"
    full_notice = (
        static_notice.rstrip()
        + "\n\n## Exact Python distributions\n\n"
        + python_table
        + "\n\n## Exact native libraries\n\n"
        + native_table
        + "\n"
    )
    for name, content in (
        ("PYTHON_PACKAGES.md", python_doc),
        ("NATIVE_LIBRARIES.md", native_doc),
        ("THIRD_PARTY_NOTICES.md", full_notice),
    ):
        (docdir / name).write_text(content)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", required=True)
    parser.add_argument("--appdir", required=True)
    parser.add_argument("--manifest", required=True)
    args = parser.parse_args()

    project = Path(args.project).resolve()
    appdir = Path(args.appdir).resolve()
    docdir = appdir / "usr" / "share" / "doc" / "bandcamp-player"
    licenses = docdir / "licenses"
    if licenses.exists():
        shutil.rmtree(licenses)
    for name in (
        "LICENSE",
        "PYTHON_PACKAGES.md",
        "NATIVE_LIBRARIES.md",
        "THIRD_PARTY_NOTICES.md",
        "SOURCE_OFFER.md",
        "native-libraries.tsv",
    ):
        path = docdir / name
        if path.exists():
            path.unlink()
    licenses.mkdir(parents=True, exist_ok=True)

    shutil.copy2(project / "LICENSE", docdir / "LICENSE")
    shutil.copy2(project / "SOURCE_OFFER.md", docdir / "SOURCE_OFFER.md")

    common_source = project / "bandcamp_player" / "licenses" / "common"
    shutil.copytree(common_source, licenses / "common", dirs_exist_ok=True)

    python_rows, python_failures = copy_python_licenses(project, docdir)
    native_rows, native_records, native_failures = copy_native_licenses(
        project,
        appdir,
        docdir,
        Path(args.manifest),
    )

    if python_failures or native_failures:
        for failure in (*python_failures, *native_failures):
            print(f"License error: {failure}", file=sys.stderr)
        return 1

    write_docs(project, docdir, python_rows, native_rows)
    (docdir / "native-libraries.tsv").write_text("\n".join(native_records) + "\n")
    shutil.copy2(docdir / "THIRD_PARTY_NOTICES.md", appdir.parent / "THIRD_PARTY_NOTICES.md")
    shutil.copy2(docdir / "SOURCE_OFFER.md", appdir.parent / "SOURCE_OFFER.md")
    shutil.copy2(docdir / "NATIVE_LIBRARIES.md", appdir.parent / "NATIVE_LIBRARIES.md")
    print(f"Collected {len(python_rows)} Python notices and {len(native_rows)} native notices.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
