import hashlib
import os
import sqlite3
import tempfile
import unittest
from unittest.mock import Mock

from drive_backup import DriveBackupError, DriveBackupUploader, backup_and_upload, upload_snapshot


class FakeResponse:
    def __init__(self, status=200, payload=None, headers=None, body=b""):
        self.status_code = status
        self._payload = payload or {}
        self.headers = headers or {}
        self.text = ""
        self.body = body

    def json(self):
        return self._payload

    def iter_content(self, chunk_size=1024 * 1024):
        for offset in range(0, len(self.body), chunk_size):
            yield self.body[offset:offset + chunk_size]

    def close(self):
        pass


class FakeDrive:
    def __init__(self):
        self.files = {}
        self.next_id = 1
        self.session_url = "https://upload.test/session"

    def get(self, url, **kwargs):
        if url.endswith("/files"):
            wanted = None
            q = kwargs.get("params", {}).get("q", "")
            marker = "value='"
            if marker in q:
                wanted = q.split(marker, 1)[1].split("'", 1)[0]
            found = [dict(id=f["id"], name=f["name"], size=str(len(f["body"])),
                          appProperties=f["appProperties"], parents=f["parents"])
                     for f in self.files.values()
                     if f["appProperties"].get("station_backup_id") == wanted]
            return FakeResponse(payload={"files": found})
        file_id = url.rsplit("/", 1)[-1]
        item = self.files[file_id]
        return FakeResponse(body=item["body"])

    def post(self, url, **kwargs):
        self.pending = kwargs["json"]
        self.pending_headers = kwargs["headers"]
        return FakeResponse(headers={"Location": self.session_url})

    def put(self, url, data, **kwargs):
        body = data.read()
        file_id = str(self.next_id)
        self.next_id += 1
        item = dict(id=file_id, name=self.pending["name"], body=body,
                    appProperties=self.pending["appProperties"],
                    parents=self.pending["parents"])
        self.files[file_id] = item
        return FakeResponse(payload={"id": file_id, "size": str(len(body)),
                                     "appProperties": item["appProperties"]})


def make_snapshot(path):
    db = sqlite3.connect(path)
    db.executescript("""
        CREATE TABLE tasks(id TEXT PRIMARY KEY, owner TEXT, spec TEXT, created REAL, run INTEGER);
        CREATE TABLE request_events(id INTEGER PRIMARY KEY, ts REAL, payload TEXT, event_id TEXT);
        CREATE UNIQUE INDEX request_events_event_id ON request_events(event_id) WHERE event_id IS NOT NULL;
        CREATE TABLE ledger_meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
        INSERT INTO ledger_meta VALUES('schema_version','2');
        INSERT INTO ledger_meta VALUES('ledger_id','unit-test-ledger');
        INSERT INTO ledger_meta VALUES('coverage_start','1');
        INSERT INTO ledger_meta VALUES('coverage_reason','unit_test');
        INSERT INTO tasks VALUES('task-1','owner-hash','{}',1,1);
        INSERT INTO request_events VALUES(1,1,'{}','event-1');
    """)
    db.commit()
    db.close()


class DriveBackupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.snapshot = os.path.join(self.tmp.name, "snapshot.sqlite")
        make_snapshot(self.snapshot)
        self.drive = FakeDrive()
        self.uploader = DriveBackupUploader(self.drive, "folder-id-123456789")

    def tearDown(self):
        self.tmp.cleanup()

    def test_upload_verifies_remote_bytes_and_metadata(self):
        result = self.uploader.upload(self.snapshot)
        with open(self.snapshot, "rb") as stream:
            expected = hashlib.sha256(stream.read()).hexdigest()
        self.assertEqual(result["status"], "uploaded")
        self.assertTrue(result["verified"])
        self.assertEqual(result["sha256"], expected)
        self.assertEqual(result["ledger"]["task_count"], 1)
        self.assertEqual(result["ledger"]["event_count"], 1)
        self.assertEqual(len(self.drive.files), 1)

    def test_retry_is_idempotent_and_does_not_create_duplicate(self):
        first = self.uploader.upload(self.snapshot, backup_id="retry-test-0001")
        second = self.uploader.upload(self.snapshot, backup_id="retry-test-0001")
        self.assertEqual(first["file_id"], second["file_id"])
        self.assertEqual(second["status"], "already_present")
        self.assertEqual(len(self.drive.files), 1)

    def test_same_backup_id_with_changed_snapshot_is_rejected(self):
        self.uploader.upload(self.snapshot, backup_id="fixed-backup-id")
        with open(self.snapshot, "ab") as stream:
            stream.write(b"changed")
        with self.assertRaisesRegex(DriveBackupError, "different content"):
            self.uploader.upload(self.snapshot, backup_id="fixed-backup-id")

    def test_readback_hash_mismatch_is_rejected(self):
        original = self.drive.get
        def corrupt(url, **kwargs):
            response = original(url, **kwargs)
            if not url.endswith("/files"):
                response.body = b"corrupt"
            return response
        self.drive.get = corrupt
        with self.assertRaisesRegex(DriveBackupError, "read-back verification mismatch"):
            self.uploader.upload(self.snapshot)

    def test_missing_server_credentials_fail_closed(self):
        with self.assertRaisesRegex(DriveBackupError, "STATION_DRIVE_FOLDER_ID"):
            upload_snapshot(self.snapshot, env={})

    def test_backup_and_upload_creates_consistent_snapshot_from_source_database(self):
        import shutil
        source = os.path.join(self.tmp.name, "source.sqlite")
        shutil.copyfile(self.snapshot, source)
        result = backup_and_upload(
            source,
            env={"STATION_DRIVE_FOLDER_ID": "folder-id-123456789",
                 "STATION_DRIVE_SERVICE_ACCOUNT_JSON": "test-only"},
            session=self.drive)
        self.assertEqual(result["status"], "uploaded")
        self.assertTrue(result["verified"])
        self.assertEqual(result["ledger"]["ledger_id"], "unit-test-ledger")
        self.assertEqual(len(self.drive.files), 1)

    def test_upload_rejects_invalid_sqlite_snapshot(self):
        with open(self.snapshot, "wb") as stream:
            stream.write(b"not sqlite")
        with self.assertRaises(Exception):
            self.uploader.upload(self.snapshot)


if __name__ == "__main__":
    unittest.main()
