import os,time,json,threading
os.environ.update(STATION_KEYS='a'*32+','+'b'*32,STATION_ADMIN_KEYS='z'*32,GH_TOKEN='fixture')
import server as s
from playwright.sync_api import sync_playwright
from pathlib import Path
out=Path('browser-evidence');out.mkdir(exist_ok=True)
now=time.time()
with s.lock,s.db:
    owner=next(iter(s.credentials))
    s.db.execute('insert into tasks values(?,?,?,?,?)',('fixture-ticket',owner,json.dumps({'url':'https://example.org','level':'L1'}),now-10,123))
    s.db.execute('insert into request_events(ts,payload) values(?,?)',(now-5,json.dumps(dict(category='business',protocol='http',key_id=s.internal_id(owner),task_id=s.internal_id('fixture-ticket'),submission='new',dispatch='accepted',response_bytes=100))))
checks=[]
with s.BoundedThreadingHTTPServer(('127.0.0.1',0),s.Handler) as host:
    threading.Thread(target=host.serve_forever,daemon=True).start()
    with sync_playwright() as p:
        browser=p.chromium.launch()
        for width,height in [(1440,900),(390,844)]:
            page=browser.new_page(viewport=dict(width=width,height=height))
            errors=[]
            page.on('pageerror',lambda e:errors.append(str(e)))
            page.goto('http://127.0.0.1:'+str(host.server_port)+'/admin')
            page.locator('#key').fill('z'*32)
            page.locator('#connect').click()
            page.wait_for_function("document.querySelector('#requests').textContent==='1'")
            page.locator('#usageload').click()
            page.wait_for_selector('#usagerows tr')
            assert page.locator('#usagerows tr').count()==2
            for period in ['yesterday','7d','30d','month','today']:
                with page.expect_response(lambda r:'/usage?period='+period in r.url) as response:
                    page.locator('#usageperiod').select_option(period)
                assert response.value.ok
            page.locator('#recordload').click()
            page.wait_for_selector('#recordrows button')
            page.locator('#recordrows button').first.click()
            page.wait_for_function("document.querySelector('#recorddetail').textContent.includes('fixture') || document.querySelector('#recorddetail').textContent.includes('task_id')")
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            assert not errors,errors
            page.screenshot(path=str(out/f'{width}.png'),full_page=True)
            page.locator('#logout').click()
            assert page.locator('#usagerows tr').count()==0
            assert page.locator('#recordrows tr').count()==0
            assert page.evaluate('localStorage.length===0 && sessionStorage.length===0')
            checks.append(dict(width=width,status='PASS'))
            page.close()
        browser.close()
    host.shutdown()
(out/'result.json').write_text(json.dumps(checks))
print(checks)
