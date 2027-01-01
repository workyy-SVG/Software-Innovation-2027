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
