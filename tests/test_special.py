import tempfile
import unittest
from pathlib import Path

from scripts.special import generate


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


def fixture(game=EXACT + CN + OTHER, last=SUFFIX):
    return (
        site("PAYPAL", SUFFIX, EXACT, SUFFIX)
        + site("BINANCE", field(2, "keyword"))
        + site("CATEGORY-GAME-PLATFORMS-DOWNLOAD", game, SUFFIX + OTHER)
        + site("ALIBABA", SUFFIX + CN, EXACT + OTHER)
        + site("KASPERSKY", last)
    )


class SpecialTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dat = Path(temp.name) / "geosite.dat"
        self.root = Path(temp.name) / "stage"

    def test_output(self):
        self.dat.write_bytes(fixture())
        generate(self.dat, self.root)
        both = b"DOMAIN,host.example.org\nDOMAIN-SUFFIX,example.org\n"
        expected = {
            "paypal": both,
            "binance": b"DOMAIN-KEYWORD,keyword\n",
            "game-download-cn": b"DOMAIN,host.example.org\n",
            "alibaba": both,
            "kaspersky": b"DOMAIN-SUFFIX,example.org\n",
        }
        self.assertFalse((self.root / "mihomo").exists())
        self.assertEqual(len(list(self.root.rglob("*.list"))), 2 * len(expected))
        for client in ("loon", "surge"):
            for name, body in expected.items():
                path = self.root / client / "geosite" / f"{name}.list"
                self.assertEqual(path.read_bytes(), body)

    def test_invalid_inputs_do_not_publish_partial_lists(self):
        for data in (
            b"", b"\x80", fixture()[:-1], fixture(game=EXACT + OTHER),
            fixture(last=b"\x08\x04" + field(2, "unknown")),
            fixture(last=b"\x08\x01" + field(2, "regexp")),
            fixture(last=field(2, "bad\nDOMAIN,injected")),
            fixture() + site("paypal", EXACT),
        ):
            with self.subTest(data=data), self.assertRaises(ValueError):
                self.dat.write_bytes(data)
                generate(self.dat, self.root)
            self.assertFalse(self.root.exists())
