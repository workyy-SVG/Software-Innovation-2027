import importlib.util
import unittest

GPU_DEPS = all(
    importlib.util.find_spec(m) for m in ("torch", "transformers", "onnx", "PIL")
)


@unittest.skipUnless(GPU_DEPS, "requires formula training dependencies")
class TrainingTests(unittest.TestCase):
    def test_duplicate(self):
        from prepare_formula import register

        ids = set()
        register(ids, "sample.inkml")
        with self.assertRaises(ValueError):
            register(ids, "sample.inkml")

    def test_eos_and_limit(self):
        import torch
        import train_formula as tf

        class Fake:
            def eval(self):
                return self

            def encode(self, x):
                return x

            def decode(self, hidden, ids):
                logits = torch.zeros(2, 1, 6, device=ids.device)
                logits[0, 0, 2 if ids.shape[1] == 2 else 5] = 1
                logits[1, 0, 4] = 1
                return logits

        self.assertEqual(tf.predict(Fake(), torch.ones(2), self, limit=4), ["[5]", ""])

    def decode(self, row):
        return str(row)

    def test_complex_formula(self):
        from train_formula import complex_formula

        self.assertFalse(complex_formula(r"x+1"))
        self.assertTrue(complex_formula(r"\int x dx"))
        self.assertTrue(complex_formula(r"\frac { x ^ 2 } { \sqrt { y } }"))
        self.assertTrue(complex_formula(r"\begin { m a t r i x }"))
        self.assertTrue(complex_formula("x+" * 13))

    def test_augment(self):
        import torch
        from train_formula import augment

        torch.manual_seed(42)
        x = torch.ones(16, 3, 64, 64)
        x[:, :, 16:48, 30:34] = -1
        original = x.clone()
        result = augment(x)
        self.assertTrue(torch.equal(x, original))
        self.assertEqual(x.shape, result.shape)
        self.assertFalse(torch.equal(x, result))
        self.assertTrue(torch.equal(result[:, 0], result[:, 2]))
        self.assertTrue(result.abs().max() <= 1.00001)
        self.assertTrue((result[:, :, 0] == 1).all())
        self.assertTrue((result.amin(dim=(1, 2, 3)) < 0).all())
