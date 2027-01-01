"""Formula metadata and malformed input tests, without loading CUDA."""

import base64
import unittest

from formula_service import VERSION, recognize, valid_formulas


class FormulaServiceTests(unittest.TestCase):
    def test_optional_and_confirmed(self):
        self.assertTrue(valid_formulas({"status": "review"}))
        row = dict(
            box=[0, 0.1, 1, 0.8],
            latex="X",
            candidates=["x", "X"],
            model=VERSION,
            source="candidate",
        )
        self.assertTrue(valid_formulas(dict(status="done", formulas=[row])))
        self.assertFalse(valid_formulas(dict(status="review", formulas=[row])))
        for change in [
            dict(box=[0, 0, 0, 1]),
            dict(box=[-1, 0, 1, 1]),
            dict(latex=""),
            dict(latex="Y"),
            dict(candidates=["X"] * 5),
            dict(model="other"),
            dict(extra=1),
        ]:
            self.assertFalse(
                valid_formulas(dict(status="done", formulas=[row | change]))
            )
        manual = row | dict(source="manual", latex="Y", model=None, candidates=[])
        self.assertTrue(valid_formulas(dict(status="done", formulas=[manual])))
        self.assertFalse(valid_formulas(dict(status="done", formulas=[manual] * 21)))

    def test_no_empty_image(self):
        self.assertEqual(recognize({"pixels": ""})[0], 422)
        white = base64.b64encode(b"\xff" * (384 * 384)).decode()
        self.assertEqual(recognize({"pixels": white})[0], 422)

    def test_progress_is_scoped_and_ordered(self):
        import sqlite3
        import json
        from formula_service import save_progress, fixed

        matrix = r"\begin { m a t r i x } 1 \\ 2 \end { m a t r i x }"
        self.assertEqual(fixed(matrix), r"\begin{matrix} 1 \\ 2 \end{matrix}")
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("create table answers (id,sid,body)")
        db.execute(
            "insert into answers values ('a','s',?)",
            (json.dumps({"attempt": {"status": "review", "actions": [1]}}).encode(),),
        )
        draft = dict(
            index=-1, latex="x^{", candidates=[matrix], model=VERSION, box=[0, 0, 1, 1]
        )
        data = dict(
            attempt_id="a",
            session_id="s",
            progress=dict(formula_revision=2, formulas=[], formula_draft=draft),
        )
        self.assertEqual(save_progress(db, data | dict(session_id="other"))[0], 404)
        self.assertEqual(save_progress(db, data)[0], 200)
        self.assertEqual(save_progress(db, data)[0], 200)
        draft["latex"] = "y"
        self.assertEqual(save_progress(db, data)[0], 409)
        data["progress"]["formula_revision"] = 1
        self.assertEqual(save_progress(db, data)[0], 409)
        row = json.loads(db.execute("select body from answers").fetchone()[0])
        self.assertEqual(row["attempt"]["actions"], [1])
        self.assertEqual(row["attempt"]["formula_draft"]["latex"], "x^{")
        row["attempt"]["status"] = "done"
        db.execute("update answers set body=?", (json.dumps(row),))
        data["progress"]["formula_revision"] = 3
        self.assertEqual(save_progress(db, data)[0], 409)

    def test_blank_revision_cannot_erase_draft(self):
        from formula_service import merge_progress

        draft = dict(
            index=-1,
            box=[0, 0, 1, 1],
            latex="x+1",
            candidates=["x", "X", "y", "z"],
            model=VERSION,
        )
        attempt = dict(
            formula_revision=6, formula_draft=draft, formulas=[], formula_history=[]
        )
        empty = dict(
            formula_revision=7, formula_draft=None, formulas=[], formula_history=[]
        )
        self.assertFalse(merge_progress(attempt, empty))
        self.assertEqual(attempt["formula_draft"], draft)
        self.assertTrue(merge_progress(attempt, empty | dict(formula_history=[draft])))
        self.assertEqual(
            attempt["formula_history"][0]["candidates"], draft["candidates"]
        )
