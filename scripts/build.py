"""Build a consistent client snapshot and the matching Xray release."""
import argparse
import hashlib
import json
import re
import shutil
import tempfile
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zipfile import ZipFile, BadZipFile

from scripts import convert, special
from scripts.update_metadata import LAST_UPDATE, TOTAL_RULES, update_metadata

ROOT = Path(__file__).resolve().parents[1]
CLIENTS = ("loon", "mihomo", "surge")
SUKKA = (
    "https://github.com/SukkaLab/ruleset.skk.moe/archive/refs/heads/master.zip",
    "https://gitlab.com/SukkaW/ruleset.skk.moe/-/archive/master/ruleset.skk.moe-master.zip",
)
GEOSITE_URL = "https://github.com/Loyalsoldier/v2ray-rules-dat/releases/latest/download/geosite.dat"
LISTS = {
    "domainset": "apple_cdn cdn download game-download reject speedtest",
    "non_ip": (
        "ai apple_cn apple_intelligence apple_services cdn direct domestic domestic_cdn "
        "download global lan microsoft microsoft_cdn neteasemusic reject-drop reject stream telegram"
    ),
    "ip": (
        "ai apple_services cdn china_ip china_ip_ipv6 domestic download lan "
        "neteasemusic reject stream telegram telegram_asn"
    ),
}
FILES = [f"{folder}/{name}" for folder, names in LISTS.items() for name in names.split()]
MARKER = re.compile(r"^(?:domain\s*,\s*)?this_ruleset_is_made_by_sukkaw(?:_ruleset)?_skk_moe$")
DIGITS = str.maketrans("13457", "ieast")


def clean(raw: str, loon_domainset: bool = False) -> str:
    rules = {}
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.lower().rstrip(".").endswith(".skk.moe"):
            normalized = re.sub(r"[-_.]+", "_", line.lower().rstrip(".").translate(DIGITS))
            if MARKER.fullmatch(normalized):
                continue
        if loon_domainset:
            line = "DOMAIN-SUFFIX," + line[1:] if line.startswith(".") else "DOMAIN," + line
        rules[line] = None
    if not rules:
        raise ValueError("empty rule list")
    return "\n".join(rules) + "\n"


def read_snapshot(archive: Path) -> tuple[dict, str]:
    # Read only the allowlisted files. Archive paths never become filesystem paths.
    with ZipFile(archive) as z:
        snapshot = {}
        for fmt, suffix in (("List", "conf"), ("Clash", "txt")):
            for name in FILES:
                path = f"ruleset.skk.moe-master/{fmt}/{name}.{suffix}"
                data = z.read(path).decode("utf-8-sig")
                if not data.strip():
                    raise ValueError(f"{path} is empty")
                snapshot[fmt, name] = data
        revision = z.comment.decode("ascii", errors="ignore")
        return snapshot, revision if re.fullmatch("[0-9a-f]{40}", revision) else ""


def download(url: str, dest: Path) -> None:
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url, timeout=120) as response, dest.open("wb") as f:
                shutil.copyfileobj(response, f)
            return
        except OSError:
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)


def fetch(folder: Path) -> None:
    for url in SUKKA:
        try:
            download(url, folder / "sukka.zip")
            read_snapshot(folder / "sukka.zip")
            break
        except (OSError, ValueError, KeyError, BadZipFile) as exc:
            if url == SUKKA[-1]:
                raise
            print(f"Sukka primary unavailable ({exc}), trying mirror")
    download(GEOSITE_URL, folder / "geosite.dat")
    download(GEOSITE_URL + ".sha256sum", folder / "geosite.dat.sha256sum")


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def prepare(inputs: Path, stage: Path, root: Path) -> dict:
    dat = inputs / "geosite.dat"
    geosite_hash = digest(dat)
    expected = (inputs / "geosite.dat.sha256sum").read_text("ascii").split()
    if not expected or expected[0].lower() != geosite_hash:
        raise ValueError("Loyalsoldier geosite.dat checksum mismatch")
    archive = inputs / "sukka.zip"
    snapshot, revision = read_snapshot(archive)
    special.generate(dat, stage, root / "geosite.yaml")
    timestamp = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M:%S CST").encode()
    for client in CLIENTS:
        for name in FILES:
            raw = snapshot["Clash" if client == "mihomo" else "List", name]
            dest = stage / client / (name + ".list")
            dest.parent.mkdir(parents=True, exist_ok=True)
            body = clean(raw, client == "loon" and name.startswith("domainset/"))
            dest.write_text(body, encoding="utf-8", newline="\n")
        for path in (stage / client).glob("*/*.list"):
            update_metadata(path, root / path.relative_to(stage), timestamp)

    dist = stage / "dist"
    dist.mkdir()
    summary = convert.convert(stage / "mihomo", stage / "data")
    binary = dist / "ohmyrules.dat"
    convert.compile_dat(stage / "data", binary)
    checksum = digest(binary)
    (dist / "ohmyrules.dat.sha256").write_text(f"{checksum}  ohmyrules.dat\n", encoding="ascii", newline="\n")
    summary.update(sukka_commit=revision, sukka_sha256=digest(archive),
                   loyalsoldier_sha256=geosite_hash, dat_sha256=checksum)
    (dist / "sources.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


def publish(stage: Path, root: Path) -> None:
    # Replace generated files only. Keep backups until the complete snapshot is in place.
    backups = stage / "backups"
    changes = []
    try:
        # Retire removed or renamed categories with the same rollback as replacements.
        for client in special.CLIENTS:
            folder = Path(client) / "geosite"
            if not (stage / folder).is_dir():
                continue
            for old in (root / folder).glob("*.list"):
                if (stage / folder / old.name).exists() or not old.is_file() or old.is_symlink():
                    continue
                with old.open("rb") as stream:
                    if not (stream.readline().startswith(LAST_UPDATE)
                            and stream.readline().startswith(TOTAL_RULES)):
                        continue
                backup = backups / folder / old.name
                backup.parent.mkdir(parents=True, exist_ok=True)
                old.replace(backup)
                changes.append((old, backup))

        for folder in (*CLIENTS, "dist"):
            for src in sorted((stage / folder).rglob("*")):
                if not src.is_file():
                    continue
                path = src.relative_to(stage)
                dest = root / path
                dest.parent.mkdir(parents=True, exist_ok=True)
                backup = backups / path
                if dest.exists():
                    if src.read_bytes() == dest.read_bytes():
                        continue
                    backup.parent.mkdir(parents=True, exist_ok=True)
                    dest.replace(backup)
                changes.append((dest, backup))
                src.replace(dest)
    except BaseException:
        for dest, backup in reversed(changes):
            if backup.exists():
                backup.replace(dest)
            else:
                dest.unlink(missing_ok=True)
        raise


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, help="offline folder with sukka.zip, geosite.dat and its .sha256sum")
    args = parser.parse_args()
    work = ROOT / ".work"
    work.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=work) as folder:
        stage = Path(folder)
        if not args.inputs:
            fetch(stage)
        summary = prepare(args.inputs or stage, stage, ROOT)
        publish(stage, ROOT)
        print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
