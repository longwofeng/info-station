"""P1-C05 reconciliation: verify ownership, quota, admin boundary and real Actions records.

Reuses already completed C05 public test runs. It does not dispatch or download source media again.
"""
import hashlib
import json
import os
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "gateway"))

def random_key():
    return os.urandom(32).hex()

KEY_A, KEY_B, KEY_SHARED, ADMIN = (random_key() for _ in range(4))

def digest_for(key):
    return hashlib.sha256(("Bearer " + key).encode()).hexdigest()

def key_id(key):
    return hashlib.sha256(digest_for(key).encode()).hexdigest()[:24]

os.environ["STATION_PERSON_C05_A"] = KEY_A
os.environ["STATION_PERSON_C05_B"] = KEY_B
os.environ["STATION_GROUP_C05_SHARED"] = KEY_SHARED
os.environ["STATION_ADMIN_KEYS"] = ADMIN
os.environ["STATION_QUOTA_" + key_id(KEY_A)] = "3"
os.environ["STATION_QUOTA_" + key_id(KEY_B)] = "1"
os.environ["STATION_QUOTA_" + key_id(KEY_SHARED)] = "1"
os.environ["STATION_LEDGER_RETENTION_DAYS"] = "90"
_tmp = tempfile.TemporaryDirectory(prefix="p1-c05-reconcile-")
os.environ["STATION_DB"] = str(Path(_tmp.name) / "ledger.sqlite")

import server as station

REPO = "longwofeng/info-station"
VIDEO_URL = "https://www.bilibili.com/video/BV1fxni6XEwD"
ARTICLE_URL = "https://mp.weixin.qq.com/s/DSSO1fizvJhEuJrJlBpEmQ"
RUNS = {
    "video_l1": (52770284582, "video-fetcher.yml", "main"),
    "video_l3": (52770895202, "video-fetcher.yml", "main"),
    "single_frame": (52771399849, "video-fetcher.yml", "default-test"),
    "article_personal": (52771477494, "article-fetcher.yml", "main"),
    "article_shared": (52771596766, "article-fetcher.yml", "main"),
}
REPORT = {"schema": 1, "mode": "reuse_completed_live_runs_no_new_media_dispatch",
          "checks": {}, "runs": {}, "ledger": {}}

def owner(key, member=None):
    digest = digest_for(key)
    if station.credentials[digest] and member:
        return digest + ":" + hashlib.sha256(member.encode()).hexdigest()
    return digest

class Client:
    def __init__(self, key, member=None):
        self.key, self.member = key, member
        self.seq = 0

    def request(self, path, payload=None, method="POST"):
        headers = {"Authorization": "Bearer " + self.key}
        if self.member is not None:
            headers["X-Station-User"] = self.member
        data = json.dumps(payload or {}).encode() if method == "POST" else None
        if data is not None:
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=120) as response:
                raw = response.read()
                return response.status, json.loads(raw) if raw else {}
        except urllib.error.HTTPError as exc:
            raw = exc.read()
            return exc.code, json.loads(raw) if raw else {}

    def tool(self, name, args):
        self.seq += 1
        status, body = self.request("/mcp", {
            "jsonrpc": "2.0", "id": self.seq, "method": "tools/call",
            "params": {"name": name, "arguments": args}})
        assert status == 200 and "error" not in body, (status, body)
        result = body["result"]
        texts = [x["text"] for x in result.get("content", []) if x.get("type") == "text"]
        if not texts:
            parsed = {}
        else:
            try:
                parsed = json.loads(texts[0])
            except json.JSONDecodeError:
                parsed = {"message": texts[0]}
        return parsed, result

    def whoami(self):
        status, body = self.request("/v1/whoami", {})
        assert status == 200, (status, body)
        return body

def gh_json(path):
    req = urllib.request.Request(
        "https://api.github.com/repos/" + REPO + "/" + path,
        headers={"Authorization": "Bearer " + os.environ["GH_TOKEN"],
                 "Accept": "application/vnd.github+json",
                 "X-GitHub-Api-Version": "2022-11-28"})
    with urllib.request.urlopen(req, timeout=60) as response:
        return json.load(response)

