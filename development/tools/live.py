import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "gateway"))
import server as s
import time, json, threading, urllib.request as http
host=s.ThreadingHTTPServer(('127.0.0.1',0),s.Handler)
threading.Thread(target=host.serve_forever,daemon=True).start()
def call(op,**kw):
    body=dict(jsonrpc='2.0',id=1,method='tools/call',params=dict(name=op,arguments=kw))
    req=http.Request('http://127.0.0.1:%d/mcp'%host.server_port,json.dumps(body).encode(),
                     {'Authorization':'Bearer '+s.keys[0],'Content-Type':'application/json'})
    with http.urlopen(req,timeout=100) as f:
        r=json.load(f)['result']
    assert not r.get('isError'),r
    return r['content']
def read(op,**kw):
    return json.loads(call(op,**kw)[0]['text'])
def run(**kw):
    tid=read('submit',**kw)['task']
    print('task',tid,flush=True)
    for _ in range(35):
        r=read('status',task=tid,wait=40)
        print(r,flush=True)
        if 'artifacts' in r:
            assert r['status']=='success'
            break
    else:
        raise TimeoutError
    content=call('overview',task=tid)
    text=json.loads(content[0]['text'])['text']
    print('read',list(text),'images',len(content)//2,flush=True)
    if 'images' in kw:
        assert text['article.md']
        assert read('read',task=tid,file='article.md')['text']
    else:
        assert len(content)>=13
        if kw.get('level')=='L3':
            assert read('list',task=tid,start=1,end=4)['files']
    assert read('submit',**kw)['task']==tid
if __name__=='__main__':
    import sys
    if sys.argv[1]=='article':
        run(url='https://mp.weixin.qq.com/s/DSSO1fizvJhEuJrJlBpEmQ',images=True)
    else:
        run(url='https://b23.tv/3J33Pxk')
        run(url='https://b23.tv/3J33Pxk',level='L3',start=1,seconds=3)
