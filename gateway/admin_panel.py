"""D01: local-only credential handling and read-only ledger aggregation."""
import json
import re
import time
from datetime import datetime, timezone

def statistics(db, start, end, coverage, now):
    if not (0 <= start < end <= now + 1 and end-start <= 31*86400):
        raise ValueError('invalid period')
    observed_start=max(float(coverage['coverage_start']), now-coverage['retention_days']*86400)
    complete=start>=observed_start and not coverage['write_failures_since_start']
    totals=dict(requests=0,new_tasks=0,response_bytes=0,artifact_zip_download_bytes=0)
    by_key={}
    bucket_seconds=3600
    bucket_count=min(744,max(1,int((end-start+bucket_seconds-1)//bucket_seconds)))
    buckets=[dict(start=start+i*bucket_seconds,requests=0,new_tasks=0) for i in range(bucket_count)]
    for (ts,payload) in db.execute('select ts,payload from request_events where ts>=? and ts<? order by ts',(start,end)):
        event=json.loads(payload)
        if event.get('category') not in ('business','poll'):
            continue
        key=event.get('key_id')
        if not key:
            continue
        item=by_key.setdefault(key,dict.fromkeys(totals,0))
        values=dict(requests=1,new_tasks=int(event.get('submission')=='new'),
                    response_bytes=max(0,int(event.get('response_bytes',0) or 0)),
                    artifact_zip_download_bytes=max(0,int(event.get('artifact_zip_download_bytes',0) or 0)))
        for field,value in values.items():
            item[field]+=value
            totals[field]+=value
        index=min(bucket_count-1,max(0,int((ts-start)//bucket_seconds)))
        buckets[index]['requests']+=1
        buckets[index]['new_tasks']+=values['new_tasks']
    return dict(schema=2,generated_at=now,source='gateway_request_ledger',
                period=dict(start=start,end=end,timezone='UTC'),coverage=coverage,
                observed_start=observed_start,complete=bool(complete),
                totals=totals if complete or any(totals.values()) else None,
                by_key=by_key,buckets=buckets)

def key_aliases(env, configured):
    return {k: v.strip()[:80] for k in configured if (v:=env.get('STATION_ALIAS_'+k,'' )).strip()}

def key_usage(db, query, configured, aliases, internal_id, now, coverage_start, retention_days, failures):
    period=query.get('period',['today'])[0]
    day=int(now//86400)*86400
    month=datetime.fromtimestamp(now,timezone.utc).replace(day=1,hour=0,minute=0,second=0,microsecond=0).timestamp()
    ranges={'today':(day,now),'yesterday':(day-86400,day),'7d':(now-7*86400,now),'30d':(now-30*86400,now),'month':(month,now)}
    if period not in ranges:
        raise ValueError('invalid period')
    start,end=ranges[period]
    complete=start>=max(coverage_start,now-retention_days*86400) and not failures
    def row(k):
        return dict(key_id=k,alias=aliases.get(k,k),mode=configured.get(k,{}).get('mode','historical'),http_requests=0,mcp_requests=0,other_requests=0,new_tasks=0,accepted_dispatches=0,uncertain_dispatches=0,rejected_dispatches=0,response_bytes=0,artifact_zip_download_bytes=0,last_access=None,hourly_used=0,hourly_limit=configured.get(k,{}).get('limit'))
    rows={k:row(k) for k in configured}
    for ts,raw in db.execute('select ts,payload from request_events where ts>=? and ts<?',(start,end)):
        e=json.loads(raw)
        k=e.get('key_id')
        if not k or e.get('category') not in ('business','poll'):
            continue
        r=rows.setdefault(k,row(k))
        protocol=e.get('protocol')
        r[{'http':'http_requests','mcp':'mcp_requests'}.get(protocol,'other_requests')]+=1
        r['new_tasks']+=int(e.get('submission')=='new')
        dispatch=e.get('dispatch')
        if dispatch=='accepted': r['accepted_dispatches']+=1
        elif dispatch in ('unknown','unconfirmed'): r['uncertain_dispatches']+=1
        elif dispatch=='rejected': r['rejected_dispatches']+=1
        for field in ('response_bytes','artifact_zip_download_bytes'):
            r[field]+=max(0,int(e.get(field,0) or 0))
        r['last_access']=max(r['last_access'] or ts,ts)
    for owner, in db.execute('select owner from tasks where created>?',(now-3600,)):
        k=internal_id(owner.split(':',1)[0])
        if k in rows: rows[k]['hourly_used']+=1
    for r in rows.values():
        limit=r['hourly_limit']
        r['hourly_remaining']=max(0,limit-r['hourly_used']) if limit is not None else None
        if not complete:
            for field in ('http_requests','mcp_requests','other_requests','new_tasks','accepted_dispatches','uncertain_dispatches','rejected_dispatches','response_bytes','artifact_zip_download_bytes'):
                if r[field]==0: r[field]=None
    return dict(schema=1,source='gateway_request_ledger_and_current_task_table',generated_at=now,period=period,start=start,end=end,timezone='UTC',complete=bool(complete),coverage_start=coverage_start,retention_days=retention_days,write_failures=failures,rows=list(rows.values()))

def records(db, query, internal_id, now):
    limit=int(query.get('limit',['50'])[0])
    before=float(query.get('before',[str(now+1)])[0])
    start=float(query.get('start',[str(now-5*86400)])[0])
    selected=query.get('task_id',[''])[0]
    kind=query.get('kind',[''])[0]
    if not (1<=limit<=100 and 0<=start<before<=now+1 and before-start<=31*86400):
        raise ValueError('invalid records range')
    if selected and not re.fullmatch(r'[a-f0-9]{24}',selected):
        raise ValueError('invalid task id')
    if kind not in ('','video','article','frame'):
        raise ValueError('invalid kind')
    items={}
    for tid,owner,raw,created,run in db.execute('select id,owner,spec,created,run from tasks where created>=? and created<?',(start,before)):
        spec=json.loads(raw)
        k='article' if 'images' in spec else ('frame' if spec.get('frame_only') else 'video')
        ident=internal_id(tid)
        if (selected and ident!=selected) or (kind and k!=kind):
            continue
        items[ident]=dict(task_id=ident,key_id=internal_id(owner.split(':',1)[0]),created=created,kind=k,level=spec.get('level'),start=spec.get('start'),seconds=spec.get('seconds'),frame_at=spec.get('frame_at'),run=run,status=None,artifact_state=None,workflow_conclusion=None,requests=0,request_elapsed_ms=0,reuse_requests=0,last_observed=None,events=[])
    allowed=('operation','protocol','http_status','mcp_result','elapsed_ms','task_status','artifact_state','workflow_conclusion','submission','dispatch','run','video_reuse_count','text_track_reuse_count','frame_extraction_count')
    for ts,raw in db.execute('select ts,payload from request_events where ts>=? order by ts,id',(start,)):
        e=json.loads(raw)
        ident=e.get('task_id')
        if ident not in items or e.get('category') not in ('business','poll'):
            continue
        item=items[ident]
        item['requests']+=1
        item['request_elapsed_ms']+=e.get('elapsed_ms',0) or 0
        item['reuse_requests']+=int(e.get('submission')=='reuse')
        item['last_observed']=ts
        for source,target in [('task_status','status'),('artifact_state','artifact_state'),('workflow_conclusion','workflow_conclusion'),('run','run')]:
            if e.get(source) is not None:
                item[target]=e[source]
        if selected:
            item['events'].append(dict(ts=ts,**{k:e[k] for k in allowed if k in e}))
            item['events']=item['events'][-200:]
    rows=sorted(items.values(),key=lambda x:(x['created'],x['task_id']),reverse=True)
    # Timestamp ties are kept together; the next page never silently skips them.
    if len(rows)>limit:
        cutoff=rows[limit-1]['created']
        rows=[r for r in rows if r['created']>=cutoff]
    next_before=rows[-1]['created'] if rows and len(items)>len(rows) else None
    return dict(schema=1,generated_at=now,source='local_task_table_and_observed_request_ledger',start=start,before=before,records=rows,next_before=next_before,live_status_checked=False,history_complete=False)

HTML="""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light"><title>信息驿站 · 管理面板</title>
<style>
:root{font:15px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif;color:#20283b;background:#f3f5f9}*{box-sizing:border-box}body{margin:0}main{max-width:1120px;margin:auto;padding:clamp(14px,3vw,30px)}header{display:flex;justify-content:space-between;align-items:flex-start;gap:16px;flex-wrap:wrap}h1{font-size:clamp(23px,4vw,30px);margin:0}h2{font-size:17px;margin:0 0 14px}.muted,small{color:#687287}.nav{display:flex;gap:8px;flex-wrap:wrap;margin:20px 0}.nav span{background:#e5e9f2;padding:7px 12px;border-radius:9px;font-size:13px}.nav .active{background:#26334f;color:white}.panel{background:white;border:1px solid #e6e9f0;border-radius:15px;padding:18px;margin:14px 0;box-shadow:0 3px 14px #18254408}.auth{display:flex;gap:8px;flex-wrap:wrap}.auth input{flex:1;min-width:180px}input,button,select{font:inherit;border:1px solid #d8deea;border-radius:9px;padding:10px 12px;background:white;color:inherit}button{cursor:pointer;background:#263b63;color:white;border-color:#263b63}button.secondary{background:white;color:#26334f}.grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px}.metric{background:#f7f8fb;border-radius:12px;padding:14px;min-width:0}.metric .label{font-size:13px;color:#69758b}.metric .value{font-size:clamp(20px,3vw,27px);font-weight:700;margin-top:5px;overflow-wrap:anywhere}.metric .hint{font-size:12px;color:#7b8495;margin-top:3px}.toolbar{display:flex;justify-content:space-between;gap:12px;align-items:center;flex-wrap:wrap}.status{padding:9px 12px;background:#f5f6fa;border-radius:9px;margin:12px 0;font-size:13px}.status.warn{background:#fff4df;color:#795300}.chart{width:100%;height:210px;display:block}.legend{font-size:12px;color:#687287}.tablewrap{overflow:auto}table{width:100%;border-collapse:collapse;font-size:13px}th,td{text-align:left;padding:9px;border-bottom:1px solid #edf0f5;white-space:nowrap}th{color:#687287;font-weight:600}#error{color:#a33131;white-space:pre-wrap}.hidden{display:none}@media(max-width:760px){.grid{grid-template-columns:repeat(2,minmax(0,1fr))}.panel{padding:14px}.chart{height:180px}}@media(max-width:390px){.grid{grid-template-columns:1fr 1fr}.metric{padding:10px}.metric .value{font-size:20px}}
</style></head><body><main>
<header><div><h1>信息驿站</h1><div class="muted">管理总览 · 只读统计</div></div><div class="muted" id="updated">尚未连接</div></header>
<nav class="nav"><span class="active">总览</span><span><a href="#records">业务记录</a></span><span><a href="#usage">密钥用量</a></span><span>素材 · D05</span><span>系统资源 · D06</span></nav>
<section class="panel"><h2>管理员连接</h2><div class="auth"><input id="key" type="password" autocomplete="off" placeholder="独立管理员密钥"><button id="connect">连接 / 刷新</button><button class="secondary" id="logout">退出</button></div><div class="muted" style="margin-top:8px;font-size:12px">密钥仅保留在当前页面内存；不会写入浏览器存储。页面不会自动轮询或派发媒体任务。</div></section>
<div id="error" role="alert"></div><div id="coverage" class="status">尚未连接</div>
<section class="panel"><div class="toolbar"><h2>关键指标</h2><label class="muted">统计周期　<select id="period"><option value="today">今日（UTC）</option><option value="24h">最近 24 小时</option><option value="7d">最近 7 天</option></select></label></div>
<div class="grid"><div class="metric"><div class="label">业务请求与轮询</div><div class="value" id="requests">—</div><div class="hint">不含管理、健康检查请求</div></div><div class="metric"><div class="label">新任务提交</div><div class="value" id="tasks">—</div><div class="hint">按账本 new 标记计数</div></div><div class="metric"><div class="label">已记录响应流量</div><div class="value" id="traffic">—</div><div class="hint">网关响应字节，不等于源媒体流量</div></div><div class="metric"><div class="label">Artifact ZIP 下载</div><div class="value" id="zip">—</div><div class="hint">上游 ZIP 下载字节</div></div></div></section>
<section class="panel"><div class="toolbar"><h2>请求趋势</h2><span class="legend">每小时 · UTC</span></div><svg id="chart" class="chart" viewBox="0 0 900 210" role="img" aria-label="每小时业务请求趋势"></svg><div id="chartnote" class="legend">等待统计数据</div></section>
<section class="panel"><h2>运行与数据覆盖</h2><div class="grid"><div class="metric"><div class="label">已配置业务密钥</div><div class="value" id="keys">—</div></div><div class="metric"><div class="label">账本事件</div><div class="value" id="events">—</div></div><div class="metric"><div class="label">当前任务记录</div><div class="value" id="taskrecords">—</div></div><div class="metric"><div class="label">账本写入失败</div><div class="value" id="writefail">—</div></div></div><p class="muted" id="storage" style="font-size:13px;margin-bottom:0"></p></section>
<section class="panel"><h2>各密钥请求分布</h2><div class="tablewrap"><table><thead><tr><th>Key ID</th><th>请求</th><th>新任务</th><th>响应流量</th><th>ZIP 下载</th></tr></thead><tbody id="keyrows"><tr><td colspan="5">尚无数据</td></tr></tbody></table></div></section>
<section class="panel" id="records"><div class="toolbar"><h2>业务记录与任务详情</h2><select id="recordkind"><option value="">全部</option><option value="video">视频</option><option value="article">文章</option><option value="frame">单帧</option></select><button id="recordload">查询最近五天</button><button id="recordnext" disabled>下一页</button></div><p class="muted">仅显示当前任务表及已观察账本，不代表完整历史或实时 Actions 状态。耗时为请求累计耗时。</p><div class="tablewrap"><table><thead><tr><th>任务</th><th>类型</th><th>级别</th><th>状态</th><th>产物</th><th>Actions</th></tr></thead><tbody id="recordrows"></tbody></table></div><pre id="recorddetail" style="white-space:pre-wrap;overflow-wrap:anywhere"></pre></section><section class="panel" id="usage"><div class="toolbar"><h2>密钥用量与独立额度</h2><select id="usageperiod"><option value="today">今日</option><option value="yesterday">昨日</option><option value="7d">近7天</option><option value="30d">近30天</option><option value="month">本月</option></select><button id="usageload">查询</button></div><p id="usagenote" class="muted">UTC；额度为当前滚动小时，与所选历史周期无关。</p><div class="tablewrap"><table><thead><tr><th>别名 / ID</th><th>类型</th><th>HTTP</th><th>MCP</th><th>新任务</th><th>接受派发</th><th>未知/拒绝</th><th>响应流量</th><th>ZIP 流量</th><th>最近访问（周期内）</th><th>小时已用 / 上限 / 剩余</th></tr></thead><tbody id="usagerows"></tbody></table></div></section></main>
<script>
let credential='',generation=0,lastData=null;
const $=id=>document.getElementById(id);
const fmt=n=>new Intl.NumberFormat('zh-CN').format(n);
const bytes=n=>{if(n==null)return '—';const u=['B','KB','MB','GB','TB'];let i=0,v=n;while(v>=1024&&i<u.length-1){v/=1024;i++;}return (i?v.toFixed(1):fmt(v))+' '+u[i];};
function periodRange(){const now=Date.now()/1000,mode=$('period').value;if(mode==='24h')return [now-86400,now];if(mode==='7d')return [now-7*86400,now];const d=new Date();d.setUTCHours(0,0,0,0);return [d.getTime()/1000,now];}
function draw(buckets){const svg=$('chart');while(svg.firstChild)svg.removeChild(svg.firstChild);const ns='http://www.w3.org/2000/svg',w=900,h=210,left=38,right=12,top=12,bottom=30,vals=buckets.map(x=>x.requests),max=Math.max(1,...vals),step=(w-left-right)/Math.max(1,vals.length),bar=Math.max(1,step*.68);const el=(name,attrs)=>{const e=document.createElementNS(ns,name);for(const [k,v] of Object.entries(attrs))e.setAttribute(k,v);svg.appendChild(e);return e;};for(let i=0;i<4;i++){const y=top+(h-top-bottom)*i/3;el('line',{x1:left,y1:y,x2:w-right,y2:y,stroke:'#e8ebf2'});const t=el('text',{x:left-8,y:y+4,'text-anchor':'end',fill:'#778196','font-size':11});t.textContent=Math.round(max*(1-i/3));}vals.forEach((v,i)=>{const bh=(h-top-bottom)*v/max;el('rect',{x:left+i*step+(step-bar)/2,y:h-bottom-bh,width:bar,height:Math.max(1,bh),rx:3,fill:'#647da9'});});for(let i=0;i<5;i++){const idx=Math.min(vals.length-1,Math.floor(i*(vals.length-1)/4));if(idx<0)continue;const date=new Date(buckets[idx].start*1000);const label=date.toISOString().slice(5,16).replace('T',' ');const t=el('text',{x:left+idx*step,y:h-7,'text-anchor':'middle',fill:'#778196','font-size':11});t.textContent=label;} $('chartnote').textContent='共 '+fmt(vals.reduce((a,b)=>a+b,0))+' 次已记录请求；空白区间不代表历史上没有请求。';}
function render(stats,summary){const t=stats.totals;if(t){$('requests').textContent=fmt(t.requests);$('tasks').textContent=fmt(t.new_tasks);$('traffic').textContent=bytes(t.response_bytes);$('zip').textContent=bytes(t.artifact_zip_download_bytes);}else{for(const id of ['requests','tasks','traffic','zip'])$(id).textContent='数据不足';}
draw(stats.buckets||[]);const c=summary.coverage||{};$('keys').textContent=fmt(summary.configured_key_count??0);$('events').textContent=fmt(c.event_count??0);$('taskrecords').textContent=fmt(summary.task_count??0);$('writefail').textContent=fmt(c.write_failures_since_start??0);$('storage').textContent='存储：'+(c.storage||'未知')+'；覆盖起点：'+(c.coverage_start?new Date(c.coverage_start*1000).toISOString():'未知')+'；保留期：'+(c.retention_days??'未知')+' 天；跨重启连续性：'+(c.continuity_across_restart||'未知')+'。';const rows=Object.entries(stats.by_key||{});$('keyrows').replaceChildren();if(!rows.length){const tr=document.createElement('tr'),td=document.createElement('td');td.colSpan=5;td.textContent='当前周期没有可归属的业务事件';tr.append(td);$('keyrows').append(tr);}for(const [id,v] of rows){const tr=document.createElement('tr');[id,fmt(v.requests),fmt(v.new_tasks),bytes(v.response_bytes),bytes(v.artifact_zip_download_bytes)].forEach(value=>{const td=document.createElement('td');td.textContent=value;tr.append(td);});$('keyrows').append(tr);}
const complete=stats.complete===true;$('coverage').className='status'+(complete?'':' warn');$('coverage').textContent=(complete?'账本覆盖条件满足':'数据覆盖不完整或存在写入缺口')+' · 统计口径：业务请求及轮询 · '+stats.period.timezone+' · '+new Date(stats.generated_at*1000).toISOString();$('updated').textContent='更新于 '+new Date().toLocaleString();}
async function load(){const current=++generation;$('error').textContent='';$('coverage').textContent='正在读取只读统计…';try{const [start,end]=periodRange(),headers={Authorization:'Bearer '+credential};const q='?start='+encodeURIComponent(start)+'&end='+encodeURIComponent(end);const [a,b]=await Promise.all([fetch('/_admin/v1/statistics'+q,{headers,cache:'no-store',redirect:'error'}),fetch('/_admin/v1/summary',{headers,cache:'no-store',redirect:'error'})]);if(!a.ok||!b.ok)throw Error('HTTP '+(!a.ok?a.status:b.status));const stats=await a.json(),summary=await b.json();if(current!==generation)return;lastData={stats,summary};render(stats,summary);}catch(e){if(current===generation){credential='';$('error').textContent='查询失败：'+e.message;$('coverage').textContent='连接失效，请重新输入管理员密钥。';}}}
$('connect').onclick=()=>{if($('key').value){credential=$('key').value;$('key').value='';}if(credential)load();};$('logout').onclick=()=>{generation++;credential='';lastData=null;$('key').value='';$('error').textContent='';$('coverage').textContent='已退出';for(const id of ['requests','tasks','traffic','zip','keys','events','taskrecords','writefail'])$(id).textContent='—';$('keyrows').replaceChildren();while($('chart').firstChild)$('chart').firstChild.remove();};$('period').onchange=()=>{if(credential)load();};
let recordCursor=null,recordStart=null,recordGeneration=0;
async function recordQuery(detail=null,next=false){if(!credential)return;const g=++recordGeneration,authGeneration=generation;try{if(!next&&!detail){recordStart=Date.now()/1000-5*86400;recordCursor=null;}const q=new URLSearchParams({start:String(recordStart),kind:$('recordkind').value});if(next&&recordCursor)q.set('before',String(recordCursor));if(detail)q.set('task_id',detail);const r=await fetch('/_admin/v1/records?'+q,{headers:{Authorization:'Bearer '+credential},cache:'no-store',redirect:'error'});if(!r.ok)throw Error('HTTP '+r.status);const d=await r.json();if(g!==recordGeneration||authGeneration!==generation||!credential)return;if(detail){$('recorddetail').textContent=JSON.stringify(d.records[0]||{status:'未知或已清理'},null,2);return;}recordCursor=d.next_before;$('recordnext').disabled=!recordCursor;$('recordrows').replaceChildren();$('recorddetail').textContent='';for(const x of d.records){const tr=document.createElement('tr');const td=document.createElement('td'),b=document.createElement('button');b.textContent=x.task_id.slice(0,10);b.onclick=()=>recordQuery(x.task_id);const link=document.createElement('a');link.href='/admin/materials?task_id='+encodeURIComponent(x.task_id);link.textContent='资料阅读';link.target='_blank';link.rel='noopener noreferrer';link.style.marginLeft='8px';td.append(b,link);tr.append(td);for(const v of [x.kind,x.level,x.status,x.artifact_state]){const c=document.createElement('td');c.textContent=v??'未知';tr.append(c);}const c=document.createElement('td');if(Number.isSafeInteger(x.run)&&x.run>0){const a=document.createElement('a');a.href='https://github.com/longwofeng/info-station/actions/runs/'+x.run;a.textContent=String(x.run);a.target='_blank';a.rel='noopener noreferrer';c.append(a);}else c.textContent='未知';tr.append(c);$('recordrows').append(tr);}}catch(e){if(g===recordGeneration&&authGeneration===generation)$('recorddetail').textContent='查询失败：'+e.message;}}
$('recordload').onclick=()=>recordQuery();$('recordnext').onclick=()=>recordQuery(null,true);$('logout').addEventListener('click',()=>{recordGeneration++;recordCursor=null;$('recordrows').replaceChildren();$('recorddetail').textContent='';$('recordnext').disabled=true;});
let usageGeneration=0;
async function usageQuery(){if(!credential)return;const g=++usageGeneration,a=generation;try{const r=await fetch('/_admin/v1/usage?period='+encodeURIComponent($('usageperiod').value),{headers:{Authorization:'Bearer '+credential},cache:'no-store',redirect:'error'});if(!r.ok)throw Error('HTTP '+r.status);const d=await r.json();if(g!==usageGeneration||a!==generation||!credential)return;$('usagerows').replaceChildren();$('usagenote').textContent=(d.complete?'覆盖条件满足':'覆盖不足；数字仅为已观察下限，未知不补零')+' · UTC · '+new Date(d.generated_at*1000).toISOString()+'；额度仅为当前实例滚动小时。';const n=v=>v==null?'未知':fmt(v);for(const x of d.rows){const tr=document.createElement('tr');for(const v of [x.alias+' / '+x.key_id,x.mode,n(x.http_requests),n(x.mcp_requests),n(x.new_tasks),n(x.accepted_dispatches),n(x.uncertain_dispatches)+' / '+n(x.rejected_dispatches),bytes(x.response_bytes),bytes(x.artifact_zip_download_bytes),x.last_access?new Date(x.last_access*1000).toISOString():'未知',n(x.hourly_used)+' / '+n(x.hourly_limit)+' / '+n(x.hourly_remaining)]){const td=document.createElement('td');td.textContent=v;tr.append(td);}$('usagerows').append(tr);}}catch(e){if(g===usageGeneration&&a===generation)$('usagenote').textContent='查询失败：'+e.message;}}
$('usageload').onclick=usageQuery;$('usageperiod').onchange=usageQuery;$('logout').addEventListener('click',()=>{usageGeneration++;$('usagerows').replaceChildren();$('usagenote').textContent='已退出';});
</script></body></html>"""
