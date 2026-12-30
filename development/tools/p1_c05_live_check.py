"""P1-C05 live MCP integration using isolated ephemeral business/admin keys."""
import base64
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

# Generate isolated test-only credentials; never read or print production credentials.
def random_key():
    return os.urandom(32).hex()

PERSONAL_A = random_key()
PERSONAL_B = random_key()
SHARED = random_key()
ADMIN = random_key()

def internal_key_id(key):
    digest = hashlib.sha256(("Bearer " + key).encode()).hexdigest()
    return hashlib.sha256(digest.encode()).hexdigest()[:24]

os.environ["STATION_PERSON_C05_A"] = PERSONAL_A
os.environ["STATION_PERSON_C05_B"] = PERSONAL_B
os.environ["STATION_GROUP_C05_SHARED"] = SHARED
os.environ["STATION_ADMIN_KEYS"] = ADMIN
os.environ["STATION_QUOTA_" + internal_key_id(PERSONAL_A)] = "3"
os.environ["STATION_QUOTA_" + internal_key_id(PERSONAL_B)] = "1"
os.environ["STATION_QUOTA_" + internal_key_id(SHARED)] = "1"
os.environ["STATION_LEDGER_RETENTION_DAYS"] = "90"
_tmp = tempfile.TemporaryDirectory(prefix="p1-c05-ledger-")
os.environ["STATION_DB"] = str(Path(_tmp.name) / "c05.sqlite")

import server as station

REPO = "longwofeng/info-station"
VIDEO_URL = "https://www.bilibili.com/video/BV1fxni6XEwD"
ARTICLE_URL = "https://mp.weixin.qq.com/s/DSSO1fizvJhEuJrJlBpEmQ"
COUNTER = 0
REPORT = {
    "schema": 1,
    "scope": "ephemeral_test_keys_only",
    "assets": {"video": "public_bilibili_fixture", "article": "public_wechat_fixture"},
    "identities": {},
    "tasks": {},
    "workflow_runs": [],
    "ledger": {},
    "checks": {},
}

class Client:
    def __init__(self, key, member=None):
        self.key = key
        self.member = member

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

    def tool(self, name, arguments):
        global COUNTER
        COUNTER += 1
        status, body = self.request("/mcp", {
            "jsonrpc": "2.0", "id": COUNTER, "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        })
        assert status == 200, (name, status, body)
        assert "error" not in body, (name, body)
        result = body["result"]
        text_parts = [x["text"] for x in result.get("content", []) if x.get("type") == "text"]
        if not text_parts:
            parsed = {}
        else:
            try:
                parsed = json.loads(text_parts[0])
            except json.JSONDecodeError:
                # MCP tool errors may be plain text (for example, "unknown task").
                parsed = {"message": text_parts[0]}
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
                 "X-GitHub-Api-Version": "2022-11-28"},
    )
    with urllib.request.urlopen(req, timeout=60) as response:
        return json.load(response)

