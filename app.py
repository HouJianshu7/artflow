"""ArtFlow local creative-work assistant; no artwork interpretation."""
import argparse
import base64
import hashlib
import io
import json
import os
import re
import secrets
import sqlite3
import threading
import uuid
import zipfile
from datetime import datetime, timezone
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MAX_FILE = 15 * 1024 * 1024
MAX_BODY = 22 * 1024 * 1024


def now():
    return datetime.now(timezone.utc).isoformat()


def ident():
    return uuid.uuid4().hex


class Store:
    def __init__(self, directory):
        self.root = Path(directory).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        (self.root / 'uploads').mkdir(exist_ok=True)
        (self.root / 'packages').mkdir(exist_ok=True)
        self.lock = threading.RLock()
        with self.db() as db:
            db.executescript('''
            CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY, name TEXT NOT NULL, created TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS notes(id TEXT PRIMARY KEY, project TEXT NOT NULL, kind TEXT NOT NULL, body TEXT NOT NULL, done INTEGER NOT NULL DEFAULT 0, created TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS files(id TEXT PRIMARY KEY, project TEXT NOT NULL, name TEXT NOT NULL, size INTEGER NOT NULL, sha256 TEXT NOT NULL, created TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS proposals(id TEXT PRIMARY KEY, project TEXT NOT NULL, manifest TEXT NOT NULL, status TEXT NOT NULL, created TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, project TEXT NOT NULL, action TEXT NOT NULL, detail TEXT NOT NULL, created TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS assistant_runs(id TEXT PRIMARY KEY, project TEXT NOT NULL, user_text TEXT NOT NULL, plan TEXT NOT NULL, result TEXT NOT NULL, created TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS checks(id TEXT PRIMARY KEY, project TEXT NOT NULL, file_id TEXT NOT NULL, requirements TEXT NOT NULL, result TEXT NOT NULL, created TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS research_runs(id TEXT PRIMARY KEY, project TEXT NOT NULL, mode TEXT NOT NULL, task TEXT NOT NULL, result TEXT NOT NULL, created TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS delivery_rules(id TEXT PRIMARY KEY, project TEXT NOT NULL UNIQUE, requirements TEXT NOT NULL, source_id TEXT NOT NULL, created TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS drafts(id TEXT PRIMARY KEY, project TEXT NOT NULL, kind TEXT NOT NULL, source_id TEXT NOT NULL, brief TEXT NOT NULL, result TEXT NOT NULL, created TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS versions(id TEXT PRIMARY KEY, project TEXT NOT NULL, parent_id TEXT NOT NULL, label TEXT NOT NULL, remark TEXT NOT NULL, created TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS reference_images(id TEXT PRIMARY KEY, project TEXT NOT NULL, platform TEXT NOT NULL, url TEXT NOT NULL, title TEXT NOT NULL, preview_url TEXT NOT NULL, thumbnail TEXT NOT NULL, query TEXT NOT NULL, created TEXT NOT NULL, UNIQUE(project,url));
            CREATE TABLE IF NOT EXISTS reference_searches(id TEXT PRIMARY KEY, project TEXT NOT NULL, query TEXT NOT NULL, result TEXT NOT NULL, created TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS trash(kind TEXT NOT NULL, id TEXT NOT NULL, project TEXT NOT NULL, label TEXT NOT NULL, created TEXT NOT NULL, PRIMARY KEY(kind,id));
            CREATE TABLE IF NOT EXISTS session_plans(id TEXT PRIMARY KEY, project TEXT NOT NULL, state TEXT NOT NULL, created TEXT NOT NULL, updated TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS session_commands(id TEXT PRIMARY KEY, project TEXT NOT NULL, signature TEXT NOT NULL, result TEXT NOT NULL, created TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS delivery_setups(id TEXT PRIMARY KEY, project TEXT NOT NULL, payload TEXT NOT NULL, status TEXT NOT NULL, revision INTEGER NOT NULL, result TEXT NOT NULL, created TEXT NOT NULL);
            ''')

    @contextmanager
    def db(self):
        db = sqlite3.connect(self.root / 'artflow.sqlite3')
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    @staticmethod
    def require(db, table, key, include_deleted=False):
        row = db.execute(f'SELECT * FROM {table} WHERE id=?', (key,)).fetchone()
        if row is None:
            raise ValueError('记录不存在。')
        record=dict(row)
        if not include_deleted:
            pid=record['id'] if table=='projects' else record.get('project')
            kind={'projects':'project','notes':'note'}.get(table)
            if (pid and db.execute("SELECT 1 FROM trash WHERE kind='project' AND id=?",(pid,)).fetchone()) or (kind and db.execute('SELECT 1 FROM trash WHERE kind=? AND id=?',(kind,key)).fetchone()):
                raise ValueError('该记录已移到回收站，请先恢复。')
        return record

    @staticmethod
    def active_notes(db, pid):
        return [dict(r) for r in db.execute("SELECT * FROM notes WHERE project=? AND id NOT IN (SELECT id FROM trash WHERE kind='note') ORDER BY created DESC",(pid,))]

    @staticmethod
    def memory_revision(db, pid):
        return db.execute("SELECT COALESCE(MAX(id),0) FROM events WHERE project=? AND action IN ('note_trashed','note_restored')",(pid,)).fetchone()[0]

    @staticmethod
    def delivery_revision(db, pid):
        return db.execute("""SELECT COALESCE(MAX(id),0) FROM events WHERE project=? AND action IN
            ('project_trashed','project_restored','note_added','note_trashed','note_restored',
             'todo_updated','file_uploaded','version_labeled','rules_confirmed','preview_created',
             'rejected','approved_and_packaged')""", (pid,)).fetchone()[0]

    @staticmethod
    def event(db, project, action, detail):
        db.execute('INSERT INTO events(project,action,detail,created) VALUES(?,?,?,?)',
                   (project, action, detail, now()))

    @staticmethod
    def invalidate(db, project):
        db.execute("UPDATE proposals SET status='stale' WHERE project=? AND status='pending'", (project,))
        db.execute("UPDATE delivery_setups SET status='stale' WHERE project=? AND status='pending'", (project,))

    def snapshot(self):
        with self.db() as db:
            result={table: [dict(r) for r in db.execute(f'SELECT * FROM {table} ORDER BY created')]
                    for table in ('projects', 'notes', 'files', 'proposals', 'events', 'assistant_runs', 'checks', 'research_runs', 'delivery_rules', 'drafts', 'versions', 'reference_images', 'reference_searches', 'session_plans', 'delivery_setups')}
            trash=[dict(r) for r in db.execute('SELECT * FROM trash ORDER BY created DESC')]
            hidden_projects={r['id'] for r in trash if r['kind']=='project'}
            hidden_notes={r['id'] for r in trash if r['kind']=='note'}
            names={p['id']:p['name'] for p in result['projects']}
            for table,rows in result.items():
                result[table]=[r for r in rows if (r['id'] if table=='projects' else r['project']) not in hidden_projects and not (table=='notes' and r['id'] in hidden_notes)]
            result['trash']=[{**r,'project_name':names.get(r['project'],'')} for r in trash if r['kind']=='project' or r['project'] not in hidden_projects]
            return result

    def act(self, action, data):
        # Serializes mutations and package downloads, including source verification.
        with self.lock, self.db() as db:
            if action == 'project':
                name = self.clean(data.get('name'), 120)
                pid = ident()
                db.execute('INSERT INTO projects VALUES(?,?,?)', (pid, name, now()))
                self.event(db, pid, 'project_created', name)
                return {'id': pid}
            pid = data.get('project', '')
            if action in ('trash-project','restore-project'):
                project=self.require(db,'projects',pid,include_deleted=True)
                if action=='trash-project':
                    changed=db.execute('INSERT OR IGNORE INTO trash VALUES(?,?,?,?,?)',('project',pid,pid,project['name'],now())).rowcount
                else:
                    changed=db.execute("DELETE FROM trash WHERE kind='project' AND id=?",(pid,)).rowcount
                if changed:
                    self.invalidate(db,pid)
                    self.event(db,pid,'project_trashed' if action=='trash-project' else 'project_restored',pid)
                return {'ok':True,'id':pid}
            self.require(db, 'projects', pid)
            if action in ('trash-note','restore-note'):
                note=self.require(db,'notes',data.get('id'),include_deleted=True)
                if note['project']!=pid:raise ValueError('只能操作当前项目的备忘。')
                if action=='trash-note':
                    changed=db.execute('INSERT OR IGNORE INTO trash VALUES(?,?,?,?,?)',('note',note['id'],pid,note['body'],now())).rowcount
                else:
                    changed=db.execute("DELETE FROM trash WHERE kind='note' AND id=?",(note['id'],)).rowcount
                if changed:
                    self.invalidate(db,pid)
                    self.event(db,pid,'note_trashed' if action=='trash-note' else 'note_restored',note['id'])
            elif action == 'note':
                body = self.clean(data.get('body'), 4000)
                kind = data.get('kind')
                if kind not in ('todo', 'idea', 'decision', 'reference'):
                    raise ValueError('无效的备忘类型。')
                db.execute('INSERT INTO notes VALUES(?,?,?,?,?,?)', (ident(), pid, kind, body, 0, now()))
                self.invalidate(db, pid)
                self.event(db, pid, 'note_added', kind)
            elif action in ('toggle', 'complete'):
                note = self.require(db, 'notes', data.get('id'))
                if note['project'] != pid or note['kind'] != 'todo':
                    raise ValueError('只能更新当前项目的待办。')
                db.execute('UPDATE notes SET done=? WHERE id=?', (1 if action == 'complete' else 1 - note['done'], note['id']))
                self.invalidate(db, pid)
                self.event(db, pid, 'todo_updated', note['id'])
            elif action in ('upload','chat-upload'):
                name = self.clean(data.get('name'), 160)
                if name in ('.', '..') or any(c in name for c in '/\\:') or any(ord(c) < 32 for c in name):
                    raise ValueError('文件名不能包含路径或控制字符。')
                raw = base64.b64decode(data.get('content', ''), validate=True)
                if not raw or len(raw) > MAX_FILE:
                    raise ValueError('请选择非空且不超过 15 MB 的文件。')
                digest = hashlib.sha256(raw).hexdigest()
                if action=='chat-upload':
                    request_id=data.get('request_id')
                    if not isinstance(request_id,str) or not 8<=len(request_id)<=60 or not all(c.isalnum() or c=='-' for c in request_id):raise ValueError('Invalid upload request ID')
                    rid='upload-'+request_id
                    previous=db.execute('SELECT * FROM assistant_runs WHERE id=?',(rid,)).fetchone()
                    if previous:
                        result=json.loads(previous['result']);attachment=result.get('attachments',[{}])[0]
                        if previous['project']!=pid or attachment.get('sha256')!=digest or attachment.get('name')!=name:raise ValueError('Upload request ID conflict')
                        return result
                fid = ident()
                (self.root / 'uploads' / fid).write_bytes(raw)
                db.execute('INSERT INTO files VALUES(?,?,?,?,?,?)', (fid, pid, name, len(raw), digest, now()))
                self.invalidate(db, pid)
                self.event(db, pid, 'file_uploaded', name)
                if action=='chat-upload':
                    from localization import output_language
                    language=output_language(data)
                    result={'ok':True,'file_id':fid,'request_id':rid,'status':'completed','tool':'chat_upload','conversation_version':2,
                            'system_event':True,'language':language,'sources':[],'candidates':[],'latency_ms':0,'pending':'',
                            'attachments':[{'id':fid,'name':name,'size':len(raw),'sha256':digest}],
                            'reply':'附件已保存到当前项目。告诉我版本、用途和交付要求即可继续；文件内容不会发送给模型。' if language=='zh' else
                                    'Attachment saved to this project. Tell me its version, purpose and delivery requirements; file contents are not sent to the model.'}
                    db.execute('INSERT INTO assistant_runs VALUES(?,?,?,?,?,?)',(rid,pid,'',json.dumps({'event':'attachment_uploaded'}),json.dumps(result,ensure_ascii=False),now()))
                    return result
            elif action=='cancel-setup':
                draft=self.require(db,'delivery_setups',data.get('id'))
                if draft['project']!=pid or draft['status']!='pending':raise ValueError('Setup is not pending in this project')
                db.execute("UPDATE delivery_setups SET status='rejected' WHERE id=?",(draft['id'],))
                self.event(db,pid,'setup_rejected',draft['id'])
            elif action == 'version':
                file=self.require(db,'files',data.get('id'))
                if file['project']!=pid:
                    raise ValueError('文件不属于当前作品。')
                parent=data.get('parent_id','')
                if parent:
                    previous=self.require(db,'files',parent)
                    if previous['project']!=pid or previous['created']>=file['created']:
                        raise ValueError('父版本必须是同一作品中更早上传的文件。')
                label=self.clean(data.get('label'),100)
                remark=data.get('remark','')
                if not isinstance(remark,str) or len(remark)>2000:
                    raise ValueError('版本备注最多2000字。')
                db.execute('INSERT OR REPLACE INTO versions VALUES(?,?,?,?,?,?)',
                    (file['id'],pid,parent,label,remark,now()))
                self.invalidate(db,pid)
                self.event(db,pid,'version_labeled',file['id'])
            elif action == 'rules':
                from image_checks import validate_requirements
                if data.get('confirmed') is not True:
                    raise ValueError('请明确确认交付规格。')
                requirements=data.get('requirements',{})
                validate_requirements(requirements)
                source=data.get('source_id','')
                if source:
                    research=self.require(db,'research_runs',source)
                    if research['project']!=pid or research['mode']!='submission':
                        raise ValueError('规格来源必须是当前项目的投稿研究。')
                db.execute('INSERT OR REPLACE INTO delivery_rules VALUES(?,?,?,?,?)',
                    (ident(),pid,json.dumps(requirements),source,now()))
                self.invalidate(db,pid)
                self.event(db,pid,'rules_confirmed',source or 'manual')
            elif action == 'check':
                from image_checks import inspect_image
                file = self.require(db, 'files', data.get('id'))
                if file['project'] != pid:
                    raise ValueError('不能检查其他项目的文件。')
                raw = (self.root/'uploads'/file['id']).read_bytes()
                if hashlib.sha256(raw).hexdigest() != file['sha256']:
                    raise ValueError('原件已变化，请重新上传。')
                requirements = data.get('requirements', {})
                result = inspect_image(raw,file['name'],requirements)
                db.execute('INSERT INTO checks VALUES(?,?,?,?,?,?)',
                    (ident(),pid,file['id'],json.dumps(requirements),json.dumps(result,ensure_ascii=False),now()))
                self.event(db,pid,'export_checked',file['id'])
                return result
            elif action == 'preview':
                return self.create_preview(db, pid, data)
            elif action in ('approve', 'reject'):
                proposal = self.require(db, 'proposals', data.get('id'))
                if proposal['project'] != pid or proposal['status'] != 'pending':
                    raise ValueError('该方案已处理或过期，请重新预览。')
                manifest = json.loads(proposal['manifest'])
                if action == 'reject':
                    db.execute("UPDATE proposals SET status='rejected' WHERE id=?", (proposal['id'],))
                    self.event(db, pid, 'rejected', proposal['id'])
                else:
                    if data.get('confirmed') is not True:
                        raise ValueError('请确认已检查方案和未完成待办。')
                    contents = []
                    for f in manifest['files']:
                        raw = (self.root / 'uploads' / f['id']).read_bytes()
                        if hashlib.sha256(raw).hexdigest() != f['sha256']:
                            raise ValueError('文件内容与预览不一致，禁止打包；请重新上传。')
                        contents.append((f, raw))
                    dest = self.root / 'packages' / (proposal['id'] + '.zip')
                    tmp = dest.with_suffix('.tmp')
                    try:
                        with zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED) as archive:
                            for i, (f, raw) in enumerate(contents, 1):
                                archive.writestr(f"artwork/{i:02d}_{f['name']}", raw)
                            # Private creative notes deliberately stay in the application.
                            public_manifest = {'project': manifest['project'], 'files': manifest['files'],
                                               'description': manifest['description'], 'proposal_id': proposal['id']}
                            archive.writestr('manifest.json', json.dumps(public_manifest, ensure_ascii=False, indent=2))
                            archive.writestr('作品说明.txt', manifest['description'])
                        os.replace(tmp, dest)
                    finally:
                        tmp.unlink(missing_ok=True)
                    db.execute("UPDATE proposals SET status='approved' WHERE id=?", (proposal['id'],))
                    self.event(db, pid, 'approved_and_packaged', proposal['id'])
                if manifest.get('agent'):
                    from delivery_agent import DeliveryWorkflow
                    DeliveryWorkflow.record_outcome(self, db, pid, proposal['id'], manifest, 'rejected' if action == 'reject' else 'approved')
            else:
                raise ValueError('未知操作。')
            return {'ok': True}


    def create_preview(self, db, pid, data, agent=None):
        selected = data.get('files')
        if not isinstance(selected, list) or not selected or len(selected) > 50 or len(set(selected)) != len(selected):
            raise ValueError('请选择 1–50 个不同文件。')
        files = []
        rule=db.execute('SELECT * FROM delivery_rules WHERE project=?',(pid,)).fetchone()
        requirements=json.loads(rule['requirements']) if rule else {}
        for fid in selected:
            f = self.require(db, 'files', fid)
            if f['project'] != pid:
                raise ValueError('不能打包其他项目的文件。')
            if self.digest(f['id']) != f['sha256']:
                raise ValueError('原始文件发生变化，请重新上传。')
            if requirements:
                from image_checks import inspect_image
                report=inspect_image((self.root/'uploads'/fid).read_bytes(),f['name'],requirements)
                if report['status']!='pass':
                    raise ValueError('交付规格检查未通过：'+f['name']+'；'+'；'.join(report['issues']))
            files.append({k: f[k] for k in ('id', 'name', 'size', 'sha256')})
        if sum(f['size'] for f in files) > 100 * 1024 * 1024:
            raise ValueError('单个交付包的原始文件总量不能超过 100 MB。')
        notes = list(reversed(self.active_notes(db,pid)))
        description = data.get('description', '')
        if not isinstance(description, str) or len(description) > 8000:
            raise ValueError('作品说明最多 8000 字。')
        manifest = {'project': self.require(db, 'projects', pid)['name'], 'files': files,
                    'description': description.strip(), 'notes': notes,
                    'requirements':requirements,'rules_id':rule['id'] if rule else None,
                    'open_todos': [n['body'] for n in notes if n['kind'] == 'todo' and not n['done']]}
        if agent is not None:
            manifest['agent'] = agent
        proposal = ident()
        self.invalidate(db, pid)
        db.execute('INSERT INTO proposals VALUES(?,?,?,?,?)',
                   (proposal, pid, json.dumps(manifest, ensure_ascii=False), 'pending', now()))
        self.event(db, pid, 'preview_created', proposal)
        return {'id': proposal}

    def digest(self, fid):
        return hashlib.sha256((self.root / 'uploads' / fid).read_bytes()).hexdigest()

    def package(self, key):
        with self.lock, self.db() as db:
            p = self.require(db, 'proposals', key)
            if p['status'] != 'approved':
                raise ValueError('该交付包尚未获批。')
            return (self.root / 'packages' / (p['id'] + '.zip')).read_bytes()

    @staticmethod
    def clean(value, limit):
        if not isinstance(value, str) or not value.strip() or len(value) > limit:
            raise ValueError(f'内容不能为空，且最多 {limit} 字。')
        return value.strip()


