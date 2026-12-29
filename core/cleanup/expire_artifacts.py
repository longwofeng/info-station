import json, os, subprocess
from datetime import datetime, timezone, timedelta
api = 'repos/' + os.environ['GITHUB_REPOSITORY'] + '/actions/artifacts'
now = datetime.now(timezone.utc)
pages = json.loads(subprocess.check_output(['gh','api','--paginate','--slurp',api+'?per_page=100']))
items = {a['id']:a for p in pages for a in p['artifacts'] if not a['expired']}
test_id = os.environ.get('CLEANUP_TEST_ARTIFACT_ID')
if test_id:
    items = {k:v for k,v in items.items() if str(k)==test_id and v['name']=='cleanup-test-'+os.environ['GITHUB_RUN_ID'] and str(v['workflow_run']['id'])==os.environ['GITHUB_RUN_ID']}
    if len(items)!=1: raise RuntimeError('test artifact identity mismatch')
def stamp(a):
    return datetime.fromisoformat(a['created_at'].replace('Z','+00:00'))
def eligible(a):
    if test_id: return True
    if a['name'] not in {'review','fetched-video','article-review'}: return False
    return str(a['workflow_run']['id']) != os.environ['GITHUB_RUN_ID'] and stamp(a) < now
def remove(a):
    print('Deleting artifact', a['id'], a['size_in_bytes'], flush=True)
    subprocess.run(['gh','api','--method','DELETE',api+'/'+str(a['id'])],check=True)
    del items[a['id']]
for a in list(items.values()):
    days = 5 if a['name']=='review' else 1
    if eligible(a) and (test_id or now-stamp(a) >= timedelta(days=days)):
        remove(a)
total = sum(a['size_in_bytes'] for a in items.values())
freed = 0
if total >= 400*1024**2:
    for a in sorted(items.values(), key=lambda a: ({'review':2,'fetched-video':1}.get(a['name'],0),stamp(a))):
        if freed*5 >= total*2:
            break
        if eligible(a) and a['size_in_bytes']:
            remove(a)
            freed += a['size_in_bytes']
if test_id and items: raise RuntimeError('test artifact not deleted')
print('After expiry:',total,'bytes; pressure cleanup:',freed,'bytes')
