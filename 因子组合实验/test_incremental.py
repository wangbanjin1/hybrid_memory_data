import json
from pathlib import Path
import random
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import incremental as m


class IncrementalTest(unittest.TestCase):
    def test_restart_and_review(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "test.db"
            db = m.connect(path)
            self.assertEqual(m.generate(db, 15, 411, "regular", 0.4, 120)["缺额"], 0)
            db.close()
            db = m.connect(path)
            self.assertEqual(m.generate(db, 15, 411, "regular", 0.4, 120)["缺额"], 0)
            rows = db.execute("SELECT key,payload FROM plans WHERE batch>0").fetchall()
            self.assertEqual(len(set(k for k, _ in rows)), 30)
            self.assertEqual(m.status(db, "regular")["已验收任务数"], 0)
            first = json.loads(rows[0][1])
            first.update(seed=1, index=2, act="short")
            self.assertEqual(m.fingerprint(first), rows[0][0])
            self.assertEqual(m.review(db, 1, "rejected", [rows[0][0]]), 1)
            self.assertEqual(m.review(db, 1, "accepted"), 14)
            self.assertEqual(m.review(db, 1, "accepted"), 0)
            with self.assertRaises(ValueError):
                m.review(db, 1, "accepted", [rows[0][0]])
            m.review(db, 2, "rejected")
            self.assertEqual(
                m.counts_for(db, "regular", {"accepted"}),
                m.counts_for(db, "regular", {"accepted", "pending"}),
            )
            with patch.object(m, "draw", return_value=first):
                self.assertEqual(m.generate(db, 2, 411, "regular", 0, 5)["缺额"], 2)
            db.close()

    def test_archived(self):
        db = m.connect(":memory:")
        old = json.loads((m.HERE / "规划记录.json").read_text(encoding="utf8"))[0]
        with patch.object(m, "draw", return_value=old):
            self.assertEqual(m.generate(db, 1, 411, "regular", 0, 3)["重复"], 3)
        db.close()

    def test_all_targets(self):
        rng = random.Random(22)
        self.assertEqual(set(m.GUIDES), set(m.CODES))
        for k in m.CODES:
            pool = "holdout" if k.startswith("E4_") else "regular"
            for _ in range(300):
                p = m.draw(rng, k)
                selected = m.select(p, pool, m.Counter(), k) if p else []
                if selected:
                    self.assertIn(k, selected)
                    self.assertTrue(set(selected) <= set(m.pool_codes(pool)))
                    break
            else:
                self.fail(k)


if __name__ == "__main__":
    unittest.main()
