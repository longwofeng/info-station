import json,os
from pathlib import Path
os.environ.setdefault('STATION_KEYS','a'*32)
os.environ.setdefault('STATION_ADMIN_KEYS','z'*32)
import server as s
handler=s.Handler.__new__(s.Handler)
result=handler.admin_payload('resources',{},'d06-actions-readonly')
assert result['process']['rss_bytes'] is not None
assert result['local_storage']['filesystem_free_bytes'] is not None
assert result['ledger']['event_count']>=0
# Render usage must remain explicitly unavailable until a verifiable platform metrics source is connected.
assert result['render']['usage_metrics_available'] is False
Path('d06-live-evidence').mkdir(exist_ok=True)
Path('d06-live-evidence/result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
print(json.dumps({
 'process_rss_bytes':result['process']['rss_bytes'],
 'process_uptime_seconds':result['process']['uptime_seconds'],
 'filesystem_free_bytes':result['local_storage']['filesystem_free_bytes'],
 'artifact_cache_entries':result['local_storage']['cache_entries'],
 'actions_available':result['github_actions']['available'],
 'actions_sampled_runs':result['github_actions'].get('sampled_runs'),
 'actions_duration_seconds':result['github_actions'].get('completed_duration_seconds'),
 'artifacts_available':result['github_artifacts']['available'],
 'artifacts_valid_bytes':result['github_artifacts'].get('valid_bytes'),
 'render_usage_metrics_available':False,
 'render_note':result['render']['note']
},ensure_ascii=False))