def make_server(store, port=8765):
    from assistant import MemoAssistant
    from research import Researcher
    from drafting import DraftService
    from reference_images import ReferenceService
    researcher = Researcher(store)
    drafter = DraftService(store)
    assistant = MemoAssistant(store, researcher=researcher, drafter=drafter)
    references = ReferenceService(store)
    token = secrets.token_urlsafe(32)

    class Handler(BaseHTTPRequestHandler):
        def send(self, status, raw, content='application/json; charset=utf-8', download_name='artflow-delivery.zip'):
            self.send_response(status)
            self.send_header('Content-Type', content)
            self.send_header('Content-Length', str(len(raw)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' https://*.pinimg.com https://*.pximg.net https://*.wikimedia.org https://embed.pixiv.net; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
            if content == 'application/zip':
                self.send_header('Content-Disposition', 'attachment; filename="'+download_name+'"')
            self.end_headers()
            self.wfile.write(raw)

        def trusted(self):
            host = self.headers.get('Host', '')
            valid = {f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}'}
            origin = self.headers.get('Origin')
            return host in valid and (origin is None or origin == 'http://' + host)

        def do_GET(self):
            if not self.trusted():
                self.send(403, b'{"error":"Forbidden origin"}')
                return
            try:
                if self.path == '/api/health':
                    self.send(200, json.dumps({'application':'ArtFlow','desktop_widgets':2,'storage_id':hashlib.sha256(os.path.normcase(str(store.root.resolve())).encode()).hexdigest()}).encode())
                elif self.path == '/api/state':
                    self.send(200, json.dumps({**store.snapshot(), 'token': token, 'provider':os.environ.get('ARTFLOW_PROVIDER','chatgpt')}, ensure_ascii=False).encode())
                elif re.fullmatch(r'/download/[a-f0-9]{32}', self.path):
                    self.send(200, store.package(self.path.rsplit('/', 1)[1]), 'application/zip')
                elif re.fullmatch(r'/reference-image/[a-f0-9]{64}', self.path):
                    raw, mime = references.image(self.path.rsplit('/', 1)[1])
                    self.send(200, raw, mime)
                elif self.path == '/collector.zip':
                    buffer = io.BytesIO()
                    with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as archive:
                        for name in ('manifest.json','popup.html','popup.css','popup.js','collector.js','README.md'):
                            archive.writestr('ArtFlowCollector/'+name, (ROOT/'browser-extension'/name).read_bytes())
                    self.send(200, buffer.getvalue(), 'application/zip', 'ArtFlowCollector.zip')
                elif self.path in ('/', '/?compact=1', '/?widget=chat', '/?widget=notes', '/?widget=versions', '/?widget=references', '/app.js', '/style.css','/widget-shell.js','/widget-shell.css'):
                    name = 'index.html' if self.path.startswith('/?') or self.path=='/' else self.path[1:]
                    mime = 'text/html' if name.endswith('.html') else 'text/javascript' if name.endswith('.js') else 'text/css'
                    self.send(200, (ROOT / 'static' / name).read_bytes(), mime + '; charset=utf-8')
                else:
                    self.send(404, b'{"error":"Not found"}')
            except (ValueError, OSError) as exc:
                self.send(400, json.dumps({'error': str(exc)}, ensure_ascii=False).encode())

        def do_POST(self):
            if not self.trusted():
                self.send(403, b'{"error":"Forbidden origin","code":"untrusted_origin"}')
                return
            if self.headers.get('X-ArtFlow-Token') != token:
                # Rejected before reading/executing the action: safe for the page
                # to acquire the new process token and retry this request once.
                self.send(403, b'{"error":"Session expired","code":"session_expired"}')
                return
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 < length <= MAX_BODY:
                    raise ValueError('请求过大或为空。')
                if self.path == '/api/reference-batch' and length > 256 * 1024:
                    raise ValueError('采集文件过大，最多 256 KB。')
                data = json.loads(self.rfile.read(length))
                if not isinstance(data, dict) or not self.path.startswith('/api/'):
                    raise ValueError('请求格式错误。')
                if self.path == '/api/chat':
                    result = assistant.run(data)
                elif self.path == '/api/session-action':
                    result = assistant.session_action(data)
                elif self.path == '/api/confirm-setup':
                    result = assistant.confirm_setup(data)
                elif self.path == '/api/research':
                    result = researcher.run(data)
                elif self.path in ('/api/spec-draft','/api/description-draft'):
                    result = drafter.run(data,'spec' if self.path=='/api/spec-draft' else 'description')
                elif self.path in ('/api/image-search', '/api/reference-import', '/api/reference-browser', '/api/reference-batch', '/api/reference-local', '/api/reference-save-candidate'):
                    result = references.run(data, self.path[5:])
                else:
                    result = store.act(self.path[5:], data)
                self.send(200, json.dumps(result).encode())
            except (ValueError, TypeError, OSError) as exc:
                self.send(400, json.dumps({'error': str(exc)}, ensure_ascii=False).encode())

    class Server(ThreadingHTTPServer):
        def server_close(self):
            super().server_close()
            references.browser.shutdown()

    return Server(('127.0.0.1', port), Handler)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--data-dir', default=str(ROOT / 'data'))
    args = parser.parse_args()
    server = make_server(Store(args.data_dir), args.port)
    print(f'ArtFlow: http://127.0.0.1:{server.server_port}', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
