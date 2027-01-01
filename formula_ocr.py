"""Offline single-expression recognition. No database access."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

MODEL = Path(__file__).resolve().parent.parent / 'mfr'
REV = 'bea257edb2653f2ae413b084f2ac0e8299d08df0'
FILES = {
    'encoder_model.onnx': 'bd8d5c322792e9ec45793af5569e9748f82a3d728a9e00213dbfc56c1486f37d',
    'decoder_model.onnx': 'fd0f92d7a012f3dae41e1ac79421aea0ea888b5a66cb3f9a004e424f82f3daed',
    'tokenizer.json': '3e2ab757277d22639bec28c9d7972e352d3d1dba223051fa674002dc5ab64df3',
}


def verify(download=False):
    import urllib.request
    for name, digest in FILES.items():
        path = MODEL / name
        if download and not path.exists():
            MODEL.mkdir(exist_ok=True)
            tmp = path.with_suffix('.part')
            urllib.request.urlretrieve(
                f'https://huggingface.co/breezedeus/pix2text-mfr/resolve/{REV}/{name}', tmp)
            if hashlib.sha256(tmp.read_bytes()).hexdigest() != digest:
                raise ValueError(name)
            tmp.replace(path)
        if not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(f'Missing or invalid model file: {path}')


def traces(xml):
    return [{'type': 'pen', 'points': [dict(x=float(x), y=float(y))
            for x, y, *_ in (p.split() for p in (node.text or '').split(',') if p.strip())]}
            for node in xml.findall('{*}trace')]


def visible(actions):
    active, redo = [], []
    for event in actions:
        op = event['type']
        if op in ('pen', 'erase', 'clear'):
            active.append(event)
            redo.clear()
        elif op == 'undo' and active:
            redo.append(active.pop())
        elif op == 'redo' and redo:
            active.append(redo.pop())
    start = max((i+1 for i, e in enumerate(active) if e['type'] == 'clear'), default=0)
    return active[start:]


def render(actions, *, mathwriting=False):
    from PIL import Image, ImageDraw, ImageOps
    strokes = visible(actions)
    pts = [p for s in strokes for p in s['points']]
    if not pts or not all(math.isfinite(p[k]) and abs(p[k]) <= 1e7 for p in pts for k in ('x','y')):
        raise ValueError('Empty or invalid ink')
    xs, ys = zip(*[(p['x'], p['y']) for p in pts])
    x0, y0 = min(xs), min(ys)
    span = max(max(xs)-x0, max(ys)-y0)
    if span < 1e-6:
        raise ValueError('No formula')
    scale = 1500 / span
    ink_height = (max(ys)-y0)*scale
    mask = Image.new('L', (1600, 1600))
    draw = ImageDraw.Draw(mask)
    for s in strokes:
        erase = s['type'] == 'erase'
        prev = None
        for p in s['points']:
            x, y = round((p['x']-x0)*scale)+50, round((p['y']-y0)*scale)+50
            pressure = p.get('pressure')
            width = 32 if erase else (s.get('weight') or 1)*(2.2+2*(.5 if pressure is None else pressure))
            w = max(2, round(ink_height*.024 if mathwriting else width*scale))
            color = 0 if erase else 255
            draw.line([prev or (x,y), (x,y)], color, width=w)
            r = w/2
            draw.ellipse((x-r,y-r,x+r,y+r), fill=color)
            prev = x,y
    if not mask.getbbox():
        raise ValueError('No visible ink')
    crop = ImageOps.invert(mask.crop(mask.getbbox()))
    return ImageOps.expand(crop, max(3, round(crop.height*.08)), fill=255)


class Recognizer:
    def __init__(self):
        import onnxruntime as ort
        from tokenizers import Tokenizer
        verify()
        options = ort.SessionOptions()
        options.intra_op_num_threads = 4
        self.encoder, self.decoder = [
            ort.InferenceSession(str(MODEL / f'{name}_model.onnx'), options,
                                 providers=['CPUExecutionProvider'])
            for name in ('encoder', 'decoder')]
        self.tokens = Tokenizer.from_file(str(MODEL / 'tokenizer.json'))

    def predict(self, image, limit=128):
        import numpy as np
        from PIL import Image
        img = image.convert('RGB').resize((384,384), Image.Resampling.BICUBIC)
        pixels = np.asarray(img, dtype=np.float32).transpose(2,0,1)[None]/127.5-1
        hidden, = self.encoder.run(None, {'pixel_values': pixels})
        ids = [2]
        for _ in range(limit):
            logits, = self.decoder.run(None, {'input_ids': np.array([ids], dtype=np.int64),
                                               'encoder_hidden_states': hidden})
            token = int(logits[0,-1].argmax())
            if token == 2:
                result = self.tokens.decode(ids[1:], skip_special_tokens=True).strip()
                if result:
                    return result
                raise ValueError('Empty prediction')
            ids.append(token)
        raise ValueError('Token limit reached')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, nargs='?')
    parser.add_argument('--download', action='store_true')
    args = parser.parse_args()
    if args.download:
        verify(True)
    if args.source:
        if args.source.suffix.lower() == '.inkml':
            image = render(traces(ET.parse(args.source).getroot()), mathwriting=True)
        else:
            data = json.loads(args.source.read_text(encoding='utf-8'))
            image = render(data.get('attempt', data)['actions'])
        print(Recognizer().predict(image))
    elif not args.download:
        parser.error('Provide an InkML or JSON file')
