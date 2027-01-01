import unittest
from latex_decode import canonical, rank, balanced, analyze


class DecodeTests(unittest.TestCase):
    def test_canonical(self):
        self.assertEqual(
            canonical(r"x^2 \le \dfrac{1}{2}"), canonical(r"x^{2}\leq\frac{1}{2}")
        )
        self.assertEqual(canonical("a_1"), canonical("a_{1}"))
        for x, y in [
            ("X", "x"),
            ("w", r"\omega"),
            ("x^12", "x^{12}"),
            ("x_1", "x^1"),
            (r"\sin x", r"\sinx"),
            ("1+2", "2+1"),
        ]:
            self.assertNotEqual(canonical(x), canonical(y))

    def test_rank(self):
        self.assertTrue(balanced(r"\{x\}"))
        self.assertFalse(balanced("}{"))
        self.assertEqual(
            rank(["x^{", "x^2", "x^{2}", "X^2", ""]), ["x^2", "X^2", "x^{"]
        )
        self.assertEqual(rank([]), [])

    def test_analysis(self):
        counts, _ = analyze(
            [("x", "X"), ("a", "b"), ("x", "x"), ("x+y", "a+b"), ("x^2", "x")]
        )
        self.assertEqual(
            dict(counts), dict(case=1, single=1, exact=1, multiple=1, one_span=1)
        )
