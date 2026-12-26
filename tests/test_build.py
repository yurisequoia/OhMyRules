import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from scripts import build, special
from scripts.update_metadata import update_metadata


class BuildTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.stage = self.root / "stage"
        self.stage.mkdir()

    def test_cleanup_and_domain_semantics(self):
        raw = (
            "# comment\n.example.org\nexample.org\n.example.org\n\n"
            "th1s_rule5et_is_made_by_sukkaw.skk.moe\n"
            "DOMAIN,this-ruleset-is-made-by-sukkaw-ruleset.skk.moe\n"
            "cdn.skk.moe\n"
        )
        self.assertEqual(build.clean(raw, True),
                         "DOMAIN-SUFFIX,example.org\nDOMAIN,example.org\nDOMAIN,cdn.skk.moe\n")
        self.assertEqual(build.clean(raw), ".example.org\nexample.org\ncdn.skk.moe\n")
        with self.assertRaises(ValueError):
            build.clean("# only comments\n")

    def test_missing_source_does_not_publish(self):
        archive = self.root / "sukka.zip"
        with ZipFile(archive, "w") as z:
            z.writestr("ruleset.skk.moe-master/List/domainset/apple_cdn.conf", "example.com")
        with self.assertRaises(KeyError):
            build.read_snapshot(archive)

    def test_bad_checksum(self):
        (self.root / "geosite.dat").write_bytes(b"bad")
        (self.root / "geosite.dat.sha256sum").write_text("0" * 64)
        with self.assertRaisesRegex(ValueError, "checksum"):
            build.prepare(self.root, self.stage, self.root)

    def test_unchanged_file_keeps_timestamp(self):
        staged = self.stage / "foo.list"
        dest = self.root / "foo.list"
        dest.write_bytes(b"# Last Update: yesterday\n# Total Rules: 1\nabc\n")
        staged.write_bytes(b"abc\r\n")
        update_metadata(staged, dest, b"today")
        self.assertEqual(staged.read_bytes(), dest.read_bytes())
        staged.write_bytes(b"abc\ndef\n")
        update_metadata(staged, dest, b"today")
        self.assertEqual(staged.read_bytes(), b"# Last Update: today\n# Total Rules: 2\nabc\ndef\n")

    def test_publication_retires_only_generated_special_lists(self):
        for client in ("loon", "surge"):
            folder = self.root / client / "geosite"
            folder.mkdir(parents=True)
            staged = self.stage / client / "geosite"
            staged.mkdir(parents=True)
            (folder / "old.list").write_bytes(b"# Last Update: today\n# Total Rules: 1\nold\n")
            (folder / "manual.list").write_bytes(b"manual\n")
            (staged / "new.list").write_bytes(b"new\n")
        build.publish(self.stage, self.root)
        for client in ("loon", "surge"):
            folder = self.root / client / "geosite"
            self.assertFalse((folder / "old.list").exists())
            self.assertEqual((folder / "manual.list").read_bytes(), b"manual\n")
            self.assertEqual((folder / "new.list").read_bytes(), b"new\n")

    def test_publication_rolls_back_overwrites_and_new_files(self):
        for base in [self.stage, self.root]:
            (base / "loon/geosite").mkdir(parents=True)
        retired = self.root / "loon/geosite/old.list"
        original_list = b"# Last Update: yesterday\n# Total Rules: 1\nold\n"
        retired.write_bytes(original_list)
        for name in ("a", "b", "c"):
            (self.stage / "loon" / name).write_bytes(b"new")
        for name in ("a", "c"):
            (self.root / "loon" / name).write_bytes(b"old")
        original = Path.replace

        def failing(src, dest):
            if src == self.stage / "loon/c":
                raise OSError("simulated failure")
            return original(src, dest)

        with patch.object(Path, "replace", failing), self.assertRaises(OSError):
            build.publish(self.stage, self.root)
        self.assertEqual(retired.read_bytes(), original_list)
        self.assertFalse((self.root / "loon/b").exists())
        for name in ("a", "c"):
            self.assertEqual((self.root / "loon" / name).read_bytes(), b"old")

    def test_dat_wire_format(self):
        expected = [(0, b"token"), (1, b"^a.*$"), (2, b"example.org"), (3, b"www.example.org")]
        for tag in ("cdn", "download"):
            (self.stage / tag).write_bytes(b"keyword:token\nregexp:^a.*$\ndomain:example.org\nfull:www.example.org\n")
        dest = self.root / "test.dat"
        build.convert.compile_dat(self.stage, dest)
        groups = list(special._fields(dest.read_bytes()))
        self.assertEqual(len(groups), 2)
        for (number, data), name in zip(groups, (b"CDN", b"DOWNLOAD")):
            self.assertEqual(number, 1)
            fields = list(special._fields(data))
            self.assertEqual(fields[0], (1, name))
            rules = [dict(special._fields(body)) for key, body in fields if key == 2]
            self.assertEqual([(r.get(1, 0), r[2]) for r in rules], expected)
