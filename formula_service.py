"""Single local GPU worker shared by paired devices. Never write inference inputs."""

import atexit
import base64
import json
import subprocess
import sys
import threading
from pathlib import Path

VERSION = "mathwriting-extended"
BASE = Path(__file__).resolve().parent
LOCK = threading.Lock()
_worker = None


def valid_formulas(attempt):
    if "formulas" not in attempt:
        return True
    entries = attempt["formulas"]
    if (
        attempt["status"] != "done"
        or not isinstance(entries, list)
        or len(entries) > 20
    ):
        return False
    for entry in entries:
        if not isinstance(entry, dict) or set(entry) != {
            "box",
            "latex",
            "candidates",
            "model",
            "source",
        }:
            return False
        box, latex, choices = entry["box"], entry["latex"], entry["candidates"]
        if not (
            isinstance(box, list)
            and len(box) == 4
            and all(type(v) in (int, float) and 0 <= v <= 1 for v in box)
            and box[0] < box[2]
            and box[1] < box[3]
        ):
            return False
        if not (
            isinstance(choices, list)
            and len(choices) <= 4
            and all(
                isinstance(t, str) and 0 < len(t) <= 1024 and t.strip()
                for t in [latex, *choices]
            )
        ):
            return False
        if entry["source"] != ("candidate" if latex in choices else "manual"):
            return False
        if entry["model"] != (VERSION if choices else None):
            return False
    return True


def stop():
    global _worker
    if _worker is not None:
        _worker.kill()
        _worker.wait()
        _worker.stdin.close()
        _worker.stdout.close()
        _worker = None


def recognize(data):
    global _worker
    image = data["pixels"]
    if not isinstance(image, str) or len(image) != 196608:
        return 422, {}
    pixels = base64.b64decode(image, validate=True)
    if len(pixels) != 384 * 384 or min(pixels) > 240:
        return 422, {}
    if not LOCK.acquire(timeout=3):
        return 429, {}
    try:
        if _worker is None or _worker.poll() is not None:
            stop()
            _worker = subprocess.Popen(
                [
                    str(BASE.parent / ".mathgpu/Scripts/python.exe"),
                    "-X",
                    "utf8",
                    "-u",
                    str(BASE / "formula_service.py"),
                ],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        timer = threading.Timer(24, _worker.kill)
        timer.start()
        try:
            _worker.stdin.write(image.encode("ascii") + b"\n")
            _worker.stdin.flush()
            line = _worker.stdout.readline()
            if not line:
                raise OSError("worker stopped")
            result = json.loads(line)
            return 200, {"model": VERSION, "candidates": result}
        finally:
            timer.cancel()
    except (OSError, ValueError):
        stop()
        return 503, {}
    finally:
        LOCK.release()


def serve():
    import numpy as np
    import torch
    from train_formula import FormulaModel, MODEL, Tokenizer
    from latex_decode import candidates

    torch.set_num_threads(4)
    model = FormulaModel()
    model.load_state_dict(
        torch.load(MODEL / (VERSION + ".pt"), weights_only=True, map_location="cpu")
    )
    model.cuda().eval()
    tokenizer = Tokenizer.from_file(str(MODEL / "tokenizer.json"))
    for raw in sys.stdin.buffer:
        pixels = np.frombuffer(base64.b64decode(raw), dtype=np.uint8).reshape(384, 384)
        x = torch.tensor(pixels, device="cuda").float() / 127.5 - 1
        group = candidates(model, x[None, None].expand(1, 3, -1, -1), tokenizer)[0]
        print(json.dumps([t for t in group if len(t) <= 1024]), flush=True)


if __name__ == "__main__":
    serve()
else:
    atexit.register(stop)
