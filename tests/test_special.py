import tempfile
import unittest
from pathlib import Path

from scripts.special import generate, load_categories


def field(number, data):
    if isinstance(data, str):
        data = data.encode()
    size = len(data)
    header = bytearray([number * 8 + 2])
    while size >= 128:
        header.append(128 | (size & 127))
        size >>= 7
    return bytes(header) + bytes([size]) + data


def site(name, *domains):
    return field(1, field(1, name) + b"".join(field(2, d) for d in domains))


SUFFIX = b"\x08\x02" + field(2, "Example.org")
EXACT = b"\x08\x03" + field(2, "host.example.org")
CN = field(3, field(1, "cn") + b"\x10\x01")
OTHER = field(3, field(1, "!cn"))


def fixture(tagged=EXACT + CN + OTHER, other=SUFFIX):
    return (site("EXAMPLE", tagged, SUFFIX + OTHER, SUFFIX + OTHER)
            + site("OTHER", other, field(2, "keyword")))


class SpecialTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dat = Path(temp.name) / "geosite.dat"
        self.root = Path(temp.name) / "stage"
        self.config = Path(temp.name) / "geosite.yaml"
        self.config.write_text("all: example\nsubset: example@cn\nmixed: other\n", encoding="utf-8")

    def test_output(self):
        self.dat.write_bytes(fixture())
        generate(self.dat, self.root, self.config)
        expected = {
            "all": b"DOMAIN,host.example.org\nDOMAIN-SUFFIX,example.org\n",
            "subset": b"DOMAIN,host.example.org\n",
            "mixed": b"DOMAIN-KEYWORD,keyword\nDOMAIN-SUFFIX,example.org\n",
        }
        self.assertFalse((self.root / "mihomo").exists())
        self.assertEqual(len(list(self.root.rglob("*.list"))), 2 * len(expected))
        for client in ("loon", "surge"):
            for name, body in expected.items():
                path = self.root / client / "geosite" / f"{name}.list"
                self.assertEqual(path.read_bytes(), body)

    def test_editing_only_the_mapping_selects_new_outputs(self):
        self.dat.write_bytes(fixture())
        self.config.write_text(
            "# comment\n\n'custom-name': \"EXAMPLE@CN\"  # filter\n", encoding="utf-8-sig"
        )
        generate(self.dat, self.root, self.config)
        self.assertEqual(
            {p.relative_to(self.root).as_posix() for p in self.root.rglob("*.list")},
            {"loon/geosite/custom-name.list", "surge/geosite/custom-name.list"},
        )

    def test_invalid_mappings(self):
        for text in ("# empty", "a: b\na: c", "../a: b", "a.list: b", "a:", "a: b@",
                     "a: b@cn@us", "a: b\n  nested: c", "a: [b, c]", "a: 'b"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                self.config.write_text(text, encoding="utf-8")
                load_categories(self.config)

    def test_invalid_inputs_do_not_publish_partial_lists(self):
        for data in (
            b"", b"\x80", fixture()[:-1], fixture(tagged=EXACT + OTHER),
            fixture(other=b"\x08\x04" + field(2, "unknown")),
            fixture(other=b"\x08\x01" + field(2, "regexp")),
            fixture(other=field(2, "bad\nDOMAIN,injected")),
            fixture() + site("example", EXACT),
        ):
            with self.subTest(data=data), self.assertRaises(ValueError):
                self.dat.write_bytes(data)
                generate(self.dat, self.root, self.config)
            self.assertFalse(self.root.exists())
