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
        for i in range(30):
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
