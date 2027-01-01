"""Evaluate the first N official MathWriting test expressions in archive order."""
import argparse
import re
import tarfile
from pathlib import Path
from xml.etree import ElementTree as ET

from formula_ocr import Recognizer, render, traces


def tokens(latex):
    # Keep command boundaries, case, braces and mathematical punctuation.
    return re.findall(r'\\[a-zA-Z]+|\\.|[^\s]', latex)


def samples(path):
    with tarfile.open(path, 'r:gz') as archive:
        for item in archive:
            if (item.isfile() and item.name.startswith('mathwriting-2024/test/')
                    and item.name.endswith('.inkml')):
                yield ET.fromstring(archive.extractfile(item).read())


def evaluate(source, count):
    model = Recognizer()
    correct = failed = total = 0
    for xml in source:
        target = xml.findtext("{*}annotation[@type='normalizedLabel']")
        if not target:
            raise ValueError('No reference label')
        total += 1
        try:
            guess = model.predict(render(traces(xml), mathwriting=True))
        except ValueError as error:
            failed += 1
            print(total, error)
        else:
            correct += tokens(guess) == tokens(target)
            print(total, target, '=>', guess)
        if total == count:
            break
    if total != count or failed == total:
        raise RuntimeError('Insufficient samples or no predictions')
    print(f'N={total} exact={correct} ({correct/total:.1%}) failed={failed}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('--count', type=int, default=100)
    args = parser.parse_args()
    if args.count < 1:
        parser.error('count must be positive')
    evaluate(samples(args.archive), args.count)
