import json
import sqlite3
import tempfile
import unittest
import zipfile
from pathlib import Path

from prepare_data import BANK, prepare

SID='AB1234567890'


def fixture():
    item=BANK['C01']
    actions=[
        dict(type='question_start',t=0,seq=1),
        dict(type='pen',device='pen',t=100,end=1100,seq=2,points=[
            dict(t=100,x=0,y=0,seq=3,pressure=.2),
            dict(t=1100,x=300,y=400,seq=4,pressure=.8)]),
        dict(type='away',t=1200,seq=5), dict(type='return',t=5200,seq=6),
        dict(type='undo',t=6200,seq=7),dict(type='submit',t=8001,seq=8)]
    label=dict(state='Stuck 不知道下一步',reason='概念不清',confidence='高',
               preference='不需要',done=True,label_source='student_replay',
               start=0,end=1200,note='PRIVATE_NOTE',source='random')
    return dict(user_id='USER_PRIVATE',auth_id='AUTH_PRIVATE',session_id=SID,
                consent=True,audio_allowed=False,attempt=dict(attempt_id='123456ABCDEF',
                bank_version='calculus-v1',bank_id='C01',question_id='Q1',status='done',
                question='C01 · '+item['module']+'　'+item['prompt'],start=0,end=8000,
                w=1000,h=500,seq=8,actions=actions,audio=[],labels=[label]))


class Pipeline(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)

    def process(self,*objects):
        path=self.root/'archive.zip'
        with zipfile.ZipFile(path,'w') as z:
            for i,value in enumerate(objects):
                z.writestr(str(i)+'.json',json.dumps(value))
        self.out=self.root/str(len(list(self.root.iterdir())))
        return prepare(path,{SID},self.out)

    def read(self,name):
        return json.loads((self.out/name).read_text(encoding='utf8'))

    def test_values_and_private_fields(self):
        self.process(fixture())
        row=self.read('features.jsonl')
        self.assertEqual(row['target'],1)
        f=row['features']
        for k in ('speed_median','path_widths','pressure_mean'):
            self.assertAlmostEqual(f[k],.5)
        full=self.read('clean.jsonl')['summary']
        self.assertEqual((full['away_ms'],full['max_idle_ms'],full['undo']),(4000,2800,1))
        for p in self.out.iterdir():
            for token in (SID,'PRIVATE','123456ABCDEF'):
                self.assertNotIn(token,p.read_text(encoding='utf8'))

    def test_duplicate(self):
        report=self.process(fixture(),fixture())
        self.assertEqual(report['excluded'],{'duplicate':1})
        self.assertEqual(report['totals']['attempts'],1)

    def test_conflict(self):
        other=fixture()
        other['attempt']['attempt_id']='B'*12
        self.assertEqual(self.process(fixture(),other)['excluded'],{'conflict':2})

    def test_reject(self):
        for field,value in [('status','review'),('audio',[1]),('w',0),('labels',[]),
                            ('question','wrong'),('actions',[]),('seq',20)]:
            d=fixture()
            d['attempt'][field]=value
            self.assertFalse(self.process(d)['totals'])
        d=fixture()
        d['consent']=False
        self.assertIn('consent/audio',self.process(d)['excluded'])

    def test_points_and_overlap(self):
        d=fixture()
        pts=d['attempt']['actions'][1]['points']
        pts[1]['t']=50
        self.assertIn('point_time',self.process(d)['excluded'])
        pts[1]['t']=1100
        d['attempt']['labels']*=2
        self.assertIn('label_bounds',self.process(d)['excluded'])

    def test_touch_unknown(self):
        d=fixture()
        d['attempt']['actions'][1]['device']='touch'
        d['attempt']['labels'][0]['state']='Unknown 记不清'
        self.process(d)
        row=self.read('features.jsonl')
        self.assertIsNone(row['target'])
        self.assertIsNone(row['features']['pressure_mean'])

    def test_sqlite_read_only(self):
        path=self.root/'sample.sqlite3'
        db=sqlite3.connect(path)
        db.execute('CREATE TABLE answers(body BLOB)')
        db.executemany('INSERT INTO answers VALUES (?)',[(json.dumps(x),) for x in
                       (fixture(),dict(fixture(),session_id='B'*12))])
        db.commit()
        db.close()
        snapshot=path.read_bytes()
        report=prepare(path,{SID},self.root/'new')
        self.assertEqual(report['excluded'],{'outside_batch':1})
        self.assertEqual(path.read_bytes(),snapshot)
        with self.assertRaises(FileExistsError):
            prepare(path,{SID},self.root/'new')


    def test_two_pen_users_and_unknown_session(self):
        first=fixture()
        second=fixture()
        second.update(session_id='F'*12,user_id='ANOTHER',viewport=[390,844])
        second['attempt']['attempt_id']='C'*12
        second['attempt']['labels'][0]['state']='Thinking 有方向地思考'
        path=self.root/'tablet.zip'
        with zipfile.ZipFile(path,'w') as archive:
            for i,obj in enumerate([first,second]):
                archive.writestr(str(i)+'.json',json.dumps(obj))
        result=prepare(path,{SID,'F'*12},self.root/'pen')
        self.assertEqual(result['totals']['eligible'],2)
        rows=[json.loads(x) for x in (self.root/'pen/features.jsonl').read_text(encoding='utf8').splitlines()]
        self.assertEqual([x['target'] for x in rows],[1,0])
        self.assertNotEqual(rows[0]['participant'],rows[1]['participant'])
        mapping = self.root/'participant_groups.json'
        mapping.write_text(json.dumps([[first['user_id'],second['user_id']]]))
        merged = prepare(path,{SID,'F'*12},self.root/'grouped')
        self.assertEqual(merged['participants'],1)
        self.assertEqual(merged['totals'],result['totals'])
        for name in ('clean.jsonl','features.jsonl'):
            lines=(self.root/'grouped'/name).read_text(encoding='utf8').splitlines()
            self.assertEqual([json.loads(line)['participant'] for line in lines],[1,1])
            self.assertNotIn('ANOTHER',str(lines))
        partial=prepare(path,{SID},self.root/'partial')
        self.assertEqual(partial['totals']['attempts'],1)
        with self.assertRaises(ValueError):
            prepare(path,{'D'*12},self.root/'other')

    def test_quality_flags(self):
        record=fixture()
        point=record['attempt']['actions'][1]['points'][0]
        point.update(x=-4,pressure=1.2)
        result=self.process(record)
        self.assertEqual(result['warnings'],{'outside_canvas':1,'invalid_pressure':1})
        self.assertFalse(self.read('features.jsonl')['eligible'])

    def test_conflicting_aliases_fail_closed(self):
        (self.root/'participant_groups.json').write_text('[["A","B"],["B","C"]]')
        with self.assertRaisesRegex(ValueError,'repeated participant'):
            self.process(fixture())
