"""Build a local MathWriting cache without unpacking arbitrary archive paths."""

import argparse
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


def prepare(count):
    if count < 1:
        raise ValueError("count must be positive")
    ids = set()
    limits = {"train": count, "valid": 256, "test": 100}
    seen = {s: 0 for s in limits}
    for split in limits:
        (MODEL / split).mkdir(exist_ok=True)
    with tarfile.open(MODEL.parent / "InkMind_Data/mathwriting-2024.tgz") as archive:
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
            xml = ET.fromstring(archive.extractfile(item).read())
            label = xml.findtext("{*}annotation[@type='normalizedLabel']")
            if not label:
                raise ValueError(item.name)
            path = MODEL / split / f"{seen[split]:06}"
            img = render(traces(xml), mathwriting=True)
            img.resize((384, 384), Image.Resampling.BICUBIC).save(
                path.with_suffix(".png"), compress_level=1
            )
            path.with_suffix(".json").write_text(
                json.dumps([parts[2], " ".join(tokens(label))])
            )
            seen[split] += 1
            if seen[split] % 1000 == 0 or seen[split] == limits[split]:
                print(seen, flush=True)
            if seen == limits:
                return
    raise ValueError(seen)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=12000)
    prepare(parser.parse_args().count)
