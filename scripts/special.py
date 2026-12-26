"""Extract selected Loyalsoldier GeoSite categories for Loon and Surge."""

import re
from pathlib import Path


CLIENTS = ("loon", "surge")
RULE_TYPES = {0: "DOMAIN-KEYWORD", 2: "DOMAIN-SUFFIX", 3: "DOMAIN"}


def load_categories(path: Path) -> dict[str, str]:
    """Read a flat YAML mapping of simple names, one entry per line."""
    categories = {}
    for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = re.fullmatch(
            r"""(['"]?)([a-z0-9][a-z0-9_-]*)\1 *: +"""
            r"""(['"]?)([a-zA-Z0-9][a-zA-Z0-9_.!-]*(?:@[a-zA-Z0-9_.!-]+)?)\3"""
            r"""(?: +#.*)? *""",
            line,
        )
        if not match:
            raise ValueError(f"{path}:{number}: expected filename: category[@attribute]")
        stem, source = match[2], match[4].lower()
        if stem in categories:
            raise ValueError(f"{path}:{number}: duplicate output name {stem}")
        categories[stem] = source
    if not categories:
        raise ValueError(f"{path}: no GeoSite categories configured")
    return categories


def _fields(data: bytes):
    """Read the varint and length-delimited fields used by GeoSiteList."""
    if not isinstance(data, bytes):
        raise ValueError("expected a protobuf message")
    pos = 0

    def varint():
        nonlocal pos
        value = 0
        for shift in range(0, 64, 7):
            if pos >= len(data):
                raise ValueError("truncated protobuf varint")
            byte = data[pos]
            pos += 1
            value |= (byte & 127) << shift
            if byte < 128 and value < 1 << 64:
                return value
        raise ValueError("invalid protobuf varint")

    while pos < len(data):
        number, wire = divmod(varint(), 8)
        if not number or wire not in (0, 2):
            raise ValueError("unsupported protobuf field")
        value = varint()
        if wire == 2:
            end = pos + value
            if end > len(data):
                raise ValueError("truncated protobuf field")
            value = data[pos:end]
            pos = end
        yield number, value


def _text(value: bytes) -> str:
    if not isinstance(value, bytes) or not value:
        raise ValueError("invalid GeoSite text field")
    return value.decode("utf-8").lower()


def _rule(data: bytes, attribute: str) -> str | None:
    kind = 0  # Proto3 omits the default enum value (Plain).
    value = None
    attributes = set()
    for number, field in _fields(data):
        if number == 1:
            kind = field
        elif number == 2:
            value = _text(field)
        elif number == 3:
            attributes.add(_text(dict(_fields(field)).get(1)))
    if attribute and attribute not in attributes:
        return None
    if kind not in RULE_TYPES:
        raise ValueError(f"unsupported GeoSite domain type {kind!r}")
    if not value or "," in value or not value.isprintable() or any(c.isspace() for c in value):
        raise ValueError(f"invalid GeoSite domain value {value!r}")
    return f"{RULE_TYPES[kind]},{value}"


def generate(dat_path: Path, staging_root: Path, config: Path) -> None:
    categories = load_categories(config)
    wanted = {source.partition("@")[0] for source in categories.values()}
    groups = {}
    for number, site in _fields(dat_path.read_bytes()):
        if number != 1:
            continue
        domains = []
        name = None
        for key, field in _fields(site):
            if key == 1:
                name = _text(field)
            elif key == 2:
                domains.append(field)
        if name in wanted:
            if name in groups:
                raise ValueError(f"duplicate GeoSite category {name}")
            groups[name] = domains

    outputs = {}
    for stem, source in categories.items():
        name, _, attribute = source.partition("@")
        rules = {_rule(domain, attribute) for domain in groups.get(name, [])}
        rules.discard(None)
        if not rules:
            raise ValueError(f"missing or empty GeoSite category {source}")
        outputs[stem] = "\n".join(sorted(rules)) + "\n"

    for client in CLIENTS:
        folder = staging_root / client / "geosite"
        folder.mkdir(parents=True, exist_ok=True)
        for stem, body in outputs.items():
            (folder / f"{stem}.list").write_text(body, encoding="utf-8", newline="\n")
