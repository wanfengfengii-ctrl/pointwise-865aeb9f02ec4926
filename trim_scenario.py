import argparse
import json
import unittest
from contextlib import closing

from composition.trims import ADMISSION_BUNDLED, configure_admission_policy
from intake.transaction import open_database, write_transaction
from tests.support import LEFT, RIGHT, WallCase, base, cell, stroke


class WallScenario(WallCase):
    policy = "separate"

    def setUp(self):
        super().setUp()
        if self.policy == ADMISSION_BUNDLED:
            with closing(open_database(self.db_path)) as db, write_transaction(db):
                configure_admission_policy(db, "R", ADMISSION_BUNDLED)
    def prepare(self):
        initial = self.open_wall()
        for station in ("甲", "乙"):
            self.take(station, initial)
        return self.edit("甲", "P", [LEFT, RIGHT], "RED")["payload"]

    def trim(self):
        return self.post("/station/edit", round="R", station="甲", id="C",
                         kind="trim", target="P", cells=[LEFT])

    def assert_windows(self, frame, left, right):
        self.assertEqual(frame["cells"][:2], [cell(LEFT, *left), cell(RIGHT, *right)])

    def test_ordinary(self):
        paint = self.prepare()
        self.upload(paint)
        erase = self.edit("甲", "E", [LEFT])["payload"]
        self.upload(erase)
        self.assert_windows(self.current(), ("BLUE", base(LEFT)), ("RED", stroke("甲", "P")))
        self.reopen()
        self.retract("U", "甲", "E")
        red = ("RED", stroke("甲", "P"))
        frame = self.current()
        self.assert_windows(frame, red, red)
        print(json.dumps({"journey": "ordinary_erase_retracted", "wall": frame}, ensure_ascii=False))

    def test_trim_before_paint(self):
        paint = self.prepare()
        cut = self.trim()
        self.assertEqual(cut["payload"]["original"], paint)
        original = self.get("/station/upload", round="R", station="甲", id="P")
        self.assertEqual(original["payload"], paint)
        blue_left = ("BLUE", base(LEFT))
        red_right = ("RED", stroke("甲", "P"))
        self.assert_windows(cut["frame"], blue_left, red_right)
        downstream = self.edit("甲", "E", [LEFT])["payload"]
        self.assertEqual(downstream["targets"], {LEFT: base(LEFT)})

        payload = cut["payload"]
        self.upload(payload, discard=True)
        cut_receipt = self.receipt("甲", "C")
        bundled = self.policy == "bundled"
        self.assertIs(cut_receipt["admitted_original"], bundled)
        self.assertEqual(cut_receipt["target"], {"round": "R", "station": "甲", "id": "P"})
        self.assertEqual(cut_receipt["cells"], [LEFT])
        checked_out = self.take("看样", cut_receipt["revision"])
        self.assert_windows(checked_out, blue_left, red_right if bundled else ("BLUE", base(RIGHT)))
        if bundled:
            first = self.receipt("甲", "P")
            self.assertEqual(first["revision"], cut_receipt["revision"])
        else:
            self.receipt("甲", "P", status=404)
        self.upload({**paint, "color": "GREEN"}, status=409)
        intervening = self.upload(self.edit("乙", "Q", [RIGHT], "GREEN")["payload"])
        original_receipt = self.upload(paint)
        self.assertEqual(original_receipt["cells"], [LEFT, RIGHT])
        if bundled:
            self.assertEqual(original_receipt, first)
            self.assertEqual(self.current()["revision"], intervening["revision"])
        else:
            self.assertGreater(original_receipt["revision"]["seq"], intervening["revision"]["seq"])
        right = ("GREEN", stroke("乙", "Q")) if bundled else red_right
        self.assert_windows(self.current(), blue_left, right)
        self.assertEqual(self.upload(downstream)["targets"], {LEFT: base(LEFT)})
        self.assert_windows(self.current(), (None, None), right)
        before = self.current()
        self.reopen()
        self.assertEqual(self.upload(payload), cut_receipt)
        self.assertEqual(self.upload(paint), original_receipt)
        self.assertEqual(self.current(), before)
        print(json.dumps({"journey": "trim_before_paint", "receipt": cut_receipt,
                          "paint": original_receipt, "wall": before}, ensure_ascii=False))

    def test_old_erase_after_trim(self):
        paint = self.prepare()
        first = self.upload(paint)
        sample = self.seal("OLD", first["revision"])["sample"]
        saved = self.retrieve(sample)
        self.take("乙", first["revision"])
        old_erase = self.edit("乙", "E", [LEFT, RIGHT])["payload"]
        cut_receipt = self.upload(self.trim()["payload"])
        self.assertIs(cut_receipt["admitted_original"], False)
        targets = {LEFT: stroke("甲", "P"), RIGHT: stroke("甲", "P")}
        self.assertEqual(self.upload(old_erase)["targets"], targets)
        self.assert_windows(self.current(), ("BLUE", base(LEFT)), ("BLUE", base(RIGHT)))
        self.retract("U", "乙", "E")
        frame = self.current()
        self.assert_windows(frame, ("BLUE", base(LEFT)), ("RED", stroke("甲", "P")))
        self.assertEqual(self.receipt("甲", "P"), first)
        self.assertEqual(self.retrieve(sample), saved)
        print(json.dumps({"journey": "old_erase_after_trim", "wall": frame,
                          "old_sample": saved}, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description="共绘墙逐笔交件演练")
    parser.add_argument("policy", choices=("baseline", "separate", "bundled"))
    args = parser.parse_args()
    names = ("test_ordinary",) if args.policy == "baseline" else (
        "test_trim_before_paint", "test_old_erase_after_trim")
    suite = unittest.TestSuite()
    for name in names:
        case = WallScenario(name)
        case.policy = args.policy
        suite.addTest(case)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
