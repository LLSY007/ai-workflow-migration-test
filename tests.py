"""Offline regression tests. Keep these outside the blind test archive."""
import csv
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from pypdf import PdfReader

KIT = Path(__file__).resolve().parent / "kit"

class Reconciliation(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "input"
        shutil.copytree(KIT / "输入", self.root)
        with (self.root / "原始提交.csv").open(encoding="utf-8-sig") as src:
            originals = list(csv.DictReader(src))
        self.rows = []
        for r, action in zip(originals, ["被替换", "采用", "采用", "重复", "采用", "待核", "排除"]):
            self.rows.append([r["编号"], r["姓名"], r["来源"], "附件/"+r["图片代号"]+".png",
                              r["本次同意"], action, r["备注"] or action, 0, "0 0 1 1"])

    def draft(self, *args):
        path = self.root / "记录.csv"
        header = path.read_text(encoding="utf-8-sig").splitlines()[0]
        with path.open("w", encoding="utf-8-sig", newline="") as dest:
            dest.write(header+"\n")
            csv.writer(dest).writerows(self.rows)
        return subprocess.run([sys.executable, str(KIT/"run.py"), str(self.root),
                               "--version", "qa", *args], capture_output=True, text=True)

    def test_manifest(self):
        hashes = json.loads((KIT/"SHA256SUMS.json").read_text(encoding="utf8"))
        for name, expected in hashes.items():
            self.assertEqual(hashlib.sha256((KIT/name).read_bytes()).hexdigest(), expected, name)

    def test_draft(self):
        result = self.draft()
        self.assertEqual(result.returncode, 0, result.stderr)
        out = self.root/"结果"/"qa"
        summary = json.loads((out/"核对.json").read_text(encoding="utf8"))
        self.assertEqual([summary[k] for k in ("应签","原始行","采用","标记重复","被替换","排除")], [6,7,3,1,1,1])
        self.assertEqual(summary["没有对应记录"], ["005 样例戊","006 样例己"])
        self.assertEqual(summary["有记录待核"], ["004 样例丁"])
        doc = PdfReader(next(out.glob("*.pdf")))
        self.assertEqual(len(doc.pages), 2)
        self.assertEqual(len(doc.pages[1].images), 3)

    def reject(self, reason, *args):
        result = self.draft(*args)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(reason, result.stderr)
        self.assertFalse((self.root/"结果"/"qa").exists())

    def test_final_blocked(self):
        self.reject("停止生成正式版", "--final")

    def test_missing_source(self):
        self.rows.pop(1)
        self.reject("漏记原始来源")

    def test_duplicate_source(self):
        self.rows.append(self.rows[0])
        self.reject("来源不在原表或重复")

    def test_swapped_images(self):
        self.rows[1][3], self.rows[4][3] = self.rows[4][3], self.rows[1][3]
        self.reject("图片代号与原表不一致")

    def test_changed_consent(self):
        self.rows[5][4] = "是"
        self.reject("身份或同意与原表不一致")

if __name__ == "__main__":
    unittest.main(verbosity=2)
