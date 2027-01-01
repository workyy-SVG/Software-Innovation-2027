"""Local, read-only InkMind preprocessing. See FIELDWORK.md."""
import argparse
import hashlib
import json
import math
import re
import sqlite3
import statistics
import zipfile
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path
from formula_features import views, review_rows

BASE = Path(__file__).resolve().parent
BANK = {x['id']: x for x in json.loads((BASE/'calculus.json').read_text(encoding='utf8'))}
LIMIT = 32 * 1024**2
STATES = {'Fluent', 'Thinking', 'Stuck', 'OffTask', 'Unknown'}
EVENTS = set('pen erase undo redo clear question_start submit viewport hint formula_view help_request away return suspend resume'.split())


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def finite(n):
    return type(n) in (int, float) and math.isfinite(n)


def sources(path):
    if path.suffix.lower() == '.zip':
        with zipfile.ZipFile(path) as z:
            for info in z.infolist():
                if info.filename.endswith('.json'):
                    require(info.file_size <= LIMIT, 'oversize')
                    yield z.read(info)
    else:
        with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro', uri=True)) as db:
            db.execute('PRAGMA query_only=ON')
            for row in db.execute('SELECT body FROM answers ORDER BY rowid'):
                yield row[0]


def validate(d):
    a = d['attempt']
    require(d['consent'] is True and d['audio_allowed'] is False and a['audio'] == [], 'consent/audio')
    require(all(re.fullmatch('[A-F0-9]{12}', x) for x in (d['session_id'], a['attempt_id'])), 'id')
    require(re.fullmatch('[A-Za-z0-9_-]{1,24}', d['user_id']) and
            re.fullmatch('[A-Za-z0-9_-]{1,24}', d['auth_id']), 'identity')
    require(a['status']=='done', 'pending')
    viewport=d.get('viewport')
    if viewport is not None:
        require(isinstance(viewport,list) and len(viewport)==2 and
                all(type(n) is int and 0<n<=32768 for n in viewport),'viewport')
    require(re.fullmatch('Q[1-9][0-9]{0,4}', a['question_id']), 'question')
    item = BANK.get(a.get('bank_id'))
    require(item and a.get('bank_version')=='calculus-v1' and
            a['question']==item['id']+' · '+item['module']+'　'+item['prompt'], 'not_current_bank')
    lo, hi = a['start'], a['end']
    w, h = a['w'], a['h']
    require(all(finite(x) for x in (lo,hi,w,h)) and 0<=lo<hi and min(w,h)>0,'dimensions/time')
    events = a['actions']
    require(events and events[0]['type']=='question_start' and events[-1]['type']=='submit','incomplete')
    flags = set()
    seq, last, away = 0, lo, None
    breaks = []
    strokes = []
    for e in events:
        kind, t = e['type'], e['t']
        require(kind in EVENTS and finite(t) and last<=t<=hi+(50 if kind=='submit' else 0),'event_time')
        require(type(e['seq']) is int and e['seq']>seq,'order')
        if e['seq']!=seq+1:
            flags.add('sequence_gap')
        seq, last = e['seq'], t
        if kind in ('away','suspend'):
            require(away is None,'pause')
            away = t
        if kind in ('return','resume'):
            require(away is not None,'pause')
            breaks.append((away,t))
            away = None
        if kind not in ('pen','erase'):
            continue
        require(away is None and e['points'] and e['device'] in ('pen','touch','mouse'),'stroke')
        pts = []
        for v in e['points']:
            x,y,u = v['x'],v['y'],v['t']
            require(all(finite(n) for n in (x,y,u)) and last<=u<=hi,'point_time')
            require(v['seq']==seq+1,'missing_point')
            seq,last = v['seq'],u
            if not (0<=x<=w and 0<=y<=h):
                flags.add('outside_canvas')
            pressure = v.get('pressure') if e['device']=='pen' else None
            if pressure is not None and not (finite(pressure) and 0<=pressure<=1):
                flags.add('invalid_pressure')
                pressure = None
            pts.append((u, x/w, y/h, pressure))
        require(finite(e['end']) and last<=e['end']<=hi,'stroke_end')
        last = e['end']
        strokes.append((kind,e['device'],t,last,pts))
    require(away is None and seq==a['seq'] and events[-1]['t']>=hi,'incomplete')
    require(any(k=='pen' and len(p)>1 for k,_,_,_,p in strokes),'blank')
    labels = sorted(a['labels'],key=lambda x:x['start'])
    require(labels,'missing_labels')
    prev = lo
    for l in labels:
        require(isinstance(l,dict) and l['done'] is True and l['label_source']=='student_replay','unfinished_label')
        require(finite(l['start']) and finite(l['end']) and prev<=l['start']<l['end']<=hi,'label_bounds')
        prev = l['end']
        require(isinstance(l['state'],str) and l['state'].strip(),'label_fields')
        state = l['state'].split()[0]
        require(state in STATES and l['preference'] in ('现在提示','稍后再问','不需要','不确定')
                and l['confidence'] in ('高','中','低','无法确定'),'label_fields')
        require(state!='Stuck' or l.get('reason') not in (None,'','不适用'),'reason')
    if hi-lo<3000 or hi-lo>1800000:
        flags.add('duration_review')
    return strokes,breaks,labels,sorted(flags)


