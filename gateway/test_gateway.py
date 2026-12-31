import os, unittest, io, zipfile, json, socket, time, sqlite3, secrets, re, hashlib
from unittest.mock import patch
os.environ.update(STATION_KEYS='a'*32+','+'b'*32,GH_TOKEN='test')
import server as s

class Gateway(unittest.TestCase):
    def setUp(self):
        s.db.execute('delete from tasks')
        self.inputs=[]
        self.binary_downloads=0
        def fake(path,data=None,binary=False):
            if binary:
                self.binary_downloads+=1
            if data:
                workflow_path='.github/workflows/'+path.split('/')[1]
                self.inputs.append(dict(data['inputs'],ref=data.get('ref','main'),workflow_path=workflow_path))
                return {}
            if path.startswith('workflows/'):
                workflow_path='.github/workflows/'+path.split('/')[1]
                branch=re.search(r'[?&]branch=([^&]+)',path)
                runs=[dict(id=i+1,display_title=x['station_id'],head_branch=x['ref'],path=x['workflow_path'])
                      for i,x in enumerate(self.inputs) if x['workflow_path']==workflow_path
                      and (not branch or x['ref']==branch.group(1))]
                return dict(workflow_runs=runs)
            if path.endswith('artifacts'):
                return dict(artifacts=[dict(name=n,id=i,expired=False) for i,n in enumerate(['review','fetched-video'])])
            if path.startswith('runs/'):
                dispatched=self.inputs[int(path.split('/')[1])-1]
                return dict(display_title=dispatched['station_id'],head_branch=dispatched.get('ref','main'),path=dispatched['workflow_path'],status='completed',conclusion='success')
            buf=io.BytesIO()
            with zipfile.ZipFile(buf,'w') as z:
                z.writestr('frames/4.jpg',b'image')
                z.writestr('enhanced/index.json',json.dumps(dict(segments=[dict(start=2,end=5,file='s.json',boards=['board.jpg'])])))
                z.writestr('enhanced/board.jpg',b'board')
            return buf
        p=patch.object(s,'gh',fake)
        p.start()
        self.addCleanup(p.stop)
        with s._reuse_stats_lock:
            s._reuse_stats_seen.clear()
        self.a=dict(url='https://b23.tv/3J33Pxk')

        with s._artifact_cache_lock:
            for path, size in s._artifact_cache.values():
                try:
                    os.unlink(path)
                except FileNotFoundError:
                    pass
            s._artifact_cache.clear()
            s._artifact_cache_bytes = 0

    def simulate_restart(self):
        old_db=s.db
        new_db=sqlite3.connect(':memory:',check_same_thread=False)
        new_db.execute('create table tasks(id text primary key, owner text, spec text, created real, run integer)')
        new_db.execute('create table request_events (id integer primary key, ts real, payload text, event_id text)')
        new_db.execute('create unique index request_events_event_id on request_events(event_id) where event_id is not null')
        new_db.execute('create table ledger_meta (key text primary key, value text not null)')
        new_db.executemany('insert into ledger_meta(key,value) values(?,?)', [('schema_version','2'),('ledger_id','test-ledger'),('coverage_start',str(time.time())),('coverage_reason','test_restart')])
        new_db.commit()
        s.db=new_db
        with s._artifact_cache_lock:
            for path,size in s._artifact_cache.values():
                try: os.unlink(path)
                except FileNotFoundError: pass
            s._artifact_cache.clear()
            s._artifact_cache_bytes=0
            s._artifact_download_locks.clear()
        def restore():
            new_db.close()
            s.db=old_db
        self.addCleanup(restore)

    # B01: verify per-owner reuse, concurrent miss coalescing, and bounded LRU eviction.
    def test_artifact_cache_reuses_zip_and_isolates_owners(self):
        payload=io.BytesIO()
        with zipfile.ZipFile(payload,'w') as z:
            z.writestr('frames/one.jpg',b'image')
        raw=payload.getvalue()
        calls=[]
        def download(path,data=None,binary=False):
            calls.append(path)
            return io.BytesIO(raw)
        with patch.object(s,'gh',download):
            for _ in range(2):
                with s.cached_artifact('owner-a',123,7) as stream:
                    self.assertEqual(stream.read(),raw)
            with s.cached_artifact('owner-b',123,7) as stream:
                self.assertEqual(stream.read(),raw)
        self.assertEqual(calls,['artifacts/7/zip','artifacts/7/zip'])
        self.assertEqual(len(s._artifact_cache),2)
        self.assertLessEqual(s._artifact_cache_bytes,s.MAX_CACHE_BYTES)

    def test_artifact_cache_coalesces_concurrent_downloads(self):
        import concurrent.futures, threading
        payload=io.BytesIO()
        with zipfile.ZipFile(payload,'w') as z:
            z.writestr('frames/one.jpg',b'image')
        raw=payload.getvalue()
        calls=[]
        entered=threading.Event()
        def download(path,data=None,binary=False):
            calls.append(path)
            entered.set()
            time.sleep(0.1)
            return io.BytesIO(raw)
        def read():
            with s.cached_artifact('owner-a',124,8) as stream:
                return stream.read()
        with patch.object(s,'gh',download),concurrent.futures.ThreadPoolExecutor(2) as pool:
            futures=[pool.submit(read) for _ in range(2)]
            self.assertTrue(entered.wait(1))
            self.assertEqual([f.result(timeout=2) for f in futures],[raw,raw])
        self.assertEqual(calls,['artifacts/8/zip'])

    def test_artifact_cache_evicts_lru_within_budget(self):
        payload=io.BytesIO()
        with zipfile.ZipFile(payload,'w') as z:
            z.writestr('one.txt',b'x'*40)
        raw=payload.getvalue()
        def download(path,data=None,binary=False):
            return io.BytesIO(raw)
        with patch.object(s,'gh',download),patch.object(s,'MAX_CACHE_ENTRIES',2),patch.object(s,'MAX_CACHE_BYTES',1024):
            for artifact in (1,2):
                with s.cached_artifact('owner-a',125,artifact) as stream:
                    stream.read()
            with s.cached_artifact('owner-a',125,1) as stream:
                stream.read()  # artifact 1 becomes most recently used
            with s.cached_artifact('owner-a',125,3) as stream:
                stream.read()
        self.assertIn(('owner-a','125','1'),s._artifact_cache)
        self.assertIn(('owner-a','125','3'),s._artifact_cache)
        self.assertNotIn(('owner-a','125','2'),s._artifact_cache)
        self.assertLessEqual(s._artifact_cache_bytes,1024)

    def test_artifact_cache_rejects_invalid_zip(self):
        calls=[]
        def download(path,data=None,binary=False):
            calls.append(path)
            return io.BytesIO(b'not a ZIP archive')
        with patch.object(s,'gh',download):
            for _ in range(2):
                with self.assertRaises(zipfile.BadZipFile):
                    with s.cached_artifact('owner-a',127,10) as stream:
                        stream.read()
        self.assertEqual(len(calls),2)
        self.assertEqual(len(s._artifact_cache),0)

    def test_artifact_cache_bypasses_oversized_entries(self):
        payload=io.BytesIO()
        with zipfile.ZipFile(payload,'w') as z:
            z.writestr('one.txt',b'x')
        raw=payload.getvalue()
        calls=[]
        def download(path,data=None,binary=False):
            calls.append(path)
            return io.BytesIO(raw)
        with patch.object(s,'gh',download),patch.object(s,'MAX_CACHE_ENTRY_BYTES',1):
            for _ in range(2):
                with s.cached_artifact('owner-a',126,9) as stream:
                    self.assertEqual(stream.read(),raw)
        self.assertEqual(len(calls),2)
        self.assertEqual(len(s._artifact_cache),0)

    def test_artifact_cache_usage_counts_download_bytes_hits_and_occupancy(self):
        payload=io.BytesIO()
        with zipfile.ZipFile(payload,'w') as z:
            z.writestr('one.txt',b'payload')
        raw=payload.getvalue()
        event={}
        token=s._usage.set(event)
        try:
            with patch.object(s,'gh',lambda *args,**kwargs: io.BytesIO(raw)):
                for _ in range(2):
                    with s.cached_artifact('owner-a',128,11) as stream:
                        self.assertEqual(stream.read(),raw)
        finally:
            s._usage.reset(token)
        self.assertEqual(event['artifact_cache_misses'],1)
        self.assertEqual(event['artifact_cache_hits'],1)
        self.assertEqual(event['artifact_zip_downloads'],1)
        self.assertEqual(event['artifact_zip_download_bytes'],len(raw))
        self.assertEqual(event['artifact_cache_entries'],1)
        self.assertEqual(event['artifact_cache_bytes'],len(raw))

    def test_confirmed_reuse_stats_are_counted_once_per_owner_and_run(self):
        payload=io.BytesIO()
        marker=dict(schema=1,video_reused=True,ocr_track_reused=True,
                    speech_track_reused=False,frame_extraction_succeeded=True)
        with zipfile.ZipFile(payload,'w') as z:
            z.writestr('reuse-stats.json',json.dumps(marker))
        payload.seek(0)
        with zipfile.ZipFile(payload) as archive:
            first={}
            token=s._usage.set(first)
            try:
                s.observe_reuse_stats('owner-a',901,archive)
            finally:
                s._usage.reset(token)
            second={}
            token=s._usage.set(second)
            try:
                s.observe_reuse_stats('owner-a',901,archive)
            finally:
                s._usage.reset(token)
            other_owner={}
            token=s._usage.set(other_owner)
            try:
                s.observe_reuse_stats('owner-b',901,archive)
            finally:
                s._usage.reset(token)
        self.assertEqual(first['video_reuse_count'],1)
        self.assertEqual(first['text_track_reuse_count'],1)
        self.assertEqual(first['ocr_track_reuse_count'],1)
        self.assertEqual(first['speech_track_reuse_count'],0)
        self.assertEqual(first['frame_extraction_count'],1)
        self.assertNotIn('reuse_stats_observed',second)
        self.assertEqual(other_owner['video_reuse_count'],1)

    def test_flow(self):
        t=s.submit('a',self.a)['task']
        self.assertEqual(s.submit('a',self.a)['task'],t)
        self.assertRaises(ValueError,s.execute,'b','status',dict(task=t))
        self.assertEqual(s.submit('a',dict(self.a,level='L3'))['reuse_run'],1)
        self.assertEqual(len(s.execute('a','list',dict(task=t,start=1,end=3))['files']),1)
        self.assertEqual(s.blocks(s.execute('a','overview',dict(task=t)))[-1]['type'],'image')
        self.assertEqual(self.binary_downloads,1,'overview/list should share one downloaded ZIP')
        self.assertRaises(ValueError,s.execute,'a','read',dict(task=t,file='../secret'))
        s.db.execute('delete from tasks')
        self.assertRaises(ValueError,s.execute,'b','status',dict(task=t))
        self.assertEqual(s.execute('a','status',dict(task=t))['run'],1)

    def test_signed_task_recovers_after_restart_without_redispatch_and_refetches_valid_artifact(self):
        task=s.submit('a',self.a)['task']
        first=s.execute('a','overview',dict(task=task))
        self.assertEqual(first['status'],'success')
        self.assertEqual(self.binary_downloads,1)
        self.simulate_restart()
        restored=s.execute('a','overview',dict(task=task))
        self.assertEqual(restored['status'],'success')
        self.assertEqual(restored['run'],1)
        self.assertEqual(len(self.inputs),1,'restart recovery must not dispatch a second workflow')
        self.assertEqual(self.binary_downloads,2,'lost process cache must re-fetch the still-valid immutable artifact')
        row=s.db.execute('select spec,run from tasks where id=? and owner=?',(task,'a')).fetchone()
        self.assertEqual(row[1],1)
        self.assertEqual(json.loads(row[0])['dispatch_ref'],'main')
        self.assertNotIn('_recovered',json.loads(row[0]))

    def test_signed_frame_task_recovers_its_default_test_workflow_after_restart(self):
        source=s.submit('a',self.a)['task']
        frame=s.execute('a','frame',dict(task=source,time=4))['task']
        self.assertEqual(len(self.inputs),2)
        self.assertEqual(self.inputs[1]['ref'],'default-test')
        self.simulate_restart()
        state=s.execute('a','status',dict(task=frame))
        self.assertEqual(state['status'],'success')
        self.assertEqual(state['run'],2)
        self.assertEqual(len(self.inputs),2,'frame recovery must not dispatch another frame')
        row=s.db.execute('select spec,run from tasks where id=?',(frame,)).fetchone()
        self.assertEqual(row[1],2)
        self.assertEqual(json.loads(row[0])['dispatch_ref'],'default-test')

    def test_restart_recovery_distinguishes_failure_missing_and_expired_artifacts(self):
        cases=[
            ('failure',[dict(name='fetched-video',id=91,expired=False)],'failure','missing'),
            ('success',[],'artifact_missing','missing'),
            ('success',[dict(name='review',id=92,expired=True)],'artifact_expired','expired'),
        ]
        for conclusion,artifacts,expected_status,expected_artifact in cases:
            with self.subTest(conclusion=conclusion,artifacts=artifacts):
                task=s.submit('a',dict(self.a,level='L2'))['task']
                dispatch_count=len(self.inputs)
                self.simulate_restart()
                original=s.gh
                def upstream(path,data=None,binary=False):
                    if path.endswith('/artifacts'):
                        return dict(artifacts=artifacts)
                    if path.startswith('runs/'):
                        dispatched=self.inputs[int(path.split('/')[1])-1]
                        return dict(display_title=dispatched['station_id'],head_branch=dispatched['ref'],
                                    path=dispatched['workflow_path'],status='completed',conclusion=conclusion)
                    return original(path,data,binary)
                with patch.object(s,'gh',upstream):
                    state=s.execute('a','status',dict(task=task))
                self.assertEqual(state['status'],expected_status)
                self.assertEqual(state['artifact_state'],expected_artifact)
                self.assertEqual(len(self.inputs),dispatch_count,'recovery must not dispatch another workflow')

    def test_restart_recovery_rejects_wrong_owner_tampering_and_expired_ticket(self):
        task=s.submit('a',self.a)['task']
        self.simulate_restart()
        self.assertRaisesRegex(ValueError,'unknown task',s.execute,'b','status',dict(task=task))
        changed=task[:-1]+('0' if task[-1]!='0' else '1')
        self.assertRaisesRegex(ValueError,'unknown task',s.execute,'a','status',dict(task=changed))
        old_stamp=str(int(time.time())-6*86400)+secrets.token_hex(8)
        expired=s.ticket('a','v',old_stamp)
        self.assertRaisesRegex(ValueError,'expired task',s.execute,'a','status',dict(task=expired))
        self.assertEqual(s.db.execute('select count(*) from tasks').fetchone()[0],0)

    def test_restart_unknown_run_remains_dispatch_unknown_without_redispatch(self):
        old_stamp=str(int(time.time())-240)+secrets.token_hex(8)
        task=s.ticket('a','v',old_stamp)
        self.simulate_restart()
        original=s.gh
        def no_run(path,data=None,binary=False):
            if path.startswith('workflows/'):
                return dict(workflow_runs=[])
            return original(path,data,binary)
        with patch.object(s,'gh',no_run):
            state=s.execute('a','status',dict(task=task))
        self.assertEqual(state['status'],'dispatch_unknown')
        self.assertEqual(len(self.inputs),0,'unknown dispatch must never be recreated after restart')

    def test_restart_upstream_lookup_failure_keeps_signed_task_recoverable(self):
        task=s.submit('a',self.a)['task']
        self.simulate_restart()
        with patch.object(s,'gh',side_effect=TimeoutError):
            self.assertRaises(TimeoutError,s.execute,'a','status',dict(task=task))
        self.assertEqual(len(self.inputs),1)
        state=s.execute('a','status',dict(task=task))
        self.assertEqual(state['status'],'success')
        self.assertEqual(len(self.inputs),1)

    def test_mcp_large_image_preview_tile_and_original(self):
        from PIL import Image
        source=Image.frombytes('RGB',(2400,1600),os.urandom(2400*1600*3))
        png=io.BytesIO()
        source.save(png,format='PNG',compress_level=0)
        original=png.getvalue()
        archive=io.BytesIO()
        with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_STORED) as z:
            z.writestr('frames/large.png',original)
        archive_bytes=archive.getvalue()
        task=s.submit('a',self.a)['task']
        def upstream(path,data=None,binary=False):
            if path.startswith('workflows/'):
                return dict(workflow_runs=[dict(id=801,display_title=task)])
            if path.endswith('/artifacts'):
                return dict(artifacts=[dict(name='review',id=801,expired=False)])
            if path.startswith('runs/'):
                return dict(display_title=task,head_branch='main',status='completed',conclusion='success')
            if binary:
                return io.BytesIO(archive_bytes)
            raise AssertionError(path)
        with patch.object(s,'gh',upstream):
            overview=s.execute('a','overview',dict(task=task))
            self.assertIn('frames/large.png',overview['omitted'])
            preview=s.rpc('a',dict(jsonrpc='2.0',id=1,method='tools/call',
                params=dict(name='image',arguments=dict(task=task,file='frames/large.png',mode='preview'))))
            self.assertFalse(preview['result'].get('isError'))
            preview_meta=json.loads(preview['result']['content'][0]['text'])
            preview_block=next(x for x in preview['result']['content'] if x['type']=='image')
            preview_bytes=__import__('base64').b64decode(preview_block['data'])
            with Image.open(io.BytesIO(preview_bytes)) as im:
                self.assertEqual(im.size,(1600,1067))
                self.assertEqual(im.format,'JPEG')
            self.assertEqual(preview_meta['original_width'],2400)
            self.assertEqual(preview_meta['original_height'],1600)

            tile=s.rpc('a',dict(jsonrpc='2.0',id=2,method='tools/call',
                params=dict(name='image',arguments=dict(task=task,file='frames/large.png',
                                                        mode='tile',x=2300,y=1500,size=512))))
            self.assertFalse(tile['result'].get('isError'))
            tile_meta=json.loads(tile['result']['content'][0]['text'])
            tile_block=next(x for x in tile['result']['content'] if x['type']=='image')
            with Image.open(io.BytesIO(__import__('base64').b64decode(tile_block['data']))) as im:
                self.assertEqual(im.size,(100,100))
                self.assertEqual(im.format,'PNG')
            self.assertFalse(tile_meta['lossy'])

            original_result=s.rpc('a',dict(jsonrpc='2.0',id=3,method='tools/call',
                params=dict(name='image',arguments=dict(task=task,file='frames/large.png',mode='original'))))
            self.assertFalse(original_result['result'].get('isError'))
            original_block=next(x for x in original_result['result']['content'] if x['type']=='image')
            self.assertEqual(__import__('base64').b64decode(original_block['data']),original)
            self.assertEqual(original_block['mimeType'],'image/png')

    def test_mcp_image_limits_and_tool_schema(self):
        from PIL import Image
        image=Image.new('RGB',(256,256),(20,40,60))
        buf=io.BytesIO()
        image.save(buf,format='PNG')
        archive=io.BytesIO()
        with zipfile.ZipFile(archive,'w') as z:
            z.writestr('frames/small.png',buf.getvalue())
        raw=archive.getvalue()
        task=s.submit('a',self.a)['task']
        def upstream(path,data=None,binary=False):
            if path.startswith('workflows/'):
                return dict(workflow_runs=[dict(id=802,display_title=task)])
            if path.endswith('/artifacts'):
                return dict(artifacts=[dict(name='review',id=802,expired=False)])
            if path.startswith('runs/'):
                return dict(display_title=task,head_branch='main',status='completed',conclusion='success')
            if binary:
                return io.BytesIO(raw)
            raise AssertionError(path)
        with patch.object(s,'gh',upstream),patch.object(s,'MAX_MCP_ORIGINAL_IMAGE_BYTES',1):
            result=s.rpc('a',dict(jsonrpc='2.0',id=1,method='tools/call',
                params=dict(name='image',arguments=dict(task=task,file='frames/small.png',mode='original'))))
            self.assertTrue(result['result']['isError'])
            self.assertIn('HTTP raw',result['result']['content'][0]['text'])
        listed=s.rpc('a',dict(jsonrpc='2.0',id=2,method='tools/list',params={}))
        image_tool=next(x for x in listed['result']['tools'] if x['name']=='image')
        self.assertEqual(image_tool['inputSchema']['properties']['mode']['type'],'string')

    def test_frame_extracts_from_existing_video_task_and_returns_source_resolution(self):
        source=s.submit('a',self.a)['task']
        frame_archive=io.BytesIO()
        with zipfile.ZipFile(frame_archive,'w') as z:
            z.writestr('frames/frame.png',b'\x89PNG\r\n\x1a\nframe')
            z.writestr('frames/frame.json',json.dumps(dict(requested_time=1.234,actual_time=1.24,
                source_width=1920,source_height=1080,width=1920,height=1080,
                frame_file='frame.png',mime='image/png',lossy=False,extraction='ffmpeg-source-frame')))
        original_gh=s.gh
        def frame_gh(path,data=None,binary=False):
            if binary:
                self.binary_downloads+=1
                return io.BytesIO(frame_archive.getvalue())
            return original_gh(path,data,binary)
        with patch.object(s,'gh',frame_gh):
            result=s.rpc('a',dict(jsonrpc='2.0',id=9,method='tools/call',
                params=dict(name='frame',arguments=dict(task=source,time=1.234))))
        self.assertFalse(result['result'].get('isError'),result['result'])
        meta=json.loads(result['result']['content'][0]['text'])
        self.assertEqual(meta['status'],'success')
        self.assertEqual(meta['source_task'],source)
        self.assertEqual(meta['source_run'],1)
        self.assertEqual(meta['requested_time'],1.234)
        self.assertEqual(meta['actual_time'],1.24)
        self.assertEqual((meta['width'],meta['height']),(1920,1080))
        image=next(x for x in result['result']['content'] if x['type']=='image')
        self.assertEqual(image['mimeType'],'image/png')
        child=self.inputs[1]
        self.assertEqual(child['ref'],'default-test')
        request=json.loads(child['station_request'])
        self.assertTrue(request['frame_only'])
        self.assertEqual(request['reuse_run'],'1')
        self.assertEqual(request['source_task'],source)
        self.assertEqual(request['frame_at'],1.234)
        self.assertEqual(self.binary_downloads,1)
        def source_expired(path,data=None,binary=False):
            if path=='runs/1/artifacts':
                return dict(artifacts=[dict(name='review',id=0,expired=False)])
            return frame_gh(path,data,binary)
        with patch.object(s,'gh',source_expired):
            second=s.rpc('a',dict(jsonrpc='2.0',id=10,method='tools/call',
                params=dict(name='frame',arguments=dict(task=source,time=1.234))))
        second_meta=json.loads(second['result']['content'][0]['text'])
        self.assertEqual(second_meta['task'],meta['task'])
        self.assertEqual(len(self.inputs),2,'same source/time must reuse the frame task')
        self.assertEqual(self.binary_downloads,1,'cached frame review ZIP must be reused after source expiry')
        with patch.object(s,'gh',source_expired),patch.object(s,'MAX_MCP_ORIGINAL_IMAGE_BYTES',1):
            large=s.execute('a','frame',dict(task=source,time=1.234))
        self.assertEqual(large['image_available_via'],'raw')
        self.assertEqual(large['frame_path'],'frames/frame.png')
        self.assertNotIn('pictures',large)

    def test_frame_can_reuse_video_artifact_when_review_artifact_is_absent(self):
        source=s.submit('a',self.a)['task']
        original_gh=s.gh
        def video_only(path,data=None,binary=False):
            if path=='runs/1/artifacts':
                return dict(artifacts=[dict(name='fetched-video',id=2,expired=False)])
            return original_gh(path,data,binary)
        with patch.object(s,'gh',video_only):
            result=s.execute('a','frame',dict(task=source,time=3))
        self.assertEqual(result['status'],'success')
        self.assertEqual(result['error'],'single-frame metadata is missing')
        self.assertEqual(len(self.inputs),2)
        child=json.loads(self.inputs[1]['station_request'])
        self.assertEqual(child['reuse_run'],'1')

    def test_frame_requires_unexpired_fetched_video_without_redownloading(self):
        source=s.submit('a',self.a)['task']
        original_gh=s.gh
        def expired_source(path,data=None,binary=False):
            if path=='runs/1/artifacts':
                return dict(artifacts=[dict(name='review',id=1,expired=False)])
            return original_gh(path,data,binary)
        with patch.object(s,'gh',expired_source):
            result=s.execute('a','frame',dict(task=source,time=2))
        self.assertEqual(result['status'],'source_unavailable')
        self.assertIn('no new video download',result['message'])
        self.assertEqual(len(self.inputs),1)

    def test_default_l1_does_not_dispatch_frame_extraction(self):
        result=s.submit('a',dict(url=self.a['url'],level='L1'))
        self.assertEqual(result['status'],'pending')
        self.assertEqual(len(self.inputs),1)
        self.assertNotIn('frame_only',json.loads(self.inputs[0]['station_request']))

    def test_frame_requires_owned_video_task_and_valid_time(self):
        source=s.submit('a',self.a)['task']
        self.assertRaises(ValueError,s.execute,'b','frame',dict(task=source,time=1))
        self.assertRaises(ValueError,s.execute,'a','frame',dict(task=source,time=-1))
        self.assertRaises(ValueError,s.execute,'a','frame',dict(task=source,time=True))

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
        self.assertEqual(len(rpc('tools/list')['tools']),7)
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

    def test_c03_quota_config_is_key_scoped_and_defaults_to_600(self):
        business = s.load_keys({'STATION_PERSON_alice': 'a' * 32,
                                'STATION_PERSON_bob': 'b' * 32,
                                'STATION_GROUP_team': 'c' * 32})
        alice = hashlib.sha256(('Bearer ' + 'a' * 32).encode()).hexdigest()
        bob = hashlib.sha256(('Bearer ' + 'b' * 32).encode()).hexdigest()
        team = hashlib.sha256(('Bearer ' + 'c' * 32).encode()).hexdigest()
        quotas = s.load_quotas({'STATION_QUOTA_' + s.internal_id(alice): '7',
                                'STATION_QUOTA_' + s.internal_id(team): '0'}, business)
        with patch.object(s, 'quota_limits', quotas):
            self.assertEqual(s.quota_limit(alice), 7)
            self.assertEqual(s.quota_limit(bob), 600)
            self.assertEqual(s.quota_limit(team + ':' + 'd' * 64), 0)
            self.assertEqual(s.quota_limit(team + ':' + 'e' * 64), 0)
        with self.assertRaisesRegex(RuntimeError, 'Unknown STATION_QUOTA'):
            s.load_quotas({'STATION_QUOTA_' + 'f' * 24: '3'}, business)
        with self.assertRaisesRegex(RuntimeError, 'integers'):
            s.load_quotas({'STATION_QUOTA_' + s.internal_id(alice): '-1'}, business)
        with self.assertRaisesRegex(RuntimeError, 'integers'):
            s.load_quotas({'STATION_QUOTA_' + s.internal_id(alice): '1.5'}, business)

    def test_c03_admin_quota_snapshot_reports_used_limit_and_remaining(self):
        personal = 'a' * 64
        shared = 'b' * 64
        now = time.time()
        with s.lock, s.db:
            s.db.execute('delete from tasks')
            s.db.executemany('insert into tasks values(?,?,?,?,?)', [
                ('quota-a1', personal, '{}', now - 10, 1),
                ('quota-b1', shared + ':' + '1' * 64, '{}', now - 20, 2),
                ('quota-b2', shared + ':' + '2' * 64, '{}', now - 30, 3),
                ('quota-old', personal, '{}', now - 4000, 4),
            ])
        creds = {personal: False, shared: True}
        limits = {s.internal_id(personal): 5, s.internal_id(shared): 3}
        payload = s.Handler.admin_payload.__get__(object.__new__(s.Handler), s.Handler)
        with patch.object(s, 'credentials', creds), patch.object(s, 'quota_limits', limits):
            summary = payload('summary', {})
            keys = payload('keys', {})
        by_key = summary['tasks_by_key']
        self.assertEqual(by_key[s.internal_id(personal)]['hourly_used'], 1)
        self.assertEqual(by_key[s.internal_id(personal)]['hourly_remaining'], 4)
        self.assertEqual(by_key[s.internal_id(shared)]['hourly_used'], 2)
        self.assertEqual(by_key[s.internal_id(shared)]['hourly_remaining'], 1)
        self.assertEqual(by_key[s.internal_id(shared)]['tasks'], 2)
        self.assertEqual({x['key_id']: x['hourly_task_limit'] for x in keys['keys']}, limits)

    def test_c03_personal_keys_have_independent_rolling_hour_limits(self):
        key_a, key_b = 'a' * 64, 'b' * 64
        with patch.object(s, 'quota_limits', {s.internal_id(key_a): 2, s.internal_id(key_b): 1}):
            s.submit(key_a, self.a)
            s.submit(key_a, dict(url='https://b23.tv/other-a'))
            with self.assertRaisesRegex(ValueError, 'hourly limit'):
                s.submit(key_a, dict(url='https://b23.tv/third-a'))
            s.submit(key_b, self.a)
            with self.assertRaisesRegex(ValueError, 'hourly limit'):
                s.submit(key_b, dict(url='https://b23.tv/other-b'))

    def test_c03_shared_members_share_one_credential_quota(self):
        shared = 'c' * 64
        alice, bob = shared + ':' + '1' * 64, shared + ':' + '2' * 64
        with patch.object(s, 'quota_limits', {s.internal_id(shared): 2}):
            s.submit(alice, self.a)
            s.submit(bob, dict(url='https://b23.tv/shared-b'))
            with self.assertRaisesRegex(ValueError, 'hourly limit'):
                s.submit(shared + ':' + '3' * 64, dict(url='https://b23.tv/shared-c'))

    def test_c03_unknown_dispatch_keeps_one_ticket_and_one_quota_reservation(self):
        from urllib.error import HTTPError
        key = '9' * 64
        calls = []
        def unknown(path, data=None, binary=False):
            if data is not None:
                calls.append(path)
                raise OSError('dispatch response lost')
            if path.startswith('workflows/'):
                return {'workflow_runs': []}
            raise AssertionError(path)
        with patch.object(s, 'quota_limits', {s.internal_id(key): 1}), patch.object(s, 'gh', unknown):
            first = s.submit(key, self.a)
            second = s.submit(key, self.a)
            self.assertEqual(first['status'], 'pending')
            self.assertEqual(second['task'], first['task'])
            self.assertEqual(len(calls), 1)
            with self.assertRaisesRegex(ValueError, 'hourly limit'):
                s.submit(key, dict(url='https://b23.tv/unknown-next'))
        with s.lock, s.db:
            self.assertEqual(s.db.execute('select count(*) from tasks where owner=?',
                                          (key,)).fetchone()[0], 1)

    def test_c03_explicit_upstream_rejection_releases_reserved_quota(self):
        from urllib.error import HTTPError
        key = '8' * 64
        original = s.gh
        rejected = {'done': False}
        def reject_once(path, data=None, binary=False):
            if data is not None and not rejected['done']:
                rejected['done'] = True
                raise HTTPError('https://api.github.com/dispatch', 422, 'rejected', {}, None)
            return original(path, data, binary)
        with patch.object(s, 'quota_limits', {s.internal_id(key): 1}), patch.object(s, 'gh', reject_once):
            with self.assertRaises(HTTPError):
                s.submit(key, self.a)
            accepted = s.submit(key, dict(url='https://b23.tv/after-rejection'))
            self.assertIn('task', accepted)
            with self.assertRaisesRegex(ValueError, 'hourly limit'):
                s.submit(key, dict(url='https://b23.tv/over-limit'))

    def test_c03_frame_dispatch_uses_the_same_key_quota(self):
        key = 'e' * 64
        source = s.submit(key, self.a)
        with s.lock, s.db:
            s.db.execute('update tasks set created=? where id=?',
                         (time.time() - 3601, source['task']))
        with patch.object(s, 'quota_limits', {s.internal_id(key): 1}):
            first = s.request_frame(key, dict(task=source['task'], time=10))
            self.assertIn('task', first)
            with self.assertRaisesRegex(ValueError, 'hourly limit'):
                s.request_frame(key, dict(task=source['task'], time=20))
        self.assertEqual(len(self.inputs), 2)  # source + one frame-only dispatch

    def test_c03_concurrent_distinct_submissions_cannot_overspend_key_quota(self):
        import concurrent.futures
        key = 'f' * 64
        with patch.object(s, 'quota_limits', {s.internal_id(key): 1}):
            requests = [dict(url='https://b23.tv/concurrent-a'),
                        dict(url='https://b23.tv/concurrent-b')]
            with concurrent.futures.ThreadPoolExecutor(2) as pool:
                results = list(pool.map(
                    lambda request: self._quota_attempt(key, request), requests))
        self.assertEqual(results.count('accepted'), 1)
        self.assertEqual(results.count('limited'), 1)
        self.assertEqual(len(self.inputs), 1)

    @staticmethod
    def _quota_attempt(owner, request):
        try:
            s.submit(owner, request)
            return 'accepted'
        except ValueError as exc:
            if 'hourly limit' in str(exc):
                return 'limited'
            raise

    def test_c03_duplicate_reuse_does_not_double_charge(self):
        key = 'd' * 64
        with patch.object(s, 'quota_limits', {s.internal_id(key): 1}):
            first = s.submit(key, self.a)
            duplicate = s.submit(key, self.a)
            self.assertEqual(first['task'], duplicate['task'])
            with self.assertRaisesRegex(ValueError, 'hourly limit'):
                s.submit(key, dict(url='https://b23.tv/another'))

    def test_c01_personal_and_shared_identity_boundaries(self):
        cfg = {
            'STATION_PERSON_alice': 'a' * 32,
            'STATION_GROUP_team': 'b' * 32,
            'OTHER_KEYS': 'c' * 32,
            'UNRELATED_PROVIDER_TOKEN': 'd' * 32,
        }
        loaded = s.load_keys(cfg)
        self.assertEqual(len(loaded), 2)
        with patch.object(s, 'credentials', loaded):
            personal = ('Bearer ' + 'a' * 32).encode()
            shared = ('Bearer ' + 'b' * 32).encode()
            self.assertEqual(s.identity(personal, ''), s.identity(personal, 'alice'))
            self.assertEqual(s.identity(personal, 'arbitrary-label'), s.identity(personal, ''))
            alice = s.identity(shared, 'alice')
            bob = s.identity(shared, 'bob')
            self.assertNotEqual(alice, bob)
            self.assertEqual(alice, s.identity(shared, 'alice'))
            self.assertIsNone(s.identity(shared, 'bad label!'))
            self.assertIsNone(s.identity(('Bearer ' + 'c' * 32).encode(), ''))

    def test_c01_task_ticket_is_bound_to_authenticated_owner(self):
        stamp = str(int(time.time())) + '0123456789abcdef'
        cfg = {
            'STATION_KEYS': 'a' * 32 + ',' + 'b' * 32,
            'STATION_GROUP_team': 'd' * 32,
        }
        with patch.object(s, 'credentials', s.load_keys(cfg)):
            personal = s.identity(('Bearer ' + 'a' * 32).encode(), '')
            other_personal = s.identity(('Bearer ' + 'b' * 32).encode(), '')
            shared_alice = s.identity(('Bearer ' + 'd' * 32).encode(), 'alice')
            shared_bob = s.identity(('Bearer ' + 'd' * 32).encode(), 'bob')
            tickets = {
                s.ticket(personal, 'v', stamp),
                s.ticket(other_personal, 'v', stamp),
                s.ticket(shared_alice, 'v', stamp),
                s.ticket(shared_bob, 'v', stamp),
            }
        self.assertEqual(len(tickets), 4)

    def test_c01_credential_revocation_is_applied_when_key_map_reloads(self):
        cfg = {'STATION_KEYS': 'a' * 32 + ',' + 'b' * 32}
        loaded = s.load_keys(cfg)
        auth_a = ('Bearer ' + 'a' * 32).encode()
        with patch.object(s, 'credentials', loaded):
            self.assertIsNotNone(s.identity(auth_a, ''))
        # Runtime credentials are a startup snapshot; removing a key from the
        # deployment environment takes effect after the process reloads.
        reloaded = s.load_keys({'STATION_KEYS': 'b' * 32})
        with patch.object(s, 'credentials', reloaded):
            self.assertIsNone(s.identity(auth_a, ''))

    def test_c01_admin_route_does_not_exist_yet(self):
        self.assertNotIn('admin', s.tools)
        self.assertNotIn('/v1/admin', ['/v1/' + x for x in (*s.tools, 'raw', 'whoami')])

    def test_c02_admin_credentials_are_separate_and_revocable(self):
        business = s.load_keys({'STATION_KEYS': 'a' * 32})
        with self.assertRaisesRegex(RuntimeError, 'must be separate'):
            s.load_admin_keys({'STATION_ADMIN_KEYS': 'a' * 32}, business)
        with self.assertRaisesRegex(RuntimeError, 'Invalid administrator'):
            s.load_admin_keys({'STATION_ADMIN_KEYS': 'x' * 31}, business)
        admin = s.load_admin_keys({'STATION_ADMIN_KEYS': 'z' * 40}, business)
        auth = ('Bearer ' + 'z' * 40).encode()
        with patch.object(s, 'admin_credentials', admin):
            self.assertIsNotNone(s.admin_identity(auth))
        with patch.object(s, 'admin_credentials', {}):
            self.assertIsNone(s.admin_identity(auth))

    def test_c02_admin_data_is_allowlisted_and_read_only(self):
        with s.lock, s.db:
            s.db.execute('delete from request_events')
        s.record(dict(ts=time.time(), category='business', operation='submit',
                      key_id='safe-key', task_id='safe-task', response_bytes=123,
                      url='https://private.example/secret', request_body='private',
                      authorization='Bearer ' + 'a' * 32, member='sensitive-member'))
        payload = s.Handler.admin_payload.__get__(object.__new__(s.Handler), s.Handler)
        with patch.object(s, 'credentials', {'1' * 64: False, '2' * 64: True}):
            events = payload('events', {'limit': ['10']})
            summary = payload('summary', {})
            keys = payload('keys', {})
        rendered = json.dumps([events, summary, keys])
        for secret in ('private.example', 'private', 'Bearer ', 'sensitive-member'):
            self.assertNotIn(secret, rendered)
        self.assertEqual(events['events'][0]['operation'], 'submit')
        self.assertEqual(events['events'][0]['key_id'], 'safe-key')
        self.assertEqual(summary['coverage']['event_count'], 1)
        self.assertEqual(summary['task_count'], 0)
        self.assertEqual(len(keys['keys']), 2)
        self.assertTrue(all('key_id' in row and 'mode' in row and row['hourly_task_limit'] == 600
                            for row in keys['keys']))
        self.assertTrue(all(item['hourly_limit'] == 600 and item['hourly_remaining'] == 600
                            and item['hourly_used'] == 0
                            for item in summary['tasks_by_key'].values()))

    def test_c04_request_event_identity_is_idempotent_and_secret_safe(self):
        event = dict(event_id='fixed-event-id', ts=time.time(), protocol='mcp',
                     operation='tools/call', category='business', key_id='stable-key-id',
                     response_bytes=123, artifact_zip_download_bytes=456)
        before = s.db.execute('select count(*) from request_events').fetchone()[0]
        s.record(event)
        s.record(event)
        after = s.db.execute('select count(*) from request_events').fetchone()[0]
        self.assertEqual(after - before, 1)
        row = s.db.execute('select event_id,payload from request_events where event_id=?',
                           ('fixed-event-id',)).fetchone()
        self.assertEqual(row[0], 'fixed-event-id')
        self.assertEqual(json.loads(row[1])['artifact_zip_download_bytes'], 456)

    def test_c04_file_sqlite_survives_close_and_reopen(self):
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, 'station.sqlite')
            first = sqlite3.connect(path)
            first.execute('create table tasks(id text primary key, owner text, spec text, created real, run integer)')
            first.execute('create table request_events(id integer primary key, ts real, payload text, event_id text)')
            first.execute('create unique index request_events_event_id on request_events(event_id) where event_id is not null')
            first.execute('create table ledger_meta(key text primary key, value text not null)')
            first.execute("insert into ledger_meta values('ledger_id','stable-ledger')")
            first.execute("insert into ledger_meta values('schema_version','2')")
            first.execute("insert into ledger_meta values('coverage_start','123.0')")
            first.execute("insert into ledger_meta values('coverage_reason','test')")
            first.execute("insert into request_events(event_id,ts,payload) values('event-1',123,'{}')")
            first.commit()
            first.close()
            reopened = sqlite3.connect(path)
            self.assertEqual(reopened.execute("select value from ledger_meta where key='ledger_id'").fetchone()[0], 'stable-ledger')
            self.assertEqual(reopened.execute('select count(*) from request_events').fetchone()[0], 1)
            reopened.close()

    def test_c04_backup_verify_restore_round_trip_and_no_overwrite(self):
        import tempfile
        import ledger_backup
        with tempfile.TemporaryDirectory() as folder:
            source = os.path.join(folder, 'source.sqlite')
            backup = os.path.join(folder, 'backup.sqlite')
            restored = os.path.join(folder, 'restored.sqlite')
            con = sqlite3.connect(source)
            con.execute('create table tasks(id text primary key, owner text, spec text, created real, run integer)')
            con.execute('create table request_events(id integer primary key, ts real, payload text, event_id text)')
            con.execute('create table ledger_meta(key text primary key, value text not null)')
            con.executemany('insert into ledger_meta values(?,?)', [('ledger_id','ledger-x'),('schema_version','2')])
            con.execute("insert into request_events(ts,payload,event_id) values(1,'{}','event-x')")
            con.commit()
            con.close()
            self.assertEqual(ledger_backup.backup(source, backup)['event_count'], 1)
            self.assertEqual(ledger_backup.verify(backup)['ledger_id'], 'ledger-x')
            self.assertEqual(ledger_backup.restore(backup, restored)['event_count'], 1)
            with self.assertRaises(FileExistsError):
                ledger_backup.restore(backup, restored)

    def test_c02_admin_http_access_matrix_and_management_accounting(self):
        import threading
        from urllib import request as http, error as http_error
        host = s.ThreadingHTTPServer(('127.0.0.1', 0), s.Handler)
        threading.Thread(target=host.serve_forever, daemon=True).start()
        self.addCleanup(host.server_close)
        self.addCleanup(host.shutdown)
        def get(key=None, endpoint='/_admin/v1/summary', member=None):
            headers = {}
            if key is not None:
                headers['Authorization'] = 'Bearer ' + key
            if member is not None:
                headers['X-Station-User'] = member
            req = http.Request('http://127.0.0.1:%d%s' % (host.server_port, endpoint), headers=headers)
            try:
                with http.urlopen(req) as response:
                    return response.status, json.loads(response.read())
            except http_error.HTTPError as exc:
                return exc.code, exc.read()
        cfg = {'STATION_KEYS': 'a' * 32, 'STATION_GROUP_team': 'b' * 32}
        with patch.object(s, 'credentials', s.load_keys(cfg)), patch.object(
                s, 'admin_credentials', s.load_admin_keys({'STATION_ADMIN_KEYS': 'z' * 40}, s.load_keys(cfg))):
            for key, member, expected in [
                    (None, None, 401), ('x' * 40, None, 401),
                    ('a' * 32, None, 403), ('b' * 32, 'alice', 403),
                    ('b' * 32, 'forged-admin', 403)]:
                status, _ = get(key, member=member)
                self.assertEqual(status, expected)
            status, summary = get('z' * 40)
            self.assertEqual(status, 200)
            self.assertEqual(summary['schema'], 1)
            status, keys = get('z' * 40, '/_admin/v1/keys')
            self.assertEqual(status, 200)
            self.assertEqual(len(keys['keys']), 2)
            status, _ = get('z' * 40, '/_admin/v1/events?limit=0')
            self.assertEqual(status, 400)
            status, _ = get('z' * 40, '/_admin/v1/unknown')
            self.assertEqual(status, 404)
            status, _ = get('z' * 40, member='admin')
            self.assertEqual(status, 401)
            with patch.object(s, 'admin_credentials', {}):
                status, _ = get('z' * 40)
                self.assertEqual(status, 401)
            status, health = get('z' * 40, '/health')
            self.assertEqual(status, 200)
            self.assertEqual(health, {'ok': True})
            req = http.Request(
                'http://127.0.0.1:%d/v1/submit' % host.server_port,
                data=json.dumps(self.a).encode(),
                headers={'Authorization': 'Bearer ' + 'a' * 32,
                         'Content-Type': 'application/json'},
                method='POST')
            with http.urlopen(req) as response:
                self.assertEqual(response.status, 200)
            admin_post = http.Request(
                'http://127.0.0.1:%d/_admin/v1/summary' % host.server_port,
                data=b'{}', headers={'Authorization': 'Bearer ' + 'z' * 40},
                method='POST')
            with self.assertRaises(http_error.HTTPError) as exc:
                http.urlopen(admin_post)
            self.assertEqual(exc.exception.code, 405)
            with s.lock, s.db:
                recorded = [json.loads(row[0]) for row in s.db.execute(
                    'select payload from request_events order by id')]
            admin = [x for x in recorded if x.get('operation') == 'admin_summary']
            health_events = [x for x in recorded if x.get('operation') == 'health']
            business = [x for x in recorded if x.get('operation') == 'submit']
            self.assertTrue(any(x['category'] == 'management' for x in admin))
            self.assertTrue(any(x['category'] == 'admin_denied' for x in admin))
            self.assertTrue(health_events and health_events[-1]['category'] == 'health')
            self.assertTrue(business and business[-1]['category'] == 'business')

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

    def test_terminal_state_and_immediate_retry(self):
        original=s.gh
        for status in ('failure','cancelled','timed_out','artifact_missing','artifact_expired'):
            def upstream(path,data=None,binary=False):
                result=original(path,data,binary)
                if path.endswith('/artifacts'):
                    return dict(artifacts=[dict(name='review',id=1,expired=True)]
                                if status=='artifact_expired' else [])
                if path.startswith('runs/') and not status.startswith('artifact_'):
                    result['conclusion']=status
                return result
            with self.subTest(status=status),patch.object(s,'gh',upstream):
                task=s.submit(status,self.a)['task']
                for op in ('overview','list','read'):
                    self.assertEqual(s.execute(status,op,dict(task=task))['status'],status)
                retry=s.submit(status,self.a)
                self.assertNotEqual(retry['task'],task)
                self.assertEqual(retry['status'],'pending')

    def test_concurrent_retry_reserves_once(self):
        import threading, concurrent.futures
        failed=s.submit('a',self.a)['task']
        original=s.gh
        sync=threading.Barrier(2,timeout=5)
        def fake(path,data=None,binary=False):
            if path=='runs/1':
                sync.wait()
                return dict(display_title=failed,head_branch='main',status='completed',conclusion='failure')
            return original(path,data,binary)
        with patch.object(s,'gh',fake),concurrent.futures.ThreadPoolExecutor(2) as pool:
            ids=list(pool.map(lambda _:s.submit('a',self.a)['task'],range(2)))
        self.assertEqual(ids[0],ids[1])
        self.assertNotEqual(ids[0],failed)
        self.assertEqual(len(self.inputs),2)

    def test_real_http_overload_headers(self):
        from http.client import HTTPResponse
        with s.BoundedThreadingHTTPServer(('127.0.0.1',0),s.Handler,1) as host:
            host._request_slots.acquire()
            client,peer=socket.socketpair()
            with client,patch.object(s,'record') as seen:
                host.process_request(peer,('local',0))
                with HTTPResponse(client) as response:
                    response.begin()
                    self.assertEqual(response.status,503)
                    self.assertEqual(response.getheader('Retry-After'),'3')
                    self.assertEqual(response.getheader('Connection'),'close')
                    self.assertEqual(response.getheader('Content-Length'),'0')
                    self.assertEqual(response.read(),b'')
                seen.assert_called_once()
                self.assertEqual(seen.call_args.args[0]['category'],'connection_rejected')

    def test_catalog_limits_after_mime_and_time(self):
        tid=s.submit('a',self.a)['task']
        with patch.object(s,'MAX_CATALOG_FILES',1):
            for opts in [dict(type='application/json'),dict(start=2,end=4)]:
                self.assertEqual(len(s.execute('a','list',dict(task=tid,**opts))['files']),1)
            self.assertRaisesRegex(ValueError,'too many files',s.execute,'a','list',dict(task=tid))

    def test_unicode_continuation_and_rest_bytes(self):
        tid=s.submit('a',self.a)['task']
        original=s.gh
        content=('跨块测试🍉'*6).encode()
        def upstream(path,data=None,binary=False):
            if not binary:
                return original(path,data)
            buf=io.BytesIO()
            with zipfile.ZipFile(buf,'w') as z:
                z.writestr('example.txt',content)
            return buf
        with patch.object(s,'gh',upstream),patch.object(s,'MAX_READ_BYTES',7):
            args=dict(task=tid,file='example.txt',offset=0)
            self.assertEqual(s.execute('a','read',args)['next'],7)
            parts=[]
            while args['offset'] is not None:
                result=s.rpc('a',dict(jsonrpc='2.0',id=1,method='tools/call',
                                     params=dict(name='read',arguments=args)))['result']
                item=json.loads(result['content'][0]['text'])
                parts.append(item['text'])
                self.assertTrue(item['next'] is None or item['next']>args['offset'])
                args['offset']=item['next']
            self.assertEqual(''.join(parts),content.decode())

    def test_request_accounting_on_loopback(self):
        from http.client import HTTPConnection
        import threading
        with s.lock,s.db:
            s.db.execute('delete from request_events')
        with s.BoundedThreadingHTTPServer(('127.0.0.1',0),s.Handler) as host:
            threading.Thread(target=host.serve_forever,daemon=True).start()
            def call(path,body=None,key='a'*32):
                conn=HTTPConnection(*host.server_address,timeout=4)
                headers={'Authorization':'Bearer '+key,'X-Station-User':'private-label'}
                conn.request('GET' if body is None else 'POST',path,json.dumps(body) if body is not None else None,headers)
                response=conn.getresponse()
                data=response.read()
                conn.close()
                return data
            try:
                call('/health')
                call('/v1/submit',self.a,'invalid')
                call('/v1/whoami',{})
                call('/mcp',dict(jsonrpc='2.0',method='initialize',id=1))
                tid=json.loads(call('/v1/submit',self.a))['task']
                call('/v1/submit',self.a)
                for _ in range(3):
                    call('/v1/status',dict(task=tid))
                call('/v1/raw',dict(task=tid,file='frames/4.jpg'))
                call('/mcp',dict(jsonrpc='2.0',method='tools/call',id=2,
                     params=dict(name='read',arguments=dict(task=tid,file='missing.txt'))))
                call('/v1/status',dict(task=tid),'b'*32)
            finally:
                host.shutdown()
        with s.lock:
            rows=[json.loads(x[0]) for x in s.db.execute('select payload from request_events')]
        self.assertEqual(len(rows),12)
        self.assertCountEqual([r['category'] for r in rows],
            ['health','denied','management','control']+['poll']*4+['business']*4)
        self.assertCountEqual([r['submission'] for r in rows if 'submission' in r],['new','reuse'])
        self.assertEqual(len(self.inputs),1)
        self.assertEqual({r['run'] for r in rows if r.get('run')},{1})
        self.assertEqual({r['task_id'] for r in rows if 'task_id' in r},{s.internal_id(tid)})
        self.assertEqual(len({r['key_id'] for r in rows if 'key_id' in r}),2)
        self.assertEqual([r['response_bytes'] for r in rows if r['operation']=='raw'],[5])
        self.assertEqual([r['http_status'] for r in rows if r.get('mcp_result')=='tool_error'],[200])
        for secret in ('a'*32,tid,self.a['url'],'private-label','missing.txt','Bearer'):
            self.assertNotIn(secret,json.dumps(rows))

    def test_uncertain_dispatch_late_link(self):
        original=s.gh
        def uncertain(path,data=None,binary=False):
            if data:
                original(path,data)
                raise TimeoutError
            return original(path,data,binary)
        first={}
        token=s._usage.set(first)
        try:
            with patch.object(s,'gh',uncertain):
                task=s.submit('a',self.a)['task']
            later={}
            s._usage.set(later)
            s.execute('a','status',dict(task=task))
        finally:
            s._usage.reset(token)
        self.assertEqual(first['dispatch'],'unconfirmed')
        self.assertIsNone(first['run'])
        self.assertEqual(first['task_id'],later['task_id'])
        self.assertEqual(later['run'],1)
        self.assertNotIn('submission',later)

    def test_unavailable_upstream_does_not_resubmit(self):
        task=s.submit('a',self.a)['task']
        with patch.object(s,'gh',side_effect=TimeoutError):
            self.assertRaises(TimeoutError,s.submit,'a',self.a)
        self.assertEqual(s.submit('a',self.a)['task'],task)
        self.assertEqual(len(self.inputs),1)

    def test_partial_artifact_preserves_failure_and_can_be_read(self):
        task=s.submit('a',self.a)['task']
        original=s.gh
        def fake(path,data=None,binary=False):
            result=original(path,data,binary)
            if path.endswith('/artifacts'):
                result['artifacts']=result['artifacts'][1:]
            elif path=='runs/1':
                result['conclusion']='failure'
            return result
        with patch.object(s,'gh',fake):
            state=s.execute('a','overview',dict(task=task))
            self.assertEqual(state['status'],'failure')
            self.assertEqual(state['artifact_state'],'missing')
            self.assertTrue(s.execute('a','list',dict(task=task,artifact='fetched-video'))['files'])

    def test_d01_statistics_coverage(self):
        import admin_panel
        now=time.time()
        db=sqlite3.connect(':memory:')
        db.execute('create table request_events(ts real,payload text)')
        for event in [dict(category='business',key_id='a',submission='new',response_bytes=10),dict(category='poll',key_id='a',response_bytes=5),dict(category='management',key_id='a'),dict(category='business',key_id='b',artifact_zip_download_bytes=20)]:
            db.execute('insert into request_events values(?,?)',(now-5,json.dumps(event)))
        coverage=dict(coverage_start=now-100,retention_days=90,write_failures_since_start=0)
        result=admin_panel.statistics(db,now-60,now,coverage,now)
        self.assertTrue(result['complete'])
        self.assertEqual(result['totals'],dict(requests=3,new_tasks=1,response_bytes=15,artifact_zip_download_bytes=20))
        self.assertEqual(result['by_key']['a']['requests'],2)
        self.assertFalse(admin_panel.statistics(db,now-200,now,coverage,now)['complete'])
        self.assertIsNone(admin_panel.statistics(db,now-200,now-150,coverage,now)['totals'])
        with self.assertRaises(ValueError):
            admin_panel.statistics(db,now,now-1,coverage,now)
        db.close()

    def test_d01_shell_and_admin_statistics(self):
        from http.client import HTTPConnection
        import threading
        admin='z'*32
        with patch.object(s,'admin_credentials',s.load_admin_keys({'STATION_ADMIN_KEYS':admin},s.credentials)):
            with s.BoundedThreadingHTTPServer(('127.0.0.1',0),s.Handler) as host:
                threading.Thread(target=host.serve_forever,daemon=True).start()
                def call(path,key=None):
                    conn=HTTPConnection(*host.server_address,timeout=4)
                    conn.request('GET',path,headers={'Authorization':'Bearer '+key} if key else {})
                    response=conn.getresponse()
                    status,body,headers=response.status,response.read(),dict(response.getheaders())
                    conn.close()
                    return status,body,headers
                try:
                    status,body,headers=call('/admin')
                    self.assertEqual(status,200)
                    self.assertIn(b'/ _admin'.replace(b' ',b''),body)
                    self.assertEqual(headers['Cache-Control'],'no-store')
                    self.assertEqual(call('/_admin/v1/statistics')[0],401)
                    self.assertEqual(call('/_admin/v1/statistics','a'*32)[0],403)
                    self.assertEqual(call('/_admin/v1/statistics',admin)[0],200)
                    self.assertEqual(call('/_admin/v1/statistics?start=nan',admin)[0],400)
                    self.assertEqual(len(self.inputs),0)
                finally:
                    host.shutdown()

    def test_d02_hourly_buckets_and_period_totals(self):
        import admin_panel
        now=1800000000.0
        db=sqlite3.connect(':memory:')
        db.execute('create table request_events(ts real,payload text)')
        events=[
            (now-7200,dict(category='business',key_id='a',submission='new',response_bytes=100)),
            (now-3600,dict(category='poll',key_id='a',response_bytes=20)),
            (now-1800,dict(category='health',key_id='a',response_bytes=500)),
            (now-900,dict(category='business',key_id='b',artifact_zip_download_bytes=40)),
        ]
        db.executemany('insert into request_events(ts,payload) values(?,?)',[(ts,json.dumps(e)) for ts,e in events])
        coverage=dict(coverage_start=now-86400,retention_days=90,write_failures_since_start=0)
        out=admin_panel.statistics(db,now-86400,now,coverage,now)
        self.assertEqual(out['schema'],2)
        self.assertEqual(out['totals']['requests'],3)
        self.assertEqual(out['totals']['new_tasks'],1)
        self.assertEqual(out['totals']['response_bytes'],120)
        self.assertEqual(out['totals']['artifact_zip_download_bytes'],40)
        self.assertEqual(sum(x['requests'] for x in out['buckets']),3)
        self.assertEqual(sum(x['new_tasks'] for x in out['buckets']),1)
        self.assertEqual(out['by_key']['a']['requests'],2)
        db.close()

    def test_d02_dashboard_is_responsive_and_manual_refresh_only(self):
        import admin_panel
        self.assertIn('name="viewport"',admin_panel.HTML)
        self.assertIn('最近 24 小时',admin_panel.HTML)
        self.assertIn('最近 7 天',admin_panel.HTML)
        self.assertIn('aria-label="每小时业务请求趋势"',admin_panel.HTML)
        self.assertIn("onchange=()=>{if(credential)load();}",admin_panel.HTML)
        self.assertNotIn('setInterval(',admin_panel.HTML)
        self.assertNotIn('localStorage',admin_panel.HTML)
        self.assertNotIn('sessionStorage',admin_panel.HTML)
        self.assertIn('/_admin/v1/summary',admin_panel.HTML)
        self.assertIn('/_admin/v1/statistics',admin_panel.HTML)

    def test_d03_records_redaction_and_observed_state(self):
        import admin_panel
        now=time.time()
        db=sqlite3.connect(':memory:')
        db.execute('create table tasks(id text,owner text,spec text,created real,run integer)')
        db.execute('create table request_events(id integer primary key,ts real,payload text)')
        db.execute('insert into tasks values(?,?,?,?,?)',('secret-ticket','secret-owner',json.dumps(dict(url='private-url',level='L3',start=5,seconds=10)),now-20,123))
        ident=s.internal_id('secret-ticket')
        for status,artifact in [('success','available'),('artifact_expired','expired')]:
            db.execute('insert into request_events(ts,payload) values(?,?)',(now-10,json.dumps(dict(category='poll',task_id=ident,task_status=status,artifact_state=artifact,workflow_conclusion='success',elapsed_ms=10,private='private-url'))))
        out=admin_panel.records(db,{'task_id':[ident]},s.internal_id,now)
        row=out['records'][0]
        self.assertEqual((row['status'],row['artifact_state'],row['workflow_conclusion']),('artifact_expired','expired','success'))
        self.assertEqual(row['request_elapsed_ms'],20)
        self.assertEqual(len(row['events']),2)
        for secret in ('secret-ticket','secret-owner','private-url'):
            self.assertNotIn(secret,json.dumps(out))
        self.assertFalse(out['live_status_checked'])
        self.assertEqual(admin_panel.records(db,{'kind':['article']},s.internal_id,now)['records'],[])
        db.close()

    def test_d03_records_http_authorization(self):
        from http.client import HTTPConnection
        import threading
        admin='z'*32
        with patch.object(s,'admin_credentials',s.load_admin_keys({'STATION_ADMIN_KEYS':admin},s.credentials)):
            with s.BoundedThreadingHTTPServer(('127.0.0.1',0),s.Handler) as host:
                threading.Thread(target=host.serve_forever,daemon=True).start()
                def call(path,key=None):
                    conn=HTTPConnection(*host.server_address,timeout=4)
                    conn.request('GET',path,headers={'Authorization':'Bearer '+key} if key else {})
                    r=conn.getresponse()
                    result=(r.status,r.read())
                    conn.close()
                    return result
                try:
                    self.assertEqual(call('/_admin/v1/records')[0],401)
                    self.assertEqual(call('/_admin/v1/records','a'*32)[0],403)
                    self.assertEqual(call('/_admin/v1/records',admin)[0],200)
                    self.assertEqual(call('/_admin/v1/records?limit=101',admin)[0],400)
                    self.assertEqual(len(self.inputs),0)
                finally:
                    host.shutdown()

    def test_d04_key_usage_periods_and_quota(self):
        import admin_panel
        now=1800000000.0
        day=int(now//86400)*86400
        db=sqlite3.connect(':memory:')
        db.execute('create table tasks(owner text,created real)')
        db.execute('create table request_events(ts real,payload text)')
        db.executemany('insert into tasks values(?,?)',[('a:one',now-10),('a:two',now-20),('b',now-4000)])
        events=[(now-10,dict(key_id='a',category='business',protocol='http',submission='new',dispatch='accepted',response_bytes=100)),(now-20,dict(key_id='a',category='poll',protocol='mcp',response_bytes=10)),(now-30,dict(key_id='b',category='business',protocol='mcp',dispatch='unknown')),(day-1,dict(key_id='b',category='business',protocol='http')),(now-5,dict(key_id='a',category='management',protocol='http'))]
        db.executemany('insert into request_events values(?,?)',[(ts,json.dumps(e)) for ts,e in events])
        configured={'a':dict(mode='shared',limit=3),'b':dict(mode='personal',limit=8)}
        def query(period,coverage=day-86400):
            return admin_panel.key_usage(db,{'period':[period]},configured,{'a':'group'},lambda x:x,now,coverage,90,0)
        a,b=query('today')['rows']
        self.assertEqual((a['http_requests'],a['mcp_requests'],a['new_tasks'],a['accepted_dispatches'],a['response_bytes']), (1,1,1,1,110))
        self.assertEqual((a['hourly_used'],a['hourly_remaining'],b['hourly_used']), (2,1,0))
        self.assertEqual(b['uncertain_dispatches'],1)
        self.assertEqual(query('yesterday')['rows'][1]['http_requests'],1)
        self.assertIsNone(query('30d')['rows'][1]['accepted_dispatches'])
        self.assertEqual(query('7d')['rows'][0]['alias'],'group')
        self.assertEqual(query('month')['period'],'month')
        db.close()

    def test_d04_usage_http_authorization(self):
        from http.client import HTTPConnection
        import threading
        admin='z'*32
        with patch.object(s,'admin_credentials',s.load_admin_keys({'STATION_ADMIN_KEYS':admin},s.credentials)):
            with s.BoundedThreadingHTTPServer(('127.0.0.1',0),s.Handler) as host:
                threading.Thread(target=host.serve_forever,daemon=True).start()
                def call(path,key=None):
                    conn=HTTPConnection(*host.server_address,timeout=4)
                    conn.request('GET',path,headers={'Authorization':'Bearer '+key} if key else {})
                    r=conn.getresponse()
                    result=(r.status,r.read())
                    conn.close()
                    return result
                try:
                    self.assertEqual(call('/_admin/v1/usage')[0],401)
                    self.assertEqual(call('/_admin/v1/usage','a'*32)[0],403)
                    status,body=call('/_admin/v1/usage',admin)
                    self.assertEqual(status,200)
                    self.assertTrue(json.loads(body)['rows'])
                    self.assertNotIn('a'*32,body.decode())
                    self.assertEqual(call('/_admin/v1/usage?period=bad',admin)[0],400)
                    self.assertEqual(len(self.inputs),0)
                finally:
                    host.shutdown()


    def test_d05_admin_material_reads_existing_artifact_under_admin_cache_scope(self):
        owner=next(iter(s.credentials))
        tid='fixture-material-task'
        s.db.execute('insert into tasks values(?,?,?,?,?)',
                     (tid,owner,json.dumps({'url':'https://example.org','level':'L1'}),time.time()-10,123))
        raw=io.BytesIO()
        with zipfile.ZipFile(raw,'w') as z:
            z.writestr('overview.json',json.dumps({'title':'fixture'}))
            z.writestr('subtitles/subtitle-zh.json',json.dumps({'body':[{'from':1,'to':2,'content':'测试字幕'}]}))
        payload=raw.getvalue()
        def fake(path,data=None,binary=False):
            if path=='runs/123':
                return dict(display_title=tid,head_branch='main',path='.github/workflows/video-fetcher.yml',
                            status='completed',conclusion='success')
            if path=='runs/123/artifacts':
                return dict(artifacts=[dict(name='review',id=987,expired=False)])
            if path=='artifacts/987/zip' and binary:
                return io.BytesIO(payload)
            raise AssertionError(path)
        with patch.object(s,'gh',fake):
            handler=s.Handler.__new__(s.Handler)
            out=handler.admin_material({'task_id':[s.internal_id(tid)],'action':['list']},'admin-fixture')
            self.assertEqual(out['status'],'success')
            self.assertEqual(out['source'],'existing_artifact')
            self.assertIn('overview.json',[x['file'] for x in out['files']])
            self.assertIn(('admin:admin-fixture','123','987'),s._artifact_cache)
            self.assertNotIn((owner,'123','987'),s._artifact_cache)

    def test_d05_material_page_is_memory_only_and_explicit_frame_only(self):
        import material_panel
        self.assertIn('name="viewport"',material_panel.HTML)
        self.assertIn('显式获取高清帧',material_panel.HTML)
        self.assertIn("action:'frame'",material_panel.HTML)
        self.assertNotIn('localStorage',material_panel.HTML)
        self.assertNotIn('sessionStorage',material_panel.HTML)


    def test_d05_subtitle_timeline_fallback_without_enhanced_index(self):
        owner=next(iter(s.credentials));tid='fixture-srt-task'
        s.db.execute('insert into tasks values(?,?,?,?,?)',
                     (tid,owner,json.dumps({'url':'https://example.org','level':'L2'}),time.time()-10,123))
        payload=io.BytesIO()
        with zipfile.ZipFile(payload,'w') as z:
            z.writestr('subtitles/subtitle-ai-zh.srt', '\n'.join([
                '1','00:00:01,000 --> 00:00:02,500','按字幕定位时间','',
                '2','00:00:03,000 --> 00:00:04,000','第二句','']))
        raw=payload.getvalue()
        def fake(path,data=None,binary=False):
            if path=='runs/123':
                return dict(display_title=tid,head_branch='main',path='.github/workflows/video-fetcher.yml',
                            status='completed',conclusion='success')
            if path=='runs/123/artifacts':
                return dict(artifacts=[dict(name='review',id=988,expired=False)])
            if path=='artifacts/988/zip' and binary:return io.BytesIO(raw)
            raise AssertionError(path)
        with patch.object(s,'gh',fake):
            handler=s.Handler.__new__(s.Handler)
            out=handler.admin_material({'task_id':[s.internal_id(tid)],'action':['list']},'admin-srt')
            self.assertEqual(out['timeline']['mode'],'subtitle')
            self.assertEqual(out['timeline']['cues'][0]['text'],'按字幕定位时间')
            filtered=handler.admin_material({'task_id':[s.internal_id(tid)],'action':['list'],'start':['2'],'end':['3']},'admin-srt')
            self.assertEqual(len(filtered['timeline']['cues']),1)
            self.assertEqual(filtered['timeline']['cues'][0]['start'],1.0)

    def test_d05_business_record_links_to_material_reader(self):
        import admin_panel
        self.assertIn("'/admin/materials?task_id='",admin_panel.HTML)


    def test_d06_resource_snapshot_reports_measured_and_unavailable_sources(self):
        from unittest.mock import patch
        now=time.time()
        calls=[]
        def fake(path,data=None,binary=False):
            calls.append(path)
            if path=='runs?per_page=100':
                return {'total_count':2,'workflow_runs':[
                    {'name':'Video Fetcher','status':'completed','conclusion':'success',
                     'run_started_at':'2026-12-31T00:00:00Z','completed_at':'2026-12-31T00:02:00Z',
                     'updated_at':'2026-12-31T00:02:00Z'},
                    {'name':'Gateway Unit','status':'in_progress','conclusion':None,
                     'run_started_at':'2026-12-31T00:03:00Z','completed_at':None,
                     'updated_at':'2026-12-31T00:03:00Z'}]}
            if path=='artifacts?per_page=100&page=1':
                return {'total_count':2,'artifacts':[
                    {'name':'review','expired':False,'size_in_bytes':1024,'created_at':'2026-12-31T00:00:00Z'},
                    {'name':'old','expired':True,'size_in_bytes':2048,'created_at':'2026-12-30T00:00:00Z'}]}
            raise AssertionError(path)
        with patch.object(s,'gh',fake),patch.dict(os.environ,{},clear=False):
            handler=s.Handler.__new__(s.Handler)
            out=handler.admin_payload('resources',{},'admin-test')
        self.assertTrue(out['github_actions']['available'])
        self.assertEqual(out['github_actions']['completed_duration_seconds'],120)
        self.assertEqual(out['github_actions']['statuses']['in_progress'],1)
        self.assertEqual(out['github_artifacts']['valid_bytes'],1024)
        self.assertEqual(out['github_artifacts']['expired_bytes'],2048)
        self.assertTrue(out['github_artifacts']['inventory_complete'])
        self.assertFalse(out['render']['usage_metrics_available'])
        self.assertIn('cache_directory_bytes',out['local_storage'])
        self.assertIn('rss_bytes',out['process'])
        self.assertNotIn('admin-test',json.dumps(out))
        self.assertEqual(calls,['runs?per_page=100','artifacts?per_page=100&page=1'])

    def test_d06_resource_endpoint_requires_admin_identity(self):
        from http.client import HTTPConnection
        import threading
        admin='z'*32
        with patch.object(s,'admin_credentials',s.load_admin_keys({'STATION_ADMIN_KEYS':admin},s.credentials)),patch.object(s,'gh',lambda path,data=None,binary=False:{'workflow_runs':[],'total_count':0,'artifacts':[]}):
            with s.BoundedThreadingHTTPServer(('127.0.0.1',0),s.Handler) as host:
                threading.Thread(target=host.serve_forever,daemon=True).start()
                def call(key=None):
                    conn=HTTPConnection(*host.server_address,timeout=8)
                    conn.request('GET','/_admin/v1/resources',headers={'Authorization':'Bearer '+key} if key else {})
                    r=conn.getresponse(); result=(r.status,r.read());conn.close();return result
                try:
                    self.assertEqual(call()[0],401)
                    self.assertEqual(call('a'*32)[0],403)
                    status,body=call(admin)
                    self.assertEqual(status,200)
                    self.assertIn(b'github_actions',body)
                    self.assertEqual(len(self.inputs),0)
                finally:
                    host.shutdown()
