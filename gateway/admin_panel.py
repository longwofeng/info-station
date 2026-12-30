"""D01: local-only credential handling and read-only ledger aggregation."""
import json
import time
from datetime import datetime, timezone

def statistics(db, start, end, coverage, now):
    if not (0 <= start < end <= now + 1 and end-start <= 31*86400):
        raise ValueError('invalid period')
    observed_start=max(float(coverage['coverage_start']), now-coverage['retention_days']*86400)
    complete=start>=observed_start and not coverage['write_failures_since_start']
    totals=dict(requests=0,new_tasks=0,response_bytes=0,artifact_zip_download_bytes=0)
    by_key={}
    for (payload,) in db.execute('select payload from request_events where ts>=? and ts<?',(start,end)):
        event=json.loads(payload)
        if event.get('category') not in ('business','poll'):
            continue
        key=event.get('key_id')
        if not key:
            continue
        item=by_key.setdefault(key,dict.fromkeys(totals,0))
        values=dict(requests=1,new_tasks=int(event.get('submission')=='new'),
                    response_bytes=event.get('response_bytes',0),
                    artifact_zip_download_bytes=event.get('artifact_zip_download_bytes',0))
        for field,value in values.items():
            item[field]+=value
            totals[field]+=value
    return dict(schema=1,generated_at=now,source='gateway_request_ledger',
                period=dict(start=start,end=end,timezone='UTC'),coverage=coverage,
                observed_start=observed_start,complete=bool(complete),
                totals=totals if complete or any(totals.values()) else None,by_key=by_key)

HTML="""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>信息驿站 · 管理面板</title><style>body{font:16px system-ui;margin:0;background:#f4f5f8;color:#202435}main{max-width:960px;margin:auto;padding:20px}nav{display:flex;gap:8px;flex-wrap:wrap}nav span{padding:8px;background:white;border-radius:8px}section{background:white;padding:18px;margin-top:16px;border-radius:12px}input,button{font:inherit;padding:10px;max-width:100%;box-sizing:border-box}pre{white-space:pre-wrap;overflow-wrap:anywhere}small{color:#555}</style><main><h1>信息驿站 · 管理面板</h1><nav><span>总览 · 待接入</span><span>业务记录 · 待接入</span><span>密钥用量 · 待接入</span><span>素材 · 待接入</span><span>系统与资源 · 待接入</span></nav><section><label for="key">独立管理员密钥</label><p><input id="key" type="password" autocomplete="off"><button id="login">连接 / 刷新</button> <button id="logout">退出</button></p><small>密钥仅保留在当前页面内存，不写入浏览器存储。按需刷新，不自动轮询。</small></section><section><h2>查询基础验证 · UTC 今日</h2><pre id="result">尚未连接</pre></section></main><script>
let credential='';
const result=document.getElementById('result'), input=document.getElementById('key');
let generation=0;
document.getElementById('logout').onclick=()=>{generation++;credential='';input.value='';result.textContent='已退出';};
document.getElementById('login').onclick=async()=>{if(input.value){credential=input.value;input.value='';}const current=++generation;result.textContent='查询中';try{const response=await fetch('/_admin/v1/statistics',{headers:{Authorization:'Bearer '+credential},cache:'no-store',redirect:'error'});if(!response.ok)throw Error('HTTP '+response.status);const data=await response.json();if(current===generation)result.textContent=JSON.stringify(data,null,2);}catch(e){if(current===generation){credential='';result.textContent='查询失败：'+e.message;}}};
</script></html>"""