def features(a, strokes, breaks, left, right, final=False):
    """Window [left,right). Length is in canvas widths, preserving aspect ratio."""
    pressure, speeds, xs, ys = [], [], [], []
    counts = Counter()
    distance = 0.
    busy = list(breaks)
    for kind,device,t,end,points in strokes:
        if t>=right or end<left:
            continue
        busy.append((t,end))
        if t>=left or end>left:
            counts[kind]+=1
        prev = None
        for u,x,y,p in points:
            if not (left<=u<right or final and u==right):
                continue
            counts[device+'_samples']+=1
            if kind!='pen':
                continue
            xs.append(x)
            ys.append(y)
            if p is not None:
                pressure.append(p)
            if prev:
                dt = u-prev[0]
                length = math.hypot(x-prev[1],(y-prev[2])*a['h']/a['w'])
                distance+=length
                if dt>0:
                    speeds.append(1000*length/dt)
            prev = (u,x,y)
    cursor = left
    gaps = []
    for start,stop in sorted(busy):
        if start>=right or stop<left:
            continue
        gaps.append(max(0,start-cursor))
        cursor = max(cursor,stop)
    gaps.append(max(0,right-cursor))
    away = sum(max(0,min(right,v)-max(left,u)) for u,v in breaks)
    edits = Counter(e['type'] for e in a['actions'] if left<=e['t']<right+int(final))
    seen_views=views(a,right+int(final))
    return dict(formula_views=edits["formula_view"],
                cumulative_formula_views=len(seen_views),
                first_formula_view_ms=seen_views[0]["ms"] if seen_views else None,
                viewed_before_writing=any(v["before_writing"] for v in seen_views),
                duration_ms=right-left,away_ms=away,pen_strokes=counts['pen'],
                erases=counts['erase'],undo=edits['undo'],redo=edits['redo'],clear=edits['clear'],
                max_idle_ms=max(gaps),idle_2s=sum(x>=2000 for x in gaps),
                path_widths=distance,speed_median=statistics.median(speeds) if speeds else None,
                pen_samples=counts['pen_samples'],touch_samples=counts['touch_samples'],
                mouse_samples=counts['mouse_samples'],pressure_n=len(pressure),
                pressure_mean=statistics.fmean(pressure) if pressure else None,
                pressure_sd=statistics.pstdev(pressure) if len(pressure)>1 else None,
                span_x=max(xs)-min(xs) if xs else None,span_y=max(ys)-min(ys) if ys else None)


def parse(raw):
    try:
        d = json.loads(raw)
        return d if isinstance(d,dict) else {}
    except (ValueError,TypeError,RecursionError):
        return {}


def participant_aliases(path):
    """Explicitly confirmed aliases only. Never infer identity from hardware."""
    mapping = path.parent / 'participant_groups.json'
    if not mapping.exists():
        return {}
    groups = json.loads(mapping.read_text(encoding='utf-8-sig'))
    require(isinstance(groups, list), 'invalid participant groups')
    aliases = {}
    for group in groups:
        require(isinstance(group, list) and len(group) >= 2, 'invalid group')
        for uid in group:
            require(isinstance(uid, str) and re.fullmatch('[A-Za-z0-9_-]{1,24}', uid)
                    and uid not in aliases, 'invalid or repeated participant alias')
            aliases[uid] = group[0]
    return aliases


