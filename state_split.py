"""Split eligible state windows by participant within ONE prepared batch."""

import argparse
import json
from pathlib import Path
import random


def split_windows(rows, seed=42):
    rows = [row for row in rows if row["eligible"] and row["target"] in (0, 1)]
    people = sorted({row["participant"] for row in rows})
    if len(people) < 3:
        raise ValueError("Need at least three eligible participant groups")
    random.Random(seed).shuffle(people)
    n = max(1, len(people) // 5)
    assignment = {
        person: ("test" if i < n else "valid" if i < 2 * n else "train")
        for i, person in enumerate(people)
    }
    groups = {name: [] for name in ("train", "valid", "test")}
    for row in rows:
        groups[assignment[row["participant"]]].append(
            dict(x=row["features"], y=row["target"])
        )
    return groups, assignment


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with (args.batch / "features.jsonl").open(encoding="utf8") as source:
        groups, assignment = split_windows(map(json.loads, source))
    args.output.mkdir(parents=True, exist_ok=False)
    for name, rows in groups.items():
        with (args.output / (name + ".jsonl")).open("x", encoding="utf8") as file:
            for row in rows:
                print(json.dumps(row, allow_nan=False), file=file)
    with (args.output / "groups.jsonl").open("x", encoding="utf8") as file:
        for person, split in assignment.items():
            print(json.dumps(dict(participant=person, split=split)), file=file)
