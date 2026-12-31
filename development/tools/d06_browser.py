import json,os,threading
from pathlib import Path
from unittest.mock import patch
from playwright.sync_api import sync_playwright,expect
os.environ.update(STATION_KEYS='a'*32,STATION_ADMIN_KEYS='z'*32,GH_TOKEN='fixture')
import server as s
out=Path('d06-browser-evidence');out.mkdir(exist_ok=True)
def fake(path,data=None,binary=False):
    if path=='runs?per_page=100':
        return {'total_count':2,'workflow_runs':[
          {'name':'Video Fetcher','status':'completed','conclusion':'success','run_started_at':'2026-12-31T00:00:00Z','completed_at':'2026-12-31T00:02:00Z','updated_at':'2026-12-31T00:02:00Z'},
          {'name':'Gateway Unit','status':'in_progress','conclusion':None,'run_started_at':'2026-12-31T00:03:00Z','completed_at':None,'updated_at':'2026-12-31T00:03:00Z'}]}
    if path=='artifacts?per_page=100&page=1':
        return {'total_count':2,'artifacts':[
          {'name':'review','expired':False,'size_in_bytes':1024,'created_at':'2026-12-31T00:00:00Z'},
          {'name':'old','expired':True,'size_in_bytes':2048,'created_at':'2026-12-30T00:00:00Z'}]}
    raise AssertionError(path)
checks=[]
with patch.object(s,'gh',fake):
  with s.BoundedThreadingHTTPServer(('127.0.0.1',0),s.Handler) as host:
    threading.Thread(target=host.serve_forever,daemon=True).start()
    with sync_playwright() as p:
      browser=p.chromium.launch()
      for width,height in [(1440,900),(390,844)]:
        page=browser.new_page(viewport={'width':width,'height':height})
        errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
        page.goto('http://127.0.0.1:'+str(host.server_port)+'/admin')
        page.locator('#key').fill('z'*32);page.locator('#connect').click()
        page.locator('#resourceload').click()
        expect(page.locator('#resourcestatus')).to_contain_text('读取完成')
        expect(page.locator('#ractions')).to_contain_text('2')
        expect(page.locator('#rvalidbytes')).to_contain_text('1.0 KB')
        expect(page.locator('#rrender')).to_contain_text('实际平台用量：不可获取')
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        assert not errors,errors
        page.screenshot(path=str(out/f'{width}.png'),full_page=True)
        page.locator('#logout').click()
        expect(page.locator('#ractions')).to_have_text('—')
        checks.append({'viewport':f'{width}x{height}','result':'PASS'})
        page.close()
      browser.close()
    host.shutdown()
(out/'result.json').write_text(json.dumps({'checks':checks},indent=2))
print(json.dumps({'checks':checks}))