def admin_get(route, key=ADMIN):
    req = urllib.request.Request(BASE + "/_admin/v1/" + route,
        headers={"Authorization": "Bearer " + key}, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as exc:
        return exc.code, {}

def expect_error(client, name, args, fragment):
    parsed, raw = client.tool(name, args)
    assert raw.get("isError") is True, raw
    message = parsed.get("message", json.dumps(parsed, ensure_ascii=False))
    assert fragment.lower() in message.lower(), message
    return message

def verify_run(label, run_id, workflow, branch, expected_artifact):
    run = gh_json("actions/runs/" + str(run_id))
    assert run["path"] == ".github/workflows/" + workflow, run
    assert run["head_branch"] == branch and run["event"] == "workflow_dispatch", run
    assert run["status"] == "completed" and run["conclusion"] == "success", run
    artifacts = gh_json("actions/runs/" + str(run_id) + "/artifacts").get("artifacts", [])
    matches = [x for x in artifacts if x["name"] == expected_artifact and not x["expired"]]
    assert len(matches) == 1, (label, artifacts)
    REPORT["runs"][label] = {
        "run_id": run_id, "task": run["display_title"],
        "workflow": workflow, "branch": branch,
        "artifact": expected_artifact, "artifact_id": int(matches[0]["id"]),
        "artifact_expired": False,
    }
    return run["display_title"]

def main():
    global BASE
    # Importing server with fresh keys gives a clean, isolated ledger.
    host = station.BoundedThreadingHTTPServer(("127.0.0.1", 0), station.Handler)
    BASE = "http://127.0.0.1:" + str(host.server_port)
    threading.Thread(target=host.serve_forever, daemon=True).start()
    try:
        a, b = Client(KEY_A), Client(KEY_B)
        alice, bob = Client(KEY_SHARED, "alice"), Client(KEY_SHARED, "bob")
        assert a.whoami()["mode"] == "personal"
        assert b.whoami()["mode"] == "personal"
        assert alice.whoami()["mode"] == "shared"
        assert bob.whoami()["mode"] == "shared"

        # Seed only the task/run associations proven by the preceding live C05 run.
        # This avoids re-dispatching or re-downloading already verified public media.
        oa, ob, os_alice = owner(KEY_A), owner(KEY_B), owner(KEY_SHARED, "alice")
        specs = {
            "video_l1": station.spec_for({"url": VIDEO_URL}),
            "video_l3": station.spec_for({"url": VIDEO_URL, "level": "L3", "start": 1, "seconds": 3}),
            "article_personal": station.spec_for({"url": ARTICLE_URL, "images": True}),
            "article_shared": station.spec_for({"url": ARTICLE_URL, "images": False}),
        }
        task_ids = {}
        for label, (run_id, workflow, branch) in RUNS.items():
            run = gh_json("actions/runs/" + str(run_id))
            assert run["path"] == ".github/workflows/" + workflow
            assert run["head_branch"] == branch and run["conclusion"] == "success"
            task_ids[label] = run["display_title"]
        source_run = RUNS["video_l1"][0]
        frame_spec = dict(url=VIDEO_URL, level="L3", frame_only=True, frame_at=1.0,
                          reuse_run=str(source_run), source_task=task_ids["video_l1"],
                          dispatch_ref="default-test")
        frame_spec = json.dumps(frame_spec, sort_keys=True)
        rows = [
            (task_ids["video_l1"], oa, json.dumps(specs["video_l1"], sort_keys=True), time.time(), RUNS["video_l1"][0]),
            (task_ids["video_l3"], oa, json.dumps(specs["video_l3"], sort_keys=True), time.time(), RUNS["video_l3"][0]),
            (task_ids["single_frame"], oa, frame_spec, time.time(), RUNS["single_frame"][0]),
            (task_ids["article_personal"], ob, json.dumps(specs["article_personal"], sort_keys=True), time.time(), RUNS["article_personal"][0]),
            (task_ids["article_shared"], os_alice, json.dumps(specs["article_shared"], sort_keys=True), time.time(), RUNS["article_shared"][0]),
        ]
        with station.lock, station.db:
            station.db.executemany("insert into tasks values(?,?,?,?,?)", rows)
            station.db.commit()

        # Reconcile existing submissions through the normal MCP submit/status resolver.
        for client, label, args in [
            (a, "video_l1", {"url": VIDEO_URL}),
            (a, "video_l3", {"url": VIDEO_URL, "level": "L3", "start": 1, "seconds": 3}),
            (b, "article_personal", {"url": ARTICLE_URL, "images": True}),
            (alice, "article_shared", {"url": ARTICLE_URL, "images": False}),
        ]:
            parsed, _ = client.tool("submit", args)
            assert parsed["task"] == task_ids[label] and parsed["status"] == "success", parsed
            assert parsed.get("run") == RUNS[label][0], parsed

        # Verify all actual Actions run identities and their unexpired artifacts.
        verify_run("video_l1", RUNS["video_l1"][0], "video-fetcher.yml", "main", "review")
        verify_run("video_l3", RUNS["video_l3"][0], "video-fetcher.yml", "main", "review")
        verify_run("single_frame", RUNS["single_frame"][0], "video-fetcher.yml", "default-test", "review")
        verify_run("article_personal", RUNS["article_personal"][0], "article-fetcher.yml", "main", "article-review")
        verify_run("article_shared", RUNS["article_shared"][0], "article-fetcher.yml", "main", "article-review")

        # Owner boundaries are enforced before artifact lookup; no artifact is re-downloaded.
        expect_error(bob, "overview", {"task": task_ids["article_shared"]}, "unknown task")
        expect_error(b, "overview", {"task": task_ids["video_l1"]}, "unknown task")
        expect_error(alice, "overview", {"task": task_ids["article_personal"]}, "unknown task")
        expect_error(bob, "submit",
                     {"url": VIDEO_URL, "level": "L3", "start": 1, "seconds": 3},
                     "hourly limit")

        # Admin boundary and the current request/task ledger are checked independently.
        no_auth = urllib.request.Request(BASE + "/_admin/v1/summary", method="GET")
        try:
            urllib.request.urlopen(no_auth, timeout=20)
            raise AssertionError("unauthenticated admin request unexpectedly succeeded")
        except urllib.error.HTTPError as exc:
            assert exc.code == 401
        assert admin_get("summary", KEY_A)[0] == 403
        status, summary = admin_get("summary")
        assert status == 200
        status, events = admin_get("events")
        assert status == 200
        status, keys = admin_get("keys")
        assert status == 200
        key_map = {x["key_id"]: x["mode"] for x in keys["keys"]}
        assert key_map == {key_id(KEY_A): "personal", key_id(KEY_B): "personal",
                           key_id(KEY_SHARED): "shared"}, key_map
        counts = summary["tasks_by_key"]
        assert counts[key_id(KEY_A)]["hourly_used"] == 3, counts
        assert counts[key_id(KEY_B)]["hourly_used"] == 1, counts
        assert counts[key_id(KEY_SHARED)]["hourly_used"] == 1, counts
        assert summary["task_count"] == 5, summary
        assert summary["coverage"]["write_failures_since_start"] == 0
        event_keys = {x.get("key_id") for x in events["events"] if x.get("key_id")}
        assert {key_id(KEY_A), key_id(KEY_B), key_id(KEY_SHARED)} <= event_keys, event_keys

        REPORT["identities"] = {
            "personal_a": {"key_id": key_id(KEY_A), "tasks": 3, "hourly_limit": 3},
            "personal_b": {"key_id": key_id(KEY_B), "tasks": 1, "hourly_limit": 1},
            "shared": {"key_id": key_id(KEY_SHARED), "tasks": 1, "hourly_limit": 1,
                       "members": ["alice", "bob"]},
        }
        REPORT["ledger"] = {
            "task_count": summary["task_count"],
            "event_count": summary["coverage"]["event_count"],
            "storage": summary["coverage"]["storage"],
            "write_failures": summary["coverage"]["write_failures_since_start"],
            "per_key_hourly_used": {
                key_id(KEY_A): counts[key_id(KEY_A)]["hourly_used"],
                key_id(KEY_B): counts[key_id(KEY_B)]["hourly_used"],
                key_id(KEY_SHARED): counts[key_id(KEY_SHARED)]["hourly_used"]},
            "admin_event_count": len(events["events"]),
        }
        REPORT["checks"] = {
            "two_independent_personal_keys": "PASS",
            "shared_group_identity_and_member_labels": "PASS",
            "task_owner_isolation_personal_to_personal": "PASS",
            "task_owner_isolation_shared_member_to_member": "PASS",
            "personal_and_shared_quota_accounting": "PASS",
            "shared_quota_cannot_be_split_by_member_label": "PASS",
            "admin_unauthorized_401": "PASS",
            "admin_business_key_403": "PASS",
            "admin_key_200": "PASS",
            "real_actions_run_branch_workflow_artifact_crosscheck": "PASS",
            "no_new_media_workflows_dispatched": "PASS",
        }
        Path("p1-c05-reconcile-report.json").write_text(
            json.dumps(REPORT, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(REPORT, ensure_ascii=False, indent=2), flush=True)
    finally:
        host.shutdown()
        host.server_close()
        _tmp.cleanup()

if __name__ == "__main__":
    main()
