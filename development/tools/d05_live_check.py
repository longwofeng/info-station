import json,os,secrets,threading,time,urllib.parse,urllib.request
from pathlib import Path
os.environ.update(STATION_KEYS=secrets.token_hex(32),STATION_ADMIN_KEYS=secrets.token_hex(32))
import server as s

SOURCE_RUN=52752725932
SOURCE_TITLE='station-v-17986347105533444586f4f59b-da351381e6f0ef4b3fe23da94b7e355e'
BASE='http://127.0.0.1:8765'
evidence={'source_run':SOURCE_RUN,'source_task':s.internal_id(SOURCE_TITLE),'checks':[]}
owner=next(iter(s.credentials));admin_key=os.environ['STATION_ADMIN_KEYS']
admin_id=s.admin_identity(('Bearer '+admin_key).encode())
assert admin_id
source=s.gh('runs/'+str(SOURCE_RUN))
assert source['display_title']==SOURCE_TITLE and source['head_branch']=='main'
assert source['path']=='.github/workflows/video-fetcher.yml'
with s.lock,s.db:
    s.db.execute('delete from tasks')
    s.db.execute('delete from request_events')
    s.db.execute('insert into tasks values(?,?,?,?,?)',
                 (SOURCE_TITLE,owner,json.dumps({'url':'https://www.bilibili.com/video/BV1fxni6XEwD','level':'L2','dispatch_ref':'main'}),time.time()-60,SOURCE_RUN))
with s.BoundedThreadingHTTPServer(('127.0.0.1',8765),s.Handler) as host:
    threading.Thread(target=host.serve_forever,daemon=True).start()
    def get(path):
        req=urllib.request.Request(BASE+path,headers={'Authorization':'Bearer '+admin_key})
        with urllib.request.urlopen(req,timeout=180) as response:
            return json.loads(response.read())
    task_id=s.internal_id(SOURCE_TITLE)
    q=urllib.parse.urlencode({'task_id':task_id,'action':'list'})
    listing=get('/_admin/v1/material?'+q)
    assert listing['status']=='success' and listing['artifact_state']=='available'
    assert listing['source']=='existing_artifact'
    files=listing['files']
    assert any(x['file'].endswith('.srt') for x in files)
    assert any(x['file'].lower().endswith(('.jpg','.jpeg','.png')) for x in files)
    evidence['source_files']=len(files)
    evidence['checks'].append('real_existing_review_artifact_list_PASS')
    subtitle=next(x for x in files if x['file'].endswith('.srt'))
    readq=urllib.parse.urlencode({'task_id':task_id,'action':'read','file':subtitle['file']})
    read=get('/_admin/v1/material?'+readq)
    assert ' --> ' in read['text']
    image_file=next(x for x in files if x['mime'].startswith('image/'))
    previewq=urllib.parse.urlencode({'task_id':task_id,'action':'preview','file':image_file['file']})
    preview=get('/_admin/v1/material?'+previewq)
    import base64
    original=base64.b64decode(preview['original_data'])
    assert len(original)>0 and preview['width']>0 and preview['height']>0
    evidence['checks']+=['real_subtitle_read_PASS','real_image_preview_and_original_bytes_PASS']
    if listing.get('timeline',{}).get('mode')=='subtitle':
        cues=listing['timeline']['cues']
        assert cues
        evidence['subtitle_cues']=len(cues)
        evidence['checks'].append('real_subtitle_time_index_PASS')
    frameq=urllib.parse.urlencode({'task_id':task_id,'action':'frame','time':'83.42'})
    frame=get('/_admin/v1/material?'+frameq)
    frame_task=frame.get('task_id')
    assert frame_task and frame.get('status') in ('pending','in_progress','success')
    evidence['frame_task']=frame_task
    deadline=time.monotonic()+720
    frame_listing=None
    while time.monotonic()<deadline:
        q=urllib.parse.urlencode({'task_id':frame_task,'action':'list'})
        frame_listing=get('/_admin/v1/material?'+q)
        if frame_listing.get('artifact_state')=='available' and any(x['file']=='frames/frame.json' for x in frame_listing.get('files',[])):
            break
        if frame_listing.get('status') in ('failure','cancelled','artifact_missing','artifact_expired','dispatch_unknown'):
            raise RuntimeError('frame task ended without usable artifact: '+json.dumps(frame_listing,ensure_ascii=False))
        time.sleep(5)
    assert frame_listing and frame_listing.get('artifact_state')=='available'
    metaq=urllib.parse.urlencode({'task_id':frame_task,'action':'read','file':'frames/frame.json'})
    meta=json.loads(get('/_admin/v1/material?'+metaq)['text'])
    assert meta.get('status')!='error'
    assert abs(float(meta['requested_time'])-83.42)<0.001
    assert abs(float(meta['actual_time'])-83.433312)<0.05
    assert (meta['width'],meta['height'])==(852,480)
    imageq=urllib.parse.urlencode({'task_id':frame_task,'action':'preview','file':'frames/frame.png'})
    frame_image=get('/_admin/v1/material?'+imageq)
    raw_frame=base64.b64decode(frame_image['original_data'])
    assert raw_frame.startswith(b'\x89PNG\r\n\x1a\n')
    evidence['frame']={k:meta[k] for k in ('requested_time','actual_time','width','height')}
    evidence['frame_bytes']=len(raw_frame)
    evidence['checks']+=['real_admin_frame_workflow_PASS','real_frame_metadata_and_original_png_PASS']
    with s.lock,s.db:
        rows=s.db.execute('select owner from tasks').fetchall()
        admin_rows=[x for x in rows if x[0]=='admin:'+admin_id]
        assert len(admin_rows)==1
        events=[json.loads(x[0]) for x in s.db.execute('select payload from request_events')]
    dispatch_events=[x for x in events if x.get('frame_dispatches')==1]
    assert dispatch_events and all(x.get('category')=='management' and x.get('admin_id')==admin_id for x in dispatch_events)
    summary=get('/_admin/v1/summary')
    assert summary['task_count']==1
    key=s.internal_id(owner)
    assert summary['tasks_by_key'][key]['hourly_used']==1
    evidence['checks']+=['admin_task_and_cost_isolation_PASS','business_quota_unchanged_PASS']
    evidence['admin_id']=admin_id
    evidence['business_task_count']=summary['task_count']
    evidence['frame_dispatch_events']=len(dispatch_events)
    host.shutdown()
Path('d05-live-evidence').mkdir(exist_ok=True)
Path('d05-live-evidence/result.json').write_text(json.dumps(evidence,ensure_ascii=False,indent=2))
print(json.dumps(evidence,ensure_ascii=False))
