import os, tempfile, subprocess
from pathlib import Path
import server

with tempfile.TemporaryDirectory(dir=server.BASE) as tmp:
    server.ROOT=Path(tmp).resolve()
    servers=server.start('127.0.0.1',18443,18787)
    try:
        script='test_bank.cjs' if os.getenv('TEST_MODE')=='bank' else 'test_flow.cjs'
        subprocess.run(['node',script],check=True,env=dict(os.environ,
            PAIR=server.URL,MANAGER='http://127.0.0.1:18787/#'+server.ADMIN))
        assert not (server.ROOT/'export.zip').exists()
    finally:
        for srv in servers:
            srv.shutdown()
            srv.server_close()