def prepare(path, allowed, output):
    aliases = participant_aliases(path)
    require(path.is_file(),'input missing')
    require(allowed and all(re.fullmatch('[A-F0-9]{12}',x) for x in allowed),'sessions')
    issues = Counter()
    seen = {}
    conflicted = set()
    slots = defaultdict(set)
    owners = defaultdict(set)
    found = set()
    # Compare before writing anything so conflicts exclude both copies.
    for index,raw in enumerate(sources(path)):
        d = parse(raw)
        if not d:
            issues['malformed']+=1
            continue
        sid = d.get('session_id')
        if not isinstance(sid,str) or sid not in allowed:
            issues['outside_batch']+=1
            continue
        found.add(sid)
        try:
            a = d['attempt']
            key = a['attempt_id']
            require(all(isinstance(x,str) for x in (key,d['user_id'],a['question_id'])), 'id')
            digest = hashlib.sha256(json.dumps(d,sort_keys=True,allow_nan=False).encode()).digest()
            owners[sid].add(d['user_id'])
            slots[sid,a['question_id']].add(key)
            if key in seen:
                if seen[key][1]!=digest:
                    conflicted.add(key)
                else:
                    issues['duplicate']+=1
            else:
                seen[key]=(index,digest)
        except (KeyError,TypeError,ValueError,RecursionError):
            issues['malformed']+=1
    for ids in slots.values():
        if len(ids)>1:
            conflicted.update(ids)
    require(found,'no matching sessions')
    matched=0
    selected={idx for idx,_ in seen.values()}
    output.mkdir(parents=True,exist_ok=False)
    totals = Counter()
    participants = {}
    warnings = Counter()
    def emit(file,obj):
        file.write(json.dumps(obj,ensure_ascii=False,allow_nan=False)+'\n')
    with (output/'clean.jsonl').open('x',encoding='utf8') as clean, \
         (output/'features.jsonl').open('x',encoding='utf8') as rows, \
         (output/'formula_review.jsonl').open('x',encoding='utf8') as review, \
         (output/'formula_pairs.jsonl').open('x',encoding='utf8') as pairs:
        for index,raw in enumerate(sources(path)):
            if index not in selected:
                continue
            matched+=1
            d = parse(raw)
            try:
                a=d['attempt']
                key=a['attempt_id']
                require(key in seen and index==seen[key][0],'source_changed')
                sid=d['session_id']
                if key in conflicted or len(owners[sid])!=1:
                    issues['conflict']+=1
                    continue
                require(hashlib.sha256(json.dumps(d,sort_keys=True,allow_nan=False).encode()).digest()==seen[key][1],'source_changed')
                strokes,breaks,labels,flags=validate(d)
            except (TypeError,KeyError,IndexError,AttributeError,OverflowError,ValueError,RecursionError) as exc:
                if isinstance(exc,ValueError) and str(exc)=='source_changed':
                    raise
                issues[str(exc) if type(exc)==ValueError and re.fullmatch('[a-z_/]+',str(exc)) else 'malformed']+=1
                continue
            totals['attempts']+=1
            warnings.update(flags)
            identity = aliases.get(d['user_id'], d['user_id'])
            person = participants.setdefault(identity, len(participants)+1)
            base=dict(participant=person,attempt=totals['attempts'],bank_id=a['bank_id'],
                      bank_version=a['bank_version'],flags=flags,viewport=d.get('viewport'))
            # A corrupt review stream must not change writing-phase features or eligibility.
            try:
                summary,examples=review_rows(a,base)
            except (ValueError,TypeError,KeyError,AttributeError):
                warnings['invalid_formula_log']+=1
            else:
                emit(review,summary)
                for example in examples:
                    emit(pairs,example)
            segments=[]
            for l in labels:
                lo,hi=l['start'],l['end']
                state=l['state'].split()[0]
                values=features(a,strokes,breaks,lo,hi)
                eligible=(state in ('Stuck','Fluent','Thinking') and l['confidence'] in ('高','中')
                          and not flags and not values['away_ms'] and not values['mouse_samples'])
                segment=dict(start_ms=lo-a['start'],end_ms=hi-a['start'],state=state,
                             confidence=l['confidence'],source=l.get('source') if l.get('source') in
                             ('help','pause','edit','manual','random','whole') else 'other')
                segments.append(segment)
                emit(rows,dict(**base,**segment,features=values,eligible=eligible,
                               target=int(state=='Stuck') if eligible else None))
                totals['segments']+=1
                totals['eligible']+=int(eligible)
            emit(clean,dict(**base,origin_ms=a['start'],aspect=a['h']/a['w'],strokes=strokes,
                            breaks=breaks,segments=segments,
                            summary=features(a,strokes,breaks,a['start'],a['end'],final=True)))
    require(matched==len(selected),'source_changed')
    report=dict(schema=1,participants=len(participants),totals=dict(totals),
                excluded=dict(issues),warnings=dict(warnings),missing_sessions=len(allowed-found))
    (output/'quality.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf8')
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('input',type=Path)
    parser.add_argument('--sessions',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    dest=args.out.resolve()
    require(not dest.is_relative_to(BASE.resolve()),'choose output outside repository')
    sessions=set(args.sessions.read_text(encoding='utf-8-sig').split())
    print(prepare(args.input,sessions,dest))