def admin_get(route, key=ADMIN):
    req = urllib.request.Request(
        BASE + "/_admin/v1/" + route,
        headers={"Authorization": "Bearer " + key},
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as exc:
        return exc.code, {}

def wait_task(client, task, timeout=2400):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        state, _ = client.tool("status", {"task": task, "wait": 45})
        if "artifacts" in state:
            assert state["status"] == "success", state
            return state
        if state.get("status") in ("failure", "cancelled", "timed_out",
                                   "artifact_missing", "artifact_expired",
                                   "dispatch_unknown"):
            raise RuntimeError("Task did not complete: " + json.dumps(state))
        print("C05 task waiting:", task[:20], state.get("status"), flush=True)
        time.sleep(2)
    raise TimeoutError("Task timeout: " + task[:20])

def verify_run(task, state, expected_workflow, expected_branch="main"):
    run_id = int(state["run"])
    run = gh_json("actions/runs/" + str(run_id))
    assert run["display_title"] == task, run
    assert run["path"] == ".github/workflows/" + expected_workflow, run
    assert run["head_branch"] == expected_branch, run
    assert run["event"] == "workflow_dispatch", run
    assert run["status"] == "completed" and run["conclusion"] == "success", run
    artifact_doc = gh_json("actions/runs/" + str(run_id) + "/artifacts")
    actual = {x["name"]: x for x in artifact_doc.get("artifacts", []) if not x["expired"]}
    for name, artifact_id in state.get("artifacts", {}).items():
        assert name in actual and int(actual[name]["id"]) == int(artifact_id), (name, artifact_id, actual)
    item = {"task": task[:20], "run_id": run_id, "branch": run["head_branch"],
            "workflow": expected_workflow, "artifacts": {
                name: int(actual[name]["id"]) for name in state.get("artifacts", {})}}
    REPORT["workflow_runs"].append(item)
    return item

def submit_and_wait(client, args, workflow, branch="main"):
    result, _ = client.tool("submit", args)
    task = result["task"]
    state = wait_task(client, task)
    run = verify_run(task, state, workflow, branch)
    REPORT["tasks"][workflow + "_" + str(len(REPORT["tasks"]) + 1)] = {
        "task": task[:20], "status": state["status"], "run_id": int(state["run"]),
        "artifacts": sorted(state.get("artifacts", {}))}
    return task, state, run

def expect_tool_error(client, name, args, fragment):
    parsed, raw = client.tool(name, args)
    assert raw.get("isError") is True, raw
    message = json.dumps(parsed, ensure_ascii=False).lower()
    assert fragment.lower() in message, message
    return message

def main():
    global BASE
    host = station.BoundedThreadingHTTPServer(("127.0.0.1", 0), station.Handler)
    BASE = "http://127.0.0.1:" + str(host.server_port)
    thread = threading.Thread(target=host.serve_forever, daemon=True)
    thread.start()
    try:
        a = Client(PERSONAL_A)
        b = Client(PERSONAL_B)
        alice = Client(SHARED, "alice")
        bob = Client(SHARED, "bob")

        # MCP handshake and identity modes are checked over the actual HTTP transport.
        for client in (a, b, alice, bob):
            _, init = client.request("/mcp", {
                "jsonrpc": "2.0", "id": 1, "method": "initialize",
                "params": {"protocolVersion": "2025-06-18"},
            })
            assert init["result"]["serverInfo"]["name"] == "info-station"
        assert a.whoami()["mode"] == "personal"
        assert b.whoami()["mode"] == "personal"
        assert alice.whoami()["mode"] == "shared" and alice.whoami()["member"] == "alice"
        assert bob.whoami()["mode"] == "shared" and bob.whoami()["member"] == "bob"
        REPORT["identities"] = {
            "personal_a": {"mode": "personal", "key_id": internal_key_id(PERSONAL_A)},
            "personal_b": {"mode": "personal", "key_id": internal_key_id(PERSONAL_B)},
            "shared": {"mode": "shared", "key_id": internal_key_id(SHARED),
                       "members_tested": ["alice", "bob"]},
        }

        # Personal A: L1 quick read, L3 same-video supplement, then one HD frame
        # from the already fetched source artifact (frame-only workflow).
        video_task, video_state, _ = submit_and_wait(
            a, {"url": VIDEO_URL}, "video-fetcher.yml")
        overview, overview_raw = a.tool("overview", {"task": video_task})
        assert overview.get("text") and isinstance(overview["text"], dict), overview
        assert len(overview_raw.get("content", [])) >= 1
        first_read = a.tool("list", {"task": video_task})
        assert first_read[0].get("files"), first_read[0]
        # Read a small text metadata/subtitle file when one is present.
        names = [x["file"] for x in first_read[0]["files"]]
        text_file = next((x for x in names if x.endswith((".srt", ".json", ".txt"))), None)
        if text_file:
            read_result, _ = a.tool("read", {"task": video_task, "file": text_file})
            assert "data" in read_result or "text" in read_result, read_result
        duplicate, _ = a.tool("submit", {"url": VIDEO_URL})
        assert duplicate["task"] == video_task, duplicate

        l3_task, l3_state, _ = submit_and_wait(
            a, {"url": VIDEO_URL, "level": "L3", "start": 1, "seconds": 3},
            "video-fetcher.yml")
        l3_overview, _ = a.tool("overview", {"task": l3_task})
        assert l3_overview.get("text") is not None, l3_overview
        l3_files, _ = a.tool("list", {"task": l3_task, "start": 1, "end": 4})
        assert l3_files.get("files"), l3_files

        frame_result = None
        deadline = time.monotonic() + 1200
        while time.monotonic() < deadline:
            frame_result, frame_raw = a.tool("frame", {"task": video_task, "time": 1.0, "wait": 45})
            if frame_result.get("status") == "success":
                break
            if frame_result.get("status") in ("frame_error", "source_unavailable", "failure",
                                               "dispatch_unknown", "cancelled"):
                raise RuntimeError("Frame extraction failed: " + json.dumps(frame_result))
            print("C05 frame waiting:", frame_result.get("status"), flush=True)
        assert frame_result and frame_result.get("status") == "success", frame_result
        assert frame_result.get("frame_bytes", 0) > 0 and frame_result.get("frame_run"), frame_result
        frame_run = gh_json("actions/runs/" + str(frame_result["frame_run"]))
        assert frame_run["display_title"] == frame_result["task"]
        assert frame_run["path"] == ".github/workflows/video-fetcher.yml"
        assert frame_run["head_branch"] == "default-test"
        assert frame_run["event"] == "workflow_dispatch"
        assert frame_run["conclusion"] == "success"
        frame_artifacts = gh_json("actions/runs/" + str(frame_result["frame_run"]) + "/artifacts")
        frame_rows = [x for x in frame_artifacts.get("artifacts", [])
                      if x["name"] == "review" and not x["expired"]]
        assert len(frame_rows) == 1
        REPORT["workflow_runs"].append({
            "task": frame_result["task"][:20], "run_id": int(frame_result["frame_run"]),
            "branch": "default-test", "workflow": "video-fetcher.yml",
            "artifacts": {"review": int(frame_rows[0]["id"])},
            "frame_bytes": int(frame_result["frame_bytes"]),
        })
        REPORT["tasks"]["single_frame"] = {
            "task": frame_result["task"][:20], "status": "success",
            "source_task": video_task[:20], "source_run": int(frame_result["source_run"]),
            "frame_run": int(frame_result["frame_run"]), "frame_bytes": int(frame_result["frame_bytes"])}

        # Personal B: article body and a real image block.
        article_task, article_state, _ = submit_and_wait(
            b, {"url": ARTICLE_URL, "images": True}, "article-fetcher.yml")
        article_overview, article_raw = b.tool("overview", {"task": article_task})
        article_text = article_overview.get("text", {}).get("article.md", "")
        assert article_text.strip(), "article body missing"
        article_files, _ = b.tool("list", {"task": article_task})
        image_path = next((x["file"] for x in article_files.get("files", [])
                           if x.get("mime", "").startswith("image/")), None)
        assert image_path, "article image missing"
        image_result, image_raw = b.tool("image", {"task": article_task, "file": image_path})
        assert any(x.get("type") == "image" for x in image_raw.get("content", [])), image_result
        article_read, _ = b.tool("read", {"task": article_task, "file": "article.md"})
        assert article_read.get("text") or article_read.get("data"), article_read

        # Shared group: alice can read her task; bob cannot. Quota is group-wide,
        # so bob's different L3 submission is rejected after alice uses the one slot.
        shared_task, shared_state, _ = submit_and_wait(
            alice, {"url": ARTICLE_URL, "images": False}, "article-fetcher.yml")
        expect_tool_error(bob, "overview", {"task": shared_task}, "unknown task")
        expect_tool_error(bob, "submit",
                          {"url": VIDEO_URL, "level": "L3", "start": 1, "seconds": 3},
                          "hourly limit")
        expect_tool_error(b, "overview", {"task": video_task}, "unknown task")

        # Admin boundary: unauthenticated=401, business credential=403, admin=200.
        no_auth = urllib.request.Request(BASE + "/_admin/v1/summary", method="GET")
        try:
            urllib.request.urlopen(no_auth, timeout=20)
            raise AssertionError("unauthenticated admin request unexpectedly succeeded")
        except urllib.error.HTTPError as exc:
            assert exc.code == 401, exc.code
        assert admin_get("summary", PERSONAL_A)[0] == 403
        status, summary = admin_get("summary")
        assert status == 200, status
        status, event_doc = admin_get("events")
        assert status == 200, status
        status, key_doc = admin_get("keys")
        assert status == 200, status

        keys_by_id = {x["key_id"]: x for x in key_doc["keys"]}
        assert len(keys_by_id) == 3, keys_by_id
        assert keys_by_id[internal_key_id(PERSONAL_A)]["mode"] == "personal"
        assert keys_by_id[internal_key_id(PERSONAL_B)]["mode"] == "personal"
        assert keys_by_id[internal_key_id(SHARED)]["mode"] == "shared"
        counts = summary["tasks_by_key"]
        assert counts[internal_key_id(PERSONAL_A)]["hourly_used"] == 3, counts
        assert counts[internal_key_id(PERSONAL_B)]["hourly_used"] == 1, counts
        assert counts[internal_key_id(SHARED)]["hourly_used"] == 1, counts
        events = event_doc["events"]
        assert summary["task_count"] == 5, summary
        assert summary["coverage"]["event_count"] >= len(events) > 0
        assert summary["coverage"]["write_failures_since_start"] == 0
        assert all(x.get("key_id") != "Bearer " + PERSONAL_A for x in events)
        event_key_ids = {x.get("key_id") for x in events if x.get("key_id")}
        assert {internal_key_id(PERSONAL_A), internal_key_id(PERSONAL_B),
                internal_key_id(SHARED)} <= event_key_ids, event_key_ids
        assert sum(int(x.get("artifact_zip_downloads", 0)) for x in events) > 0
        assert sum(int(x.get("artifact_zip_download_bytes", 0)) for x in events) > 0
        assert sum(int(x.get("artifact_cache_hits", 0)) for x in events) > 0
        assert sum(int(x.get("response_bytes", 0)) for x in events) > 0
        REPORT["ledger"] = {
            "event_count": int(summary["coverage"]["event_count"]),
            "task_count": int(summary["task_count"]),
            "storage": summary["coverage"]["storage"],
            "write_failures": int(summary["coverage"]["write_failures_since_start"]),
            "per_key_hourly_used": {
                internal_key_id(PERSONAL_A): counts[internal_key_id(PERSONAL_A)]["hourly_used"],
                internal_key_id(PERSONAL_B): counts[internal_key_id(PERSONAL_B)]["hourly_used"],
                internal_key_id(SHARED): counts[internal_key_id(SHARED)]["hourly_used"],
            },
            "artifact_zip_downloads": sum(int(x.get("artifact_zip_downloads", 0)) for x in events),
            "artifact_zip_download_bytes": sum(int(x.get("artifact_zip_download_bytes", 0)) for x in events),
            "artifact_cache_hits": sum(int(x.get("artifact_cache_hits", 0)) for x in events),
            "downstream_response_bytes": sum(int(x.get("response_bytes", 0)) for x in events),
        }
        REPORT["checks"] = {
            "mcp_http_client": "PASS",
            "personal_key_isolation": "PASS",
            "shared_member_task_isolation": "PASS",
            "admin_unauthorized_401": "PASS",
            "admin_business_key_403": "PASS",
            "admin_key_200": "PASS",
            "personal_and_shared_quotas": "PASS",
            "video_l1_continuous_read": "PASS",
            "same_video_l3_reuse_read": "PASS",
            "high_definition_single_frame": "PASS",
            "wechat_article_body_and_image": "PASS",
            "github_run_and_artifact_crosscheck": "PASS",
            "upstream_download_cache_and_downstream_bytes": "PASS",
        }
        print(json.dumps(REPORT, ensure_ascii=False, indent=2), flush=True)
        Path("p1-c05-report.json").write_text(
            json.dumps(REPORT, ensure_ascii=False, indent=2), encoding="utf-8")
    finally:
        host.shutdown()
        host.server_close()
        _tmp.cleanup()

if __name__ == "__main__":
    main()
