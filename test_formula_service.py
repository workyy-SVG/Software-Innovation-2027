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
