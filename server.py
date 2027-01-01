"""InkMind LAN collector. Never serve the working directory."""
import base64
import datetime as dt
import ipaddress, json, os, re, secrets, socket, sqlite3, ssl, threading, zipfile
from contextlib import closing
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import segno
import formula_service
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

BASE = Path(__file__).resolve().parent
ROOT = Path(r'E:\软创大赛\InkMind_Student_Data')
LOCK = threading.Lock()
ADMIN = secrets.token_urlsafe(32)


def certificate(ip):
    pem = ROOT / (ip + '.pem')
    if not pem.exists():
        key = ec.generate_private_key(ec.SECP256R1())
        name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, ip)])
        now = dt.datetime.utcnow()
        cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
                .public_key(key.public_key()).serial_number(x509.random_serial_number())
                .not_valid_before(now-dt.timedelta(days=1)).not_valid_after(now+dt.timedelta(days=365))
                .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address(ip))]), False)
                .sign(key, hashes.SHA256()))
        pem.write_bytes(cert.public_bytes(serialization.Encoding.PEM) + key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(pem)
    return ctx, x509.load_pem_x509_certificate(pem.read_bytes()).fingerprint(hashes.SHA256()).hex()


def database():
    db = sqlite3.connect(ROOT / 'collection.sqlite3')
    db.execute('PRAGMA temp_store=MEMORY')
    db.execute('PRAGMA secure_delete=ON')
    return db


def valid(d):
    a = d['attempt']
    return (formula_service.valid_formulas(a) and d['consent'] is True and d['audio_allowed'] is False and a['audio'] == []
            and all(re.fullmatch('[a-zA-Z0-9_-]{1,24}', d[k]) for k in ('auth_id','user_id'))
            and all(re.fullmatch('[A-F0-9]{12}', v) for v in (d['session_id'], a['attempt_id']))
            and re.fullmatch('Q[1-9][0-9]{0,4}', a['question_id']) and a['status'] in ('done','review')
            and 0 <= a['start'] <= a['end'] and a['w'] > 0 and a['h'] > 0
            and isinstance(a['question'],str) and isinstance(a['actions'],list)
            and all(isinstance(e['type'],str) and isinstance(e['t'],int)
                    and (e['type'] not in ('pen','erase') or isinstance(e['points'],list))
                    for e in a['actions'])
            and isinstance(a['labels'],list) and bool(a['labels'])==(a['status']=='done')
            and all(x['done'] is True and x['state'] and x['confidence'] and x['preference']
                    and a['start'] <= x['start'] <= x['end'] <= a['end'] for x in a['labels']))


def api(db,path,d,raw):
    if path=='/formula-draft':
        return formula_service.save_progress(db,d)
    if path=='/submit':
        # Older batch forms could report an enabled hidden audio checkbox.
        # Accept only an empty audio track and retain the original flag for audit.
        if (d.get('version')=='1.0' and d.get('audio_allowed') is True
                and d['attempt']['audio']==[]):
            d['reported_audio_allowed']=True
            d['audio_allowed']=False
            raw=json.dumps(d,ensure_ascii=False,separators=(',',':')).encode()
        if not valid(d):
            return 422, {}
        a, sid = d['attempt'], d['session_id']
        key = a['attempt_id']
        if db.execute('select 1 from withdrawn where sid=?',(sid,)).fetchone():
            return 410, {}
        old = db.execute('select body from answers where id=?',(key,)).fetchone()
        if old and old[0]!=raw:
            previous=json.loads(old[0])
            if previous['attempt']['status']!='review' or a['status']!='done':
                return 409, {}
            previous['attempt'].update(status='done',labels=a['labels'])
            if not formula_service.merge_progress(previous['attempt'],a):
                return 409, {}
            if previous!=d:
                return 409, {}
            db.execute('update answers set n=?,body=? where id=?',(len(a['labels']),raw,key))
        if not old:
            db.execute('insert into answers values (?,?,?,?,?,?,?)',
                       (key,sid,d['user_id'],a['question_id'],dt.datetime.now().isoformat(timespec='seconds'),len(a['labels']),raw))
        return 200, dict(saved=key)
    if path=='/list':
        return 200, dict(rows=db.execute('select id,sid,uid,qid,stamp,n from answers order by stamp desc').fetchall(),
                         url=URL, qr=QR, fingerprint=FP)
    if path=='/get':
        return 200,json.loads(db.execute('select body from answers where id=?',(d['id'],)).fetchone()[0])
    archive=ROOT/'export.zip'
    if path=='/remove':
        (ROOT/'export.tmp').unlink(missing_ok=True)
        if archive.exists():
            archive.unlink()
        db.execute('insert or ignore into withdrawn values (?)',(d['sid'],))
        db.execute('delete from answers where sid=?',(d['sid'],))
        return 200,{}
    if path=='/export':
        tmp=ROOT/'export.tmp'
        try:
            with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED) as z:
                for key,sid,uid,qid,stamp,body in db.execute('select id,sid,uid,qid,stamp,body from answers'):
                    z.writestr(f"{stamp[:10]}/student_{uid}/{sid}/{qid}_{key}.json",body)
            os.replace(tmp,archive)
        finally:
            tmp.unlink(missing_ok=True)
        return 200,dict(file=str(archive))
    return 404,{}


