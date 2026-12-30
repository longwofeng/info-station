import os, unittest, io, zipfile, json, socket, time
from unittest.mock import patch
os.environ.update(STATION_KEYS='a'*32+','+'b'*32,GH_TOKEN='test')
import server as s

class Gateway(unittest.TestCase):
    def setUp(self):
        s.db.execute('delete from tasks')
        self.inputs=[]
        def fake(path,data=None,binary=False):
            if data:
                self.inputs.append(data['inputs'])
                return {}
            if path.startswith('workflows/'):
                return dict(workflow_runs=[dict(id=i+1,display_title=x['station_id']) for i,x in enumerate(self.inputs)])
            if path.endswith('artifacts'):
                return dict(artifacts=[dict(name=n,id=i,expired=False) for i,n in enumerate(['review','fetched-video'])])
            if path.startswith('runs/'):
                return dict(display_title=self.inputs[int(path.split('/')[1])-1]['station_id'],head_branch='main',status='completed',conclusion='success')
            buf=io.BytesIO()
            with zipfile.ZipFile(buf,'w') as z:
                z.writestr('frames/4.jpg',b'image')
                z.writestr('enhanced/index.json',json.dumps(dict(segments=[dict(start=2,end=5,file='s.json',boards=['board.jpg'])])))
                z.writestr('enhanced/board.jpg',b'board')
            return buf
        p=patch.object(s,'gh',fake)
        p.start()
        self.addCleanup(p.stop)
        self.a=dict(url='https://b23.tv/3J33Pxk')

    def test_flow(self):
        t=s.submit('a',self.a)['task']
        self.assertEqual(s.submit('a',self.a)['task'],t)
        self.assertRaises(ValueError,s.execute,'b','status',dict(task=t))
        self.assertEqual(s.submit('a',dict(self.a,level='L3'))['reuse_run'],1)
        self.assertEqual(len(s.execute('a','list',dict(task=t,start=1,end=3))['files']),1)
        self.assertEqual(s.blocks(s.execute('a','overview',dict(task=t)))[-1]['type'],'image')
        self.assertRaises(ValueError,s.execute,'a','read',dict(task=t,file='../secret'))
        s.db.execute('delete from tasks')
        self.assertRaises(ValueError,s.execute,'b','status',dict(task=t))
        self.assertEqual(s.execute('a','status',dict(task=t))['run'],1)

    def test_dispatch_unknown_is_not_automatically_retried(self):
        now=time.time()-181
        tid=s.ticket('a','v',str(int(now))+'a'*16)
        spec=json.dumps(s.spec_for(self.a),sort_keys=True)
        s.db.execute('insert into tasks values(?,?,?,?,NULL)',(tid,'a',spec,now))
        s.db.commit()
        dispatches=[]
        def missing(path,data=None,binary=False):
            if path.startswith('workflows/') and path.endswith('/runs?branch=main&event=workflow_dispatch&per_page=100&page=1'):
                return dict(workflow_runs=[])
            if path.startswith('workflows/') and data:
                dispatches.append(data)
                return {}
            raise AssertionError(path)
        with patch.object(s,'gh',missing):
            state=s.submit('a',self.a)
            self.assertEqual(state['task'],tid)
            self.assertEqual(state['status'],'dispatch_unknown')
        self.assertEqual(dispatches,[])

    def test_success_without_expected_artifact_is_not_readable_success(self):
        tid='missing-artifact-test'
        s.db.execute('insert into tasks values(?,?,?,?,?)',(tid,'a',json.dumps(self.a),time.time(),456))
        s.db.commit()
        def missing(path,data=None,binary=False):
            if path.endswith('/artifacts'):
                return dict(artifacts=[])
            if path.startswith('runs/'):
                return dict(display_title=tid,head_branch='main',status='completed',conclusion='success')
            raise AssertionError(path)
        with patch.object(s,'gh',missing):
            state=s.resolve(s.db.execute('select * from tasks where id=?',(tid,)).fetchone())
        self.assertEqual(state['status'],'artifact_missing')
        self.assertEqual(state['artifact_state'],'missing')
        self.assertEqual(state['artifacts'],{})

    def test_expired_artifact_is_reported_separately(self):
        tid='expired-artifact-test'
        s.db.execute('insert into tasks values(?,?,?,?,?)',(tid,'a',json.dumps(self.a),time.time(),457))
        s.db.commit()
        def expired(path,data=None,binary=False):
            if path.endswith('/artifacts'):
                return dict(artifacts=[dict(name='review',id=8,expired=True)])
            if path.startswith('runs/'):
                return dict(display_title=tid,head_branch='main',status='completed',conclusion='success')
            raise AssertionError(path)
        with patch.object(s,'gh',expired):
            state=s.resolve(s.db.execute('select * from tasks where id=?',(tid,)).fetchone())
        self.assertEqual(state['status'],'artifact_expired')
        self.assertEqual(state['artifact_state'],'expired')

    def test_github_lookup_does_not_hold_database_lock(self):
        import threading
        tid='lock-test'
        s.db.execute('insert into tasks values(?,?,?,?,?)',(tid,'a',json.dumps(self.a),time.time(),123))
        s.db.commit()
        entered=threading.Event()
        release=threading.Event()
        def slow(path,data=None,binary=False):
            entered.set()
            release.wait(2)
            return dict(display_title=tid,head_branch='main',status='in_progress',conclusion=None)
        with patch.object(s,'gh',slow):
            worker=threading.Thread(target=s.execute,args=('a','status',dict(task=tid)))
            worker.start()
            self.assertTrue(entered.wait(1))
            acquired=s.lock.acquire(timeout=0.2)
            self.assertTrue(acquired,'database lock held during GitHub request')
            if acquired:
                s.lock.release()
            release.set()
            worker.join(2)
            self.assertFalse(worker.is_alive())

    def test_archive_resource_ceilings(self):
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,'w') as z:
            z.writestr('small.txt',b'ok')
        with zipfile.ZipFile(io.BytesIO(buf.getvalue())) as z:
            self.assertEqual(len(s.validate_archive(z)),1)
        with patch.object(s,'MAX_ARCHIVE_FILES',0):
            with zipfile.ZipFile(io.BytesIO(buf.getvalue())) as z:
                self.assertRaisesRegex(ValueError,'too many files',s.validate_archive,z)
        with patch.object(s,'MAX_ARCHIVE_MEMBER_BYTES',1):
            with zipfile.ZipFile(io.BytesIO(buf.getvalue())) as z:
                self.assertRaisesRegex(ValueError,'member exceeds',s.validate_archive,z)

    def test_overview_has_aggregate_response_budget(self):
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,'w') as z:
            z.writestr('article.md',b'x'*400000)
            for i in range(10):
                z.writestr('frames/%d.jpg'%i,b'j'*600000)
        tid='overview-limit-test'
        s.db.execute('insert into tasks values(?,?,?,?,?)',(tid,'a',json.dumps(self.a),time.time(),123))
        s.db.commit()
        def fake(path,data=None,binary=False):
            if path.endswith('/artifacts'):
                return dict(artifacts=[dict(name='review',id=1,expired=False)])
            if path.startswith('runs/'):
                return dict(display_title=tid,head_branch='main',status='completed',conclusion='success')
            if binary:
                return io.BytesIO(buf.getvalue())
            raise AssertionError(path)
        with patch.object(s,'gh',fake):
            result=s.execute('a','overview',dict(task=tid))
        self.assertLessEqual(sum(len(v.encode()) for v in result['text'].values()),s.MAX_OVERVIEW_TEXT_BYTES)
        self.assertLessEqual(len(result['pictures']),s.MAX_OVERVIEW_IMAGES)
        self.assertLessEqual(sum(len(__import__('base64').b64decode(x['data'])) for x in result['pictures']),
                             s.MAX_OVERVIEW_IMAGE_BYTES)
        self.assertIn('article.md',result['omitted'])

    def test_catalog_and_raw_download_limits(self):
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,'w') as z:
            z.writestr('one.txt',b'ok')
        with zipfile.ZipFile(io.BytesIO(buf.getvalue())) as z:
            with patch.object(s,'MAX_CATALOG_FILES',0):
                self.assertRaisesRegex(ValueError,'too many files',s.catalog,z,{})
            info=z.getinfo('one.txt')
            info.file_size=s.MAX_RAW_BYTES+1
            handler=object.__new__(s.Handler)
            self.assertRaisesRegex(ValueError,'raw file exceeds',handler.raw,z,'one.txt')

    def test_file_read_chunk_is_bounded_and_continuable(self):
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,'w') as z:
            z.writestr('large.txt',b'a'*(s.MAX_READ_BYTES+10))
        tid='bounded-read-test'
        s.db.execute('insert into tasks values(?,?,?,?,?)',(tid,'a',json.dumps(self.a),time.time(),123))
        s.db.commit()
        def fake(path,data=None,binary=False):
            if path.endswith('/artifacts'):
                return dict(artifacts=[dict(name='review',id=1,expired=False)])
            if path.startswith('runs/'):
                return dict(display_title=tid,head_branch='main',status='completed',conclusion='success')
            if binary:
                return io.BytesIO(buf.getvalue())
            raise AssertionError(path)
        with patch.object(s,'gh',fake):
            first=s.execute('a','read',dict(task=tid,file='large.txt'))
            self.assertEqual(len(__import__('base64').b64decode(first['data'])),s.MAX_READ_BYTES)
            self.assertEqual(first['next'],s.MAX_READ_BYTES)
            second=s.execute('a','read',dict(task=tid,file='large.txt',offset=first['next']))
            self.assertEqual(len(__import__('base64').b64decode(second['data'])),10)
            self.assertIsNone(second['next'])

    def test_validate(self):
        for changes in [dict(url='http://localhost'),dict(url=self.a['url']+'?token=secret'),dict(level='L3',fps=10,seconds=37),dict(reuse_run=1)]:
            self.assertRaises(ValueError,s.spec_for,dict(self.a,**changes))

    def test_http(self):
        import threading, urllib.request as http
        from urllib.error import HTTPError
        host=s.ThreadingHTTPServer(('127.0.0.1',0),s.Handler)
        threading.Thread(target=host.serve_forever,daemon=True).start()
        self.addCleanup(host.server_close)
        self.addCleanup(host.shutdown)
        def post(endpoint,data,key='a'*32,**headers):
            req=http.Request('http://127.0.0.1:%d/'%host.server_port+endpoint,json.dumps(data).encode(),
                             {'Authorization':'Bearer '+key,'Content-Type':'application/json',**headers})
            with http.urlopen(req) as r:
                return r.read()
        for opts,status in [({'key':'bad'},401),({'Origin':'https://invalid.test'},403)]:
            with self.assertRaises(HTTPError) as e:
                post('v1/submit',self.a,**opts)
            self.assertEqual(e.exception.code,status)
        t=json.loads(post('v1/submit',self.a))['task']
        self.assertEqual(post('v1/raw',dict(task=t,file='frames/4.jpg')),b'image')
        def rpc(method,**params):
            return json.loads(post('mcp',dict(jsonrpc='2.0',id=1,method=method,params=params)))['result']
        self.assertIn('tools',rpc('initialize')['capabilities'])
        self.assertEqual(len(rpc('tools/list')['tools']),5)
        self.assertEqual(rpc('tools/call',name='overview',arguments=dict(task=t))['content'][-1]['type'],'image')
        cfg={'STATION_KEYS':'a'*32+','+'b'*32,'A_Hua_DSH_KEYS':'c'*32,
             'STATION_GROUP_team':'d'*32,'OTHER_KEYS':'e'*32,'STATION_PERSON_one':'f'*32}
        with patch.object(s,'credentials',s.load_keys(cfg)):
            for k in 'abcf':
                self.assertEqual(json.loads(post('v1/whoami',{},k*32))['mode'],'personal')
            with self.assertRaises(HTTPError):
                post('v1/whoami',{},'e'*32)
            def shared(user):
                return dict(key='d'*32,**{'X-Station-User':user})
            for label in ('','alice','bob'):
                opts=shared(label)
                self.assertEqual(json.loads(post('v1/whoami',{},**opts)),dict(mode='shared',member=label))
                tid=json.loads(post('v1/submit',self.a,**opts))['task']
                body=dict(jsonrpc='2.0',id=2,method='tools/call',params=dict(name='status',arguments=dict(task=tid)))
                self.assertFalse(json.loads(post('mcp',body,**opts))['result'].get('isError'))
                self.assertTrue(json.loads(post('mcp',body,**shared('other')))['result']['isError'])
            self.assertEqual(len(self.inputs),4)
            with self.assertRaises(HTTPError):
                post('v1/whoami',{},**shared('invalid!'))

    def test_quota(self):
        for i in range(600):
            s.submit('group:'+str(i),self.a)
        self.assertRaisesRegex(ValueError,'hourly limit',s.submit,'group:new',self.a)
        self.assertIn('task',s.submit('other',self.a))

    def test_bounded_server_rejects_excess_connections(self):
        host=s.BoundedThreadingHTTPServer(('127.0.0.1',0),s.Handler,max_connections=1)
        self.addCleanup(host.server_close)
        self.assertTrue(host._request_slots.acquire(blocking=False))
        client,server_socket=socket.socketpair()
        self.addCleanup(client.close)
        host.process_request(server_socket,('local',0))
        response=client.recv(1024)
        self.assertIn(b'503 Service Unavailable',response)
        host._request_slots.release()

    def test_config(self):
        with self.assertRaises(RuntimeError):
            s.load_keys({'STATION_KEYS':'x'*32,'STATION_SHARED_KEYS':'x'*32})
        with self.assertRaises(RuntimeError):
            s.load_keys({'GH_TOKEN':'x'*32,'STATION_KEYS':'x'*32})
