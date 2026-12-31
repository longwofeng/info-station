import io, json, os, time, zipfile, threading
from pathlib import Path
from unittest.mock import patch
from PIL import Image
os.environ.update(STATION_KEYS='a'*32+','+'b'*32,STATION_ADMIN_KEYS='z'*32,GH_TOKEN='fixture')
import server as s
from playwright.sync_api import sync_playwright, expect

out=Path('d05-browser-evidence');out.mkdir(exist_ok=True)
def png():
    b=io.BytesIO()
    Image.new('RGB',(64,40),(30,90,150)).save(b,format='PNG')
    return b.getvalue()
image=png()
source_zip=io.BytesIO()
with zipfile.ZipFile(source_zip,'w') as z:
    z.writestr('overview.json',json.dumps({'title':'D05 fixture'}))
    z.writestr('subtitles/subtitle-zh.json',json.dumps({'body':[{'from':1,'to':2,'content':'测试字幕'}]}))
    z.writestr('enhanced/index.json',json.dumps({'start':0,'end':60,'segments':[{'start':0,'end':60,'file':'enhanced/segment-000000.json','boards':['enhanced/board.png']}]}))
    z.writestr('enhanced/segment-000000.json',json.dumps([{'start':1,'end':2,'text':'测试字幕'}]))
    z.writestr('enhanced/board.png',image)
    z.writestr('cover.jpg',image)
frame_zip=io.BytesIO()
with zipfile.ZipFile(frame_zip,'w') as z:
    z.writestr('frames/frame.json',json.dumps({'requested_time':12.5,'actual_time':12.533,'width':64,'height':40,'frame_file':'frame.png','mime':'image/png'}))
    z.writestr('frames/frame.png',image)
source_bytes,frame_bytes=source_zip.getvalue(),frame_zip.getvalue()
owner=next(iter(s.credentials)); source_task='fixture-source-task'
with s.lock,s.db:
    s.db.execute('delete from tasks')
    s.db.execute('delete from request_events')
    s.db.execute('insert into tasks values(?,?,?,?,?)',(source_task,owner,json.dumps({'url':'https://example.org/video','level':'L2'}),time.time()-10,123))
with s._artifact_cache_lock:
    for p,size in s._artifact_cache.values():
        try: os.unlink(p)
        except FileNotFoundError: pass
    s._artifact_cache.clear();s._artifact_cache_bytes=0;s._artifact_download_locks.clear()
dispatches=[]
def fake(path,data=None,binary=False):
    if data is not None and path=='workflows/video-fetcher.yml/dispatches':
        dispatches.append(data['inputs']['station_id']);return {}
    if path.startswith('workflows/video-fetcher.yml/runs?'):
        return {'workflow_runs':[{'id':456,'display_title':dispatches[-1],'head_branch':'default-test','path':'.github/workflows/video-fetcher.yml'}] if dispatches else []}
    if path=='runs/123':
        return {'display_title':source_task,'head_branch':'main','path':'.github/workflows/video-fetcher.yml','status':'completed','conclusion':'success'}
    if path=='runs/123/artifacts':
        return {'artifacts':[{'name':'review','id':322,'expired':False},{'name':'fetched-video','id':321,'expired':False}]}
    if path=='runs/456':
        return {'display_title':dispatches[-1],'head_branch':'default-test','path':'.github/workflows/video-fetcher.yml','status':'completed','conclusion':'success'}
    if path=='runs/456/artifacts':
        return {'artifacts':[{'name':'review','id':987,'expired':False}]}
    if path=='artifacts/322/zip' and binary:return io.BytesIO(source_bytes)
    if path=='artifacts/987/zip' and binary:return io.BytesIO(frame_bytes)
    raise AssertionError(path)

checks=[]
with patch.object(s,'gh',fake):
    with s.BoundedThreadingHTTPServer(('127.0.0.1',0),s.Handler) as host:
        threading.Thread(target=host.serve_forever,daemon=True).start()
        with sync_playwright() as p:
            browser=p.chromium.launch()
            for width,height in [(1440,900),(390,844)]:
                dispatches_before=len(dispatches)\n                page=browser.new_page(viewport={'width':width,'height':height})
                errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
                base='http://127.0.0.1:'+str(host.server_port)
                page.goto(base+'/admin/materials?task_id='+s.internal_id(source_task))
                page.locator('#key').fill('z'*32);page.locator('#auth').click()
                expect(page.locator('#task')).to_have_value(s.internal_id(source_task));page.locator('#open').click()
                expect(page.locator('#files .file')).to_have_count(6)
                page.locator('#files .file').filter(has_text='board.png').locator('button').click()
                expect(page.locator('#preview')).to_be_visible()
                expect(page.locator('#download')).to_be_visible()
                assert page.locator('#download').get_attribute('href').startswith('data:image/png;base64,')
                assert len(dispatches)==dispatches_before
                page.locator('#files .file').filter(has_text='overview.json').locator('button').click()
                expect(page.locator('#text')).to_contain_text('D05 fixture')
                page.locator('#from').fill('0');page.locator('#to').fill('30')
                page.locator('#locate').click()
                expect(page.locator('#files .file')).to_have_count(2)
                page.locator('#frametime').fill('12.5');page.locator('#frame').click()
                expect(page.locator('#state')).to_contain_text('success')
                assert len(dispatches)==1
                with s.lock,s.db:
                    admin_rows=s.db.execute("select id,owner from tasks where owner like 'admin:%'").fetchall()
                assert len(admin_rows)==1 and admin_rows[0][1].startswith('admin:')
                summary=s.Handler.admin_payload.__get__(object.__new__(s.Handler),s.Handler)('summary',{},'browser-admin')
                assert summary['task_count']==1
                expect(page.locator('#preview')).to_be_visible()
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
                assert not errors,errors
                page.screenshot(path=str(out/f'{width}.png'),full_page=True)
                page.locator('#logout').click()
                assert page.locator('#preview').is_hidden()
                checks.append({'viewport':f'{width}x{height}','status':'PASS'})
                page.close()
            browser.close()
        host.shutdown()
(out/'result.json').write_text(json.dumps({'checks':checks,'frame_dispatches':len(dispatches)},indent=2))
print({'checks':checks,'frame_dispatches':len(dispatches)})