def page(role):
    html=(BASE/'src/worksheet.html').read_text(encoding='utf-8-sig')
    html=html[:html.index('let rows=[];const openDB')]+'let rows=[];\n'+html[html.index('function clearUI()'):]
    html=(html.replace('，恢复后可重新开启录音','').replace('{{fflate.min.js}}','').replace('本机存储 · 不上传','正式采集 · 提交即存笔迹 · 标注后更新至 E 盘')
          .replace('03　导出','03　同步').replace('存档退出','放弃本题').replace('保存并返回工作台','放弃本题')
          .replace('自动保存到本机','提交后自动同步至 E 盘'))
    js='\n'.join((BASE/(k+'.js')).read_text(encoding='utf-8-sig') for k in ['common',role])
    html=html.replace('</style>',(BASE/'collection.css').read_text(encoding='utf8')+'</style>',1)
    if role=='tablet':
        html=html.replace("audio_allowed:$('audio').checked", 'audio_allowed:false')
        js=js.replace("history.replaceState(null,'','/')","")

        js=js.replace('location.hash.slice(1)','parent.pairKey')
        bank=json.loads((BASE/'calculus.json').read_text(encoding='utf8'))
        refs=json.loads((BASE/'references.json').read_text(encoding='utf8'))
        for item in bank:
            item['reference']=refs[item['id']]
        public=[{k:v for k,v in item.items() if k not in ('answer','mistake')} for item in bank]
        js='const calculus=parent.deskBank;\n'+(BASE/'bank.js').read_text(encoding='utf8')+'\n'+js
        html=html.replace('提交后本题停止书写。','确认后自动同步笔迹，标注完成后更新同一条记录。')
        html=html.replace('q.labels=candidates();','q.labels=candidates();startInkSync();')
        html=html.replace("btn('放弃本题','leave()')","btn('返回工作台','leave()')")
        js+='\n'+(BASE/'formula_ui.js').read_text(encoding='utf8')
        html=html.replace('</style>', '</style><script>'+(BASE/'src/katex.min.js').read_text(encoding='utf8')+'</script>',1)
        fonts=''.join(re.findall(r'@font-face\{[^}]*\}',(BASE/'src/math.css').read_text(encoding='utf8')))
        editor=(BASE/'src/mathlive.min.js').read_text(encoding='utf8')
        html=html.replace('</style>',fonts+':root{--ML__static-fonts:true}</style><script>'+editor+'\nMathfieldElement.fontsDirectory=null;MathfieldElement.soundsDirectory=null;</script>',1)
        sheet=html.replace('</script></html>', '\n'+js+'\n</script></html>')
        read=lambda name:(BASE/'src'/name).read_text(encoding='utf-8-sig')
        main=read('main.html')
        public_json=json.dumps(public,ensure_ascii=False).replace('<',r'\u003c')
        main=main.replace('let current=0,layout=0','window.deskBank='+public_json+';\nlet current=0,layout=0')
        main='\n'.join(line for line in main.splitlines() if 'localStorage' not in line)
        main=main[:main.index('function openLesson(which)')]+(BASE/'workspace.js').read_text(encoding='utf8')+'\n'+main[main.index("window.addEventListener('message',e=>"):]
        main=main.replace('墨迹寻思答题演示','墨迹寻思正式采集').replace('以游客身份进入','以游客身份进入 · 正式采集')
        return (main.replace('{{worksheet}}',base64.b64encode(sheet.encode()).decode())
                .replace('{{math.css}}',read('math.css')).replace('{{three-scene.min.js}}',read('three-scene.min.js'))).encode()
    return html.replace('</script></html>', '\n'+js+'\n</script></html>').encode()


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def reply(self,status,data):
        self.send_response(status)
        self.send_header('Cache-Control','no-store')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; frame-src 'self'; font-src data:; connect-src 'self'; img-src data:; form-action 'none'")
        self.send_header('Content-Type',('text/html' if self.command=='GET' else 'application/json')+'; charset=utf-8')
        self.send_header('Content-Length',str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path!='/':
            return self.reply(404,b'')
        self.reply(200,self.server.page)

    def do_POST(self):
        if (self.headers.get('Host')!=self.server.address or
            not secrets.compare_digest(self.headers.get('Authorization','').encode(),self.server.token)
            or self.path not in self.server.routes):
            return self.reply(403,b'{}')
        try:
            size=int(self.headers['Content-Length'])
            if not 0<size<=32*1024**2:
                return self.reply(413,b'{}')
            if self.path=='/formula' and size>200000:
                return self.reply(413,b'{}')
            raw=self.rfile.read(size)
            d=json.loads(raw)
            if self.path=='/formula':
                status,result=formula_service.recognize(d)
            else:
                with LOCK, closing(database()) as db, db:
                    status,result=api(db,self.path,d,raw)
        except (ValueError,TypeError,KeyError,IndexError,RecursionError):
            status,result=422,{}
        except sqlite3.IntegrityError:
            status,result=409,{}
        except (sqlite3.Error,OSError):
            status,result=503,{}
        self.reply(status,json.dumps(result).encode())


class Server(ThreadingHTTPServer):
    # Allow simultaneous tablet submissions and retries to queue for accept().
    request_queue_size = 64

    def get_request(self):
        sock,addr=super().get_request()
        sock.settimeout(30)
        if self.ctx:
            sock=self.ctx.wrap_socket(sock,server_side=True,do_handshake_on_connect=False)
        return sock,addr

    def handle_error(self,*args):
        pass


def start(ip,port=8444,local=8788,entry='管理入口.html'):
    global URL,QR,FP
    if ROOT.resolve().drive.upper()!='E:' or ROOT.is_symlink():
        raise ValueError('需要 E 盘')
    ROOT.mkdir(exist_ok=True)
    with closing(database()) as db:
        db.executescript('''create table if not exists answers(
          id text primary key,sid text,uid text,qid text,stamp text,n integer,body blob,unique(sid,qid));
          create table if not exists withdrawn(sid text primary key);''')
    ctx,FP=certificate(ip)
    token=secrets.token_urlsafe(32)
    URL=f'https://{ip}:{port}/#{token}'
    QR=segno.make(URL,micro=False).svg_data_uri(scale=5)
    admin=f'http://127.0.0.1:{local}/#{ADMIN}'
    servers=[]
    for host,p,role,key,routes,tls in [
        ('127.0.0.1',local,'admin',ADMIN,['/list','/get','/remove','/export'],None),
        (ip,port,'tablet',token,['/submit','/formula','/formula-draft'],ctx)]:
        srv=Server((host,p),Handler)
        srv.address=f'{host}:{p}'
        srv.ctx=tls
        srv.token=('Bearer '+key).encode()
        srv.routes=routes
        srv.page=page(role)
        servers.append(srv)
    for srv in servers:
        threading.Thread(target=srv.serve_forever,daemon=True).start()
    (ROOT/entry).write_text(f'<meta charset=utf-8><meta http-equiv="refresh" content="0;url={admin}"><a href="{admin}">管理</a>',encoding='utf8')
    return servers


if __name__=='__main__':
    import sys
    ips=[ip for ip in socket.gethostbyname_ex(socket.gethostname())[2] if ip.startswith(('192.168.','10.','172.')) and ipaddress.ip_address(ip).is_private]
    ip=sys.argv[1] if len(sys.argv)>1 else ips[0] if ips else '127.0.0.1'
    if not (ipaddress.ip_address(ip).is_private and ':' not in ip):
        raise ValueError('仅支持私有 IPv4')
    entry='管理入口.html'
    alias=ROOT/'新版管理入口.html'
    if (ROOT/entry).exists():
        import http.client
        client=http.client.HTTPConnection('127.0.0.1',8788,timeout=2)
        try:
            client.request('GET','/')
            response=client.getresponse()
            if response.status==200 and b'inspectRow(' in response.read() and '127.0.0.1:8788/' in (ROOT/entry).read_text(encoding='utf8'):
                os.startfile(ROOT/entry)
                sys.exit(0)
        except (OSError,http.client.HTTPException):
            pass
        finally:
            client.close()
    services=start(ip)
    alias.write_bytes((ROOT/entry).read_bytes())
    print('InkMind',ip,'Ctrl+C 停止。结束前请确认全部平板同步完成。')
    os.startfile(ROOT/entry)
    threading.Event().wait()
