import json,os,sqlite3,subprocess,sys,tempfile,time
from pathlib import Path
os.environ.update(STATION_KEYS='a'*32+','+'b'*32,STATION_ADMIN_KEYS='z'*32,
                  STATION_ALIAS_aaaaaaaa='not-used',STATION_ALIAS_dummy='not-used')
import server as s
import admin_panel
# Seed deterministic, synthetic-only events around the UTC day boundary.
now=time.time(); today=int(now//86400)*86400; yesterday=today-86400
keys=list(s.credentials)
assert len(keys)==2
key_ids=[s.internal_id(k) for k in keys]
events=[
 (yesterday+3600,dict(category='business',key_id=key_ids[0],protocol='http',submission='new',dispatch='accepted',response_bytes=100,artifact_zip_download_bytes=40)),
 (yesterday+7200,dict(category='business',key_id=key_ids[1],protocol='mcp',submission='reuse',dispatch='accepted',response_bytes=200,artifact_zip_download_bytes=0)),
 (today+600,dict(category='business',key_id=key_ids[0],protocol='http',submission='new',dispatch='accepted',response_bytes=300,artifact_zip_download_bytes=80)),
 (today+900,dict(category='business',key_id=key_ids[1],protocol='mcp',submission='new',dispatch='unknown',response_bytes=400,artifact_zip_download_bytes=20)),
 (today+1200,dict(category='health',key_id=key_ids[0],protocol='http',response_bytes=9999)),
]
with s.lock,s.db:
 s.db.execute('update ledger_meta set value=? where key=?',(str(yesterday),'coverage_start'))
 for ts,e in events:
  s.db.execute('insert into request_events(ts,payload,event_id) values(?,?,?)',(ts,json.dumps(e),None))
 s.db.execute('insert into tasks values(?,?,?,?,?)',('d07-task-a',keys[0],json.dumps({'url':'https://example.org','level':'L1'}),now-120,11))
 s.db.execute('insert into tasks values(?,?,?,?,?)',('d07-task-b',keys[1],json.dumps({'url':'https://example.org','level':'L1'}),now-90,12))
admin='d07-admin'
summary=s.Handler.__new__(s.Handler).admin_payload('summary',{},admin)
stats_today=s.Handler.__new__(s.Handler).admin_payload('statistics',{'start':[str(today)],'end':[str(now+1)]},admin)
stats_yesterday=s.Handler.__new__(s.Handler).admin_payload('statistics',{'start':[str(yesterday)],'end':[str(today)]},admin)
usage=s.Handler.__new__(s.Handler).admin_payload('usage',{'period':['today']},admin)
assert summary['configured_key_count']==2
assert summary['task_count']==2
assert sum(x['tasks'] for x in summary['tasks_by_key'].values())==2
assert stats_today['totals']['requests']==2 and stats_today['totals']['response_bytes']==700
assert stats_yesterday['totals']['requests']==2 and stats_yesterday['totals']['response_bytes']==300
assert stats_today['totals']['requests']==sum(v['requests'] for v in stats_today['by_key'].values())
assert stats_today['totals']['new_tasks']==sum(v['new_tasks'] for v in stats_today['by_key'].values())
assert len(usage['rows'])==2 and sum((x['http_requests'] or 0)+(x['mcp_requests'] or 0) for x in usage['rows'])==2
assert all(x['hourly_used']==1 for x in usage['rows'])
assert summary['coverage']['continuity_across_restart']=='not_guaranteed'
# A file-backed SQLite restart proof: process 1 writes; process 2 reopens and reads.
with tempfile.TemporaryDirectory() as td:
 path=str(Path(td)/'ledger.sqlite3')
 code1="import os; os.environ.update(STATION_DB="+repr(path)+",STATION_KEYS='a'*32); import server as s; s.db.execute(\"insert into request_events(ts,payload,event_id) values(?,?,?)\",(1234567890,'{}','restart-proof')); s.db.execute(\"insert into ledger_meta(key,value) values('restart_probe','preserved')\"); s.db.commit(); s.db.close()"
 code2="import os; os.environ.update(STATION_DB="+repr(path)+",STATION_KEYS='a'*32); import server as s; assert s.db.execute(\"select count(*) from request_events where event_id='restart-proof'\").fetchone()[0]==1; assert s.db.execute(\"select value from ledger_meta where key='restart_probe'\").fetchone()[0]=='preserved'; print('FILE_SQLITE_RESTART_PASS')"
 subprocess.run([sys.executable,'-c',code1],check=True,capture_output=True,text=True)
 reopened=subprocess.run([sys.executable,'-c',code2],check=True,capture_output=True,text=True)
 assert 'FILE_SQLITE_RESTART_PASS' in reopened.stdout
out={'result':'PASS','fixtures':'synthetic_isolated_only','keys':2,'summary_tasks':summary['task_count'],
     'today_requests':stats_today['totals']['requests'],'today_response_bytes':stats_today['totals']['response_bytes'],
     'yesterday_requests':stats_yesterday['totals']['requests'],'yesterday_response_bytes':stats_yesterday['totals']['response_bytes'],
     'two_key_usage_rows':len(usage['rows']),'file_sqlite_restart':'PASS',
     'memory_mode_continuity':summary['coverage']['continuity_across_restart']}
Path('d07-evidence').mkdir(exist_ok=True)
Path('d07-evidence/integration.json').write_text(json.dumps(out,ensure_ascii=False,indent=2))
print(json.dumps(out,ensure_ascii=False))
