import os, tempfile, subprocess
from pathlib import Path
import server

with tempfile.TemporaryDirectory(dir=server.BASE) as tmp:
    server.ROOT=Path(tmp).resolve()
    servers=server.start('127.0.0.1',18443,18787)
    try:
        script={'bank':'test_bank.cjs','workspace':'test_workspace.cjs'}.get(os.getenv('TEST_MODE'),'test_flow.cjs')
        subprocess.run(['node',script],check=True,env=dict(os.environ,
            PAIR=server.URL,MANAGER='http://127.0.0.1:18787/#'+server.ADMIN))
        assert not (server.ROOT/'export.zip').exists()
        if script!='test_flow.cjs':
            from contextlib import closing
            from prepare_data import prepare
            import sqlite3
            source=server.ROOT/'collection.sqlite3'
            with closing(sqlite3.connect(source)) as db:
                ids={row[0] for row in db.execute('SELECT DISTINCT sid FROM answers')}
            result=prepare(source,ids,server.ROOT/'analysis')
            print(result)
            assert not result['excluded']
            import json
            clean=(server.ROOT/'analysis/clean.jsonl').read_text(encoding='utf8').splitlines()
            viewed=[json.loads(line)['summary']['formula_views'] for line in clean]
            assert sum(viewed)==(1 if script=='test_workspace.cjs' else 60)
            if script=='test_workspace.cjs':
                rows=(server.ROOT/'analysis/features.jsonl').read_text(encoding='utf8').splitlines()
                assert sorted(json.loads(r)['bank_id'] for r in rows)==['C18','C60']
                assert result['totals']['eligible']==2
                if os.getenv('TEST_FORMULA')=='1':
                    with closing(sqlite3.connect(source)) as db:
                        answers=[json.loads(r[0])['attempt'] for r in db.execute('select body from answers')]
                    assert len(answers)==2
                    logs=[json.loads(r) for r in (server.ROOT/'analysis/formula_review.jsonl').read_text(encoding='utf8').splitlines()]
                    pairs=[json.loads(r) for r in (server.ROOT/'analysis/formula_pairs.jsonl').read_text(encoding='utf8').splitlines()]
                    assert len(logs)==len(pairs)==2
                    assert all(not row['eligible'] and row['candidate_count']==4 for row in pairs)
                    for log in logs:
                        print(log['bank_id'],log['event_counts'])
                        assert log['restore_count']==1 and log['event_counts']['confirm']==(3 if log['bank_id']=='C60' else 2)
                        assert log['event_counts']['recognize']==2 and log['event_counts']['select']==2
                        assert log['edit_methods']['visual']>0 and log['draft_pending']
                        assert all(len(e['candidates'])==4 for e in log['events'] if e['type']=='recognize')
                    print('Verified formula events and isolated exports')
                    for a in answers:
                        assert any(h['latex'].replace(' ','') in ['x^2+42','x^{2}+42'] and len(h['candidates'])==4 for h in a['formula_history'])
                        assert a['formula_draft']['latex']=='x^{'
                        views=[e for e in a['actions'] if e['type']=='formula_view']
                        assert len(views)==int(a['bank_id']=='C60')
                        assert all(e['before_writing'] and e['bank_id']==a['bank_id'] for e in views)
                        assert len(a['formula_draft']['candidates'])==4
                        entry,=a['formulas']
                        assert a['status']=='done' and a['labels'] and entry['model']=='mathwriting-extended'
                        assert 0 < entry['box'][0] < entry['box'][2] < 1
                        if a['bank_id']=='C60':
                            assert entry['source']=='manual' and entry['latex']=='x^{2}+42'
                        else:
                            assert entry['source']=='candidate' and entry['latex']==entry['candidates'][0]
            else:
                assert result['totals']['attempts']==60
    finally:
        for srv in servers:
            srv.shutdown()
            srv.server_close()
