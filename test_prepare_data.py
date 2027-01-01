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

    def test_formula_time_boundary_and_review_isolation(self):
        from formula_service import VERSION
        record=fixture()
        a=record['attempt']
        self.process(record)
        baseline=self.read('features.jsonl')
        self.assertIsNone(self.read('formula_review.jsonl')['restore_count'])
        # Replace only a later action; it must not enter the 0..1200ms window.
        a['actions'][-2]['type']='formula_view'
        box=[0,0,1,1]
        candidates=['X','x','y','z']
        a.update(review_events=[
            dict(seq=1,ms=10,type='recognize',model=VERSION,box=box,candidates=candidates),
            dict(seq=2,ms=20,type='select',rank=2,box=box),
            dict(seq=3,ms=30,type='edit',method='visual',box=box),
            dict(seq=4,ms=40,type='restore',position=1,box=box),
            dict(seq=5,ms=50,type='confirm',source='manual',rank=0,box=box)],
            formulas=[dict(latex='x+1',source='manual',box=box,candidates=candidates,model=VERSION)])
        self.process(record)
        self.assertEqual(self.read('features.jsonl'),baseline)
        review=self.read('formula_review.jsonl')
        self.assertEqual(review['views'],[dict(ms=6200,before_writing=False)])
        self.assertEqual(review['restore_count'],1)
        self.assertEqual(review['edit_methods'],{'visual':1})
        pair=self.read('formula_pairs.jsonl')
        self.assertEqual(pair['student_latex'],'x+1')
        self.assertEqual(pair['participant'],baseline['participant'])
        self.assertFalse(pair['eligible'])
        self.assertIsNone(pair['matched_rank'])
        a['review_events'][-1]['seq']=99
        self.assertEqual(self.process(record)['warnings'],{'invalid_formula_log':1})
        self.assertEqual(self.read('features.jsonl'),baseline)
        self.assertEqual((self.out/'formula_pairs.jsonl').stat().st_size,0)

    def test_view_cutoff(self):
        from prepare_data import features
        a=dict(start=100,actions=[dict(type='formula_view',t=110),dict(type='pen',t=130),
                                dict(type='formula_view',t=140)])
        f=features(a,[],[],100,110)
        self.assertEqual(f['cumulative_formula_views'],0)
        self.assertIsNone(f['first_formula_view_ms'])
        f=features(a,[],[],120,140)
        self.assertEqual(f['formula_views'],0)
        self.assertTrue(f['viewed_before_writing'])
        self.assertEqual(f['first_formula_view_ms'],10)
        self.assertEqual(f['cumulative_formula_views'],1)

    def test_participant_split(self):
        from state_split import split_windows
        rows=[dict(participant=i,attempt=j,eligible=True,target=i%2,
                   confidence='PRIVATE',features=dict(formula_views=i))
              for i in range(10) for j in range(3)]
        groups,assignment=split_windows(rows+[dict(eligible=False)])
        self.assertEqual(len(assignment),10)
        for name,items in groups.items():
            self.assertTrue(items)
            for item in items:
                self.assertEqual(set(item),{'x','y'})
                self.assertEqual(assignment[item['x']['formula_views']],name)
        with self.assertRaises(ValueError):
            split_windows(rows[:6])
