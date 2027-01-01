"""Build a local MathWriting cache without unpacking arbitrary archive paths."""

import argparse
from concurrent.futures import ProcessPoolExecutor
from collections import deque
import json
import tarfile
from xml.etree import ElementTree as ET

from PIL import Image
from evaluate_formula import tokens
from formula_ocr import MODEL, render, traces


def register(ids, name):
    if name in ids:
        raise ValueError(f"Duplicate sample: {name}")
    ids.add(name)


def convert(raw, name, path):
    xml = ET.fromstring(raw)
    label = xml.findtext("{*}annotation[@type='normalizedLabel']")
    if not label:
        raise ValueError(name)
    img = render(traces(xml), mathwriting=True)
    img.resize((384, 384), Image.Resampling.BICUBIC).save(
        path.with_suffix(".png"), compress_level=1
    )
    path.with_suffix(".json").write_text(json.dumps([name, " ".join(tokens(label))]))


def prepare(count, expanded=False, extended=False):
    if count < 1:
        raise ValueError("count must be positive")
    ids = set()
    limits = {"train": count, "valid": 256, "test": 100}
    if expanded:
        limits.update(valid=512, test=1100)
    if extended:
        limits.update(valid=512, test=2100)
    pending = deque()
    seen = {s: 0 for s in limits}
    for split in limits:
        (MODEL / split).mkdir(exist_ok=True)
    with (
        ProcessPoolExecutor(max_workers=4) as pool,
        tarfile.open(MODEL.parent / "InkMind_Data/mathwriting-2024.tgz") as archive,
    ):
        for item in archive:
            parts = item.name.split("/")
            if (
                len(parts) != 3
                or parts[0] != "mathwriting-2024"
                or not item.name.endswith(".inkml")
            ):
                continue
            split = parts[1]
            if split not in limits or seen[split] >= limits[split] or not item.isfile():
                continue
            register(ids, parts[2])
            path = MODEL / split / f"{seen[split]:06}"
            if (
                path.with_suffix(".json").exists()
                and path.with_suffix(".png").exists()
                and json.loads(path.with_suffix(".json").read_text())[0] == parts[2]
            ):
                pass
            else:
                pending.append(
                    pool.submit(
                        convert, archive.extractfile(item).read(), parts[2], path
                    )
                )
                if len(pending) >= 64:
                    pending.popleft().result()
            seen[split] += 1
            if seen[split] % 1000 == 0 or seen[split] == limits[split]:
                print(seen, flush=True)
            if seen == limits:
                for job in pending:
                    job.result()
                return
    raise ValueError(seen)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=12000)
    parser.add_argument("--expanded", action="store_true")
    parser.add_argument("--extended", action="store_true")
    args = parser.parse_args()
    prepare(args.count, args.expanded, args.extended)
