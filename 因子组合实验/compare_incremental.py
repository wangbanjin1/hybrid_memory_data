"""Reproduce the planning comparison in isolated, disposable databases."""
import tempfile
from pathlib import Path
import incremental as m


def main():
    for seed in (411, 412, 413):
        for guided in (0, 0.4):
            with tempfile.TemporaryDirectory() as td:
                seen = set()
                for j in range(3 + int(guided > 0)):
                    db = m.connect(Path(td) / "records.db")
                    try:
                        pool = "regular" if j < 3 else "holdout"
                        size = 60 if j < 3 else 24
                        result = m.generate(db, size, seed, pool, guided if j < 3 else 1, 120)
                        keys = {k for (k,) in db.execute("SELECT key FROM plans WHERE batch=?", (j + 1,))}
                        assert len(keys) == size and not keys & seen
                        seen.update(keys)
                        # Simulate QA passing only in this disposable database.
                        m.review(db, j + 1, "accepted")
                        print(seed, guided, pool, j + 1, m.status(db, pool)["已验收任务数"],
                              result["累计两两取值含待验收"], result.get("重复", 0))
                    finally:
                        db.close()


if __name__ == "__main__":
    main()
