"""Single local GPU worker shared by paired devices. Never write inference inputs."""

import atexit
import base64
import json
import re
import subprocess
import sys
import threading
from pathlib import Path

VERSION = "mathwriting-extended"
BASE = Path(__file__).resolve().parent
LOCK = threading.Lock()
_worker = None


def fixed(text):
    def repair(m):
        name = "".join(m[2].split())
        if re.fullmatch(
            r"[pbvBV]?matrix|aligned|array|cases|gathered|smallmatrix", name
        ):
            return "\\" + m[1] + "{" + name + "}"
        return m[0]

    return re.sub(r"\\(begin|end)\s*\{([a-zA-Z\s*]+)\}", repair, text).strip()


def valid_entries(attempt):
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
        if entry["source"] != (
            "candidate" if latex in map(fixed, choices) else "manual"
        ):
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


FIELDS = (
    "formula_revision",
    "formulas",
    "formula_draft",
    "formula_history",
    "review_events",
)


def valid_formulas(attempt):
    if not valid_events(attempt.get("review_events", [])) or not valid_entries(attempt):
        return False
    if "formula_revision" not in attempt:
        return "formula_draft" not in attempt and "formula_history" not in attempt
    rev = attempt["formula_revision"]
    if type(rev) is not int or not 1 <= rev <= 2**53 - 1 or attempt["status"] != "done":
        return False
    history = attempt.get("formula_history", [])
    if (
        not isinstance(history, list)
        or len(history) > 8
        or not all(
            isinstance(item, dict) and item.get("index") == -1 and valid_draft(item, 0)
            for item in history
        )
    ):
        return False
    return valid_draft(attempt.get("formula_draft"), len(attempt.get("formulas", [])))


def valid_draft(draft, count):
    if draft is None:
        return True
    if not isinstance(draft, dict) or set(draft) != {
        "index",
        "box",
        "latex",
        "candidates",
        "model",
    }:
        return False
    index = draft["index"]
    if type(index) is not int or not -1 <= index < count:
        return False
    entry = draft.copy()
    del entry["index"]
    if (
        not isinstance(entry["latex"], str)
        or len(entry["latex"]) > 1024
        or not isinstance(entry["candidates"], list)
        or len(entry["candidates"]) > 4
        or not all(isinstance(x, str) for x in entry["candidates"])
    ):
        return False
    # Incomplete input, including just a list of unselected candidates, is valid draft data.
    entry["latex"] = entry["latex"].strip() or "?"
    entry["source"] = (
        "candidate" if entry["latex"] in map(fixed, entry["candidates"]) else "manual"
    )
    return valid_entries({"status": "done", "formulas": [entry]})


def valid_events(events):
    if not isinstance(events, list):
        return False
    last = 0
    for seq, e in enumerate(events, 1):
        if not isinstance(e, dict) or type(e.get("seq")) is not int or e["seq"] != seq:
            return False
        box = e.get("box")
        if not (
            isinstance(box, list)
            and len(box) == 4
            and all(type(v) in (int, float) and 0 <= v <= 1 for v in box)
            and box[0] < box[2]
            and box[1] < box[3]
            and type(e.get("ms")) is int
            and e["ms"] >= last
        ):
            return False
        last = e["ms"]
        kind = e.get("type")
        if not isinstance(kind, str):
            return False
        extra = set(e) - {"type", "box", "seq", "ms"}
        if kind == "recognize":
            choices = e.get("candidates")
            if not (
                extra == {"model", "candidates"}
                and e["model"] == VERSION
                and isinstance(choices, list)
                and 1 <= len(choices) <= 4
                and all(
                    isinstance(x, str) and x.strip() and len(x) <= 1024 for x in choices
                )
            ):
                return False
        elif kind == "edit":
            if extra != {"method"} or e["method"] not in (
                "visual",
                "advanced",
                "clear",
            ):
                return False
        elif kind in ("select", "confirm"):
            if type(e.get("rank")) is not int or not 0 <= e["rank"] <= 4:
                return False
            if kind == "select":
                if extra != {"rank"} or not e["rank"]:
                    return False
            elif extra != {"rank", "source"} or e["source"] != (
                "candidate" if e["rank"] else "manual"
            ):
                return False
        elif kind == "restore":
            if (
                extra != {"position"}
                or type(e["position"]) is not int
                or not 1 <= e["position"] <= 8
            ):
                return False
        elif kind not in ("failed", "empty", "remove", "archive") or extra:
            return False
    return True


def merge_progress(attempt, incoming):
    prior = attempt.get("review_events", [])
    if incoming.get("review_events", [])[: len(prior)] != prior:
        return False
    if "formula_revision" in attempt:
        old = attempt["formula_revision"]
        new = incoming.get("formula_revision", 0)
        if new < old or (
            new == old and any(attempt.get(k) != incoming.get(k) for k in FIELDS)
        ):
            return False
    # A newer revision alone is not authority to erase a pending correction.
    pending = attempt.get("formula_draft")
    if pending and not incoming.get("formula_draft"):
        history = incoming.get("formula_history", [])
        archived = dict(pending, index=-1) in history or (
            history and history != attempt.get("formula_history", [])
        )
        confirmed = incoming.get("formulas", []) != attempt.get(
            "formulas", []
        ) and bool(incoming.get("formulas"))
        if not archived and not confirmed:
            return False
    for key in FIELDS:
        if key in incoming:
            attempt[key] = incoming[key]
        else:
            attempt.pop(key, None)
    return True


def save_progress(db, data):
    sid, key = data["session_id"], data["attempt_id"]
    progress = data["progress"]
    if (
        not isinstance(progress, dict)
        or set(progress) not in (set(FIELDS), set(FIELDS[:-1]), set(FIELDS[:-2]))
        or not valid_formulas(dict(progress, status="done"))
    ):
        return 422, {}
    row = db.execute(
        "select body from answers where sid=? and id=?", (sid, key)
    ).fetchone()
    if row is None:
        return 404, {}
    record = json.loads(row[0])
    attempt = record["attempt"]
    if attempt["status"] != "review" or not merge_progress(attempt, progress):
        return 409, {}
    body = json.dumps(record, ensure_ascii=False, separators=(",", ":")).encode()
    db.execute("update answers set body=? where sid=? and id=?", (body, sid, key))
    return 200, {"saved": key, "revision": progress["formula_revision"]}


if __name__ == "__main__":
    serve()
else:
    atexit.register(stop)
