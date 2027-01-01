"""Read the existing public archives in place. Python 3.11+."""
import csv, hashlib, io, json, tarfile, zipfile
from pathlib import Path
from itertools import islice

BASE = Path(__file__).resolve().parent.parent
CAT = json.loads(Path(__file__).with_name('catalog.json').read_text(encoding='utf8'))
DATASETS = sorted(k for k in CAT if not k.startswith('_'))


def source(name):
    info = CAT[name]
    if 'file' in info and name!='_bundle':
        return BASE / 'InkMind_Data' / info['file']
    return BASE / CAT['_bundle']['file']


def verify():
    for key, info in CAT.items():
        if 'file' not in info:
            continue
        path = source(key)
        with path.open('rb') as f:
            if hashlib.file_digest(f,'sha256').hexdigest() != info['sha256']:
                raise ValueError(path.name)
        print('OK',key)


def records(f, filename):
    if filename.endswith('.jsonl'):
        for line in f:
            if line.strip():
                yield json.loads(line)
    elif filename.endswith('.json'):
        data=json.load(f)
        yield from data if isinstance(data,list) else [data]
    else:
        yield f.read()


def _read(key):
    p=source(key)
    if CAT[key]['member']:
        group={'gsm8k':'05','mathdial':'03','prm':'02','mathwriting':'01','silero':'07','scibench':'04'}[key.split('.')[0]]
        with zipfile.ZipFile(p) as z:
            entry,=[n for n in z.namelist() if n.startswith(group+'_') and n.split('/')[-1]==CAT[key]['member']]
            with z.open(entry) as f:
                yield from records(f,entry)
    elif p.suffix=='.parquet':
        import pyarrow.parquet as pq
        with pq.ParquetFile(p) as pf:
            for batch in pf.iter_batches(batch_size=8):
                yield from batch.to_pylist()
    elif p.suffix=='.tgz':
        with tarfile.open(p,'r|gz') as t:
            for entry in t:
                if entry.isfile() and entry.name.lower().endswith('.inkml'):
                    yield entry.name,t.extractfile(entry).read()
    elif p.suffix=='.zip':
        with zipfile.ZipFile(p) as z:
            for n in z.namelist():
                if n.endswith('/'):
                    continue
                if key=='assistments':
                    if n.lower().endswith('.csv'):
                        with z.open(n) as f:
                            yield from csv.DictReader(io.TextIOWrapper(f,encoding='utf-8-sig',errors='replace',newline=''))
                else:
                    yield n,z.read(n)
    else:
        with p.open('rb') as f:
            yield from records(f,p.name)


def load_dataset(name,limit=None):
    if name not in DATASETS:
        raise KeyError(name)
    return islice(_read(name),limit)


if __name__=='__main__':
    import sys
    if '--verify' in sys.argv:
        verify()
    for k in DATASETS:
        print(k,CAT[k]['bytes'],type(next(load_dataset(k,1))).__name__ if '--test' in sys.argv else '')
