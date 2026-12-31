import json,os,threading
from pathlib import Path
from unittest.mock import patch
from playwright.sync_api import sync_playwright,expect
os.environ.update(STATION_KEYS='a'*32+','+'b'*32,STATION_ADMIN_KEYS='z'*32,GH_TOKEN='fixture')
import server as s
import time
# deterministic fixture events make cross-view totals reconcilable
now=time.time();today=int(now//86400)*86400
keys=list(s.credentials);ids=[s.internal_id(k) for k in keys]
with s.lock,s.db:
 s.db.execute('update ledger_meta set value=? where key=?',(str(today-86400),'coverage_start'))
 for n,(key_id,protocol,resp,zipb) in enumerate([(ids[0],'http',300,80),(ids[1],'mcp',400,20)]):
  e=dict(category='business',key_id=key_id,protocol=protocol,submission='new',dispatch='accepted',response_bytes=resp,artifact_zip_download_bytes=zipb)
  s.db.execute('insert into request_events(ts,payload,event_id) values(?,?,?)',(now-60-n,json.dumps(e),None))
  s.db.execute('insert into tasks values(?,?,?,?,?)',('d07-browser-'+str(n),keys[n],json.dumps({'url':'https://example.org','level':'L1'}),now-120-n,21+n))
def fake(path,data=None,binary=False):
 if path=='runs?per_page=100':return {'total_count':0,'workflow_runs':[]}
 if path=='artifacts?per_page=100&page=1':return {'total_count':0,'artifacts':[]}
 raise AssertionError(path)
out=Path('d07-browser-evidence');out.mkdir(exist_ok=True);checks=[]
with patch.object(s,'gh',fake):
 with s.BoundedThreadingHTTPServer(('127.0.0.1',0),s.Handler) as host:
  threading.Thread(target=host.serve_forever,daemon=True).start()
  with sync_playwright() as p:
   browser=p.chromium.launch()
   for width,height in [(1440,900),(390,844)]:
    page=browser.new_page(viewport={'width':width,'height':height})
    errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
    base='http://127.0.0.1:'+str(host.server_port)
    page.goto(base+'/admin')
    page.locator('#key').fill('z'*32);page.locator('#connect').click()
    expect(page.locator('#coverage')).to_contain_text('账本覆盖条件满足')
    expect(page.locator('#requests')).to_have_text('2')
    expect(page.locator('#tasks')).to_have_text('2')
    page.locator('#recordload').click()
    expect(page.locator('#recordrows tr')).to_have_count(2)
    page.locator('#usageload').click()
    expect(page.locator('#usagerows tr')).to_have_count(2)
    page.locator('#resourceload').click()
    expect(page.locator('#resourcestatus')).to_contain_text('读取完成')
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    assert not errors,errors
    page.screenshot(path=str(out/f'{width}.png'),full_page=True)
    page.locator('#logout').click()
    expect(page.locator('#coverage')).to_have_text('已退出')
    expect(page.locator('#usagerows tr')).to_have_count(0)
    expect(page.locator('#recordrows tr')).to_have_count(0)
    expect(page.locator('#ractions')).to_have_text('—')
    checks.append({'viewport':f'{width}x{height}','dashboard':'PASS','records':'PASS','usage':'PASS','resources':'PASS','logout_cleanup':'PASS'})
    page.close()
   browser.close()
  host.shutdown()
(out/'result.json').write_text(json.dumps({'checks':checks},ensure_ascii=False,indent=2))
print(json.dumps({'checks':checks},ensure_ascii=False))
