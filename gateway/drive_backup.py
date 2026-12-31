"""Google Drive backup transport for Info Station SQLite snapshots.

The active SQLite database remains local. This module only uploads verified
snapshots and never makes Drive files part of a live SQLite connection.
"""
import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
from datetime import datetime, timezone
from urllib.parse import urlencode

DRIVE_API = "https://www.googleapis.com/drive/v3"
DRIVE_UPLOAD_API = "https://www.googleapis.com/upload/drive/v3"
DRIVE_FILE_SCOPE = "https://www.googleapis.com/auth/drive.file"
CHUNK_SIZE = 1024 * 1024


class DriveBackupError(RuntimeError):
    pass


def _sha256_file(path):
    digest = hashlib.sha256()
    size = 0
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(CHUNK_SIZE), b""):
            digest.update(chunk)
            size += len(chunk)
    return digest.hexdigest(), size


def build_authorized_session(service_account_json):
    """Build a service-account session; credentials are read only from env."""
    try:
        from google.oauth2 import service_account
        from google.auth.transport.requests import AuthorizedSession
        info = json.loads(service_account_json)
        credentials = service_account.Credentials.from_service_account_info(
            info, scopes=[DRIVE_FILE_SCOPE])
        return AuthorizedSession(credentials)
    except Exception as exc:
        raise DriveBackupError("Unable to initialize Google Drive credentials") from exc


def _checked(response, operation):
    if response.status_code < 200 or response.status_code >= 300:
        detail = getattr(response, "text", "")[:500]
        raise DriveBackupError(
            "{} failed (HTTP {}): {}".format(operation, response.status_code, detail))
    return response


class DriveBackupUploader:
    def __init__(self, session, folder_id, timeout=60):
        if not isinstance(folder_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{10,}", folder_id):
            raise ValueError("A valid dedicated Google Drive folder ID is required")
        self.session = session
        self.folder_id = folder_id
        self.timeout = timeout

    def _find_existing(self, backup_id):
        # appProperties are private to this API integration, avoiding filename-only identity.
        query = "'{}' in parents and trashed=false and appProperties has {{ key='station_backup_id' and value='{}' }}".format(
            self.folder_id, backup_id)
        response = _checked(self.session.get(
            DRIVE_API + "/files",
            params={"q": query, "fields": "files(id,name,size,appProperties,parents)",
                    "pageSize": 10, "supportsAllDrives": "true",
                    "includeItemsFromAllDrives": "true"},
            timeout=self.timeout), "Drive backup lookup")
        files = response.json().get("files", [])
        if len(files) > 1:
            raise DriveBackupError("Multiple Drive files claim the same backup_id")
        return files[0] if files else None

    def _verify_remote(self, file_id, expected_sha, expected_size):
        response = _checked(self.session.get(
            DRIVE_API + "/files/" + file_id,
            params={"alt": "media", "supportsAllDrives": "true"},
            stream=True, timeout=self.timeout), "Drive backup read-back")
        digest = hashlib.sha256()
        size = 0
        try:
            for chunk in response.iter_content(chunk_size=CHUNK_SIZE):
                if chunk:
                    digest.update(chunk)
                    size += len(chunk)
        finally:
            close = getattr(response, "close", None)
            if close:
                close()
        actual_sha = digest.hexdigest()
        if size != expected_size or actual_sha != expected_sha:
            raise DriveBackupError("Drive read-back verification mismatch")
        return {"verified": True, "size_bytes": size, "sha256": actual_sha}

    def upload(self, snapshot_path, backup_id=None):
        if not os.path.isfile(snapshot_path):
            raise FileNotFoundError(snapshot_path)
        from ledger_backup import integrity
        report = integrity(snapshot_path)
        if report.get("integrity") != "ok" or not report.get("ledger_id"):
            raise DriveBackupError("Snapshot integrity or ledger identity is invalid")
        sha, size = _sha256_file(snapshot_path)
        backup_id = backup_id or hashlib.sha256(
            (str(report["ledger_id"]) + ":" + sha).encode("utf-8")).hexdigest()[:32]
        if not re.fullmatch(r"[A-Za-z0-9_-]{8,80}", backup_id):
            raise ValueError("backup_id must be 8-80 URL-safe characters")

        existing = self._find_existing(backup_id)
        if existing:
            props = existing.get("appProperties", {})
            if props.get("sha256") != sha or int(existing.get("size", -1)) != size:
                raise DriveBackupError("backup_id already exists with different content")
            verified = self._verify_remote(existing["id"], sha, size)
            return {"status": "already_present", "file_id": existing["id"],
                    "backup_id": backup_id, **verified, "ledger": report}

        created_at = datetime.now(timezone.utc).isoformat()
        name = "info-station-ledger-{}-{}.sqlite".format(
            re.sub(r"[^A-Za-z0-9_-]", "_", str(report["ledger_id"]))[:48], backup_id)
        metadata = {
            "name": name,
            "mimeType": "application/vnd.sqlite3",
            "parents": [self.folder_id],
            "appProperties": {
                "station_backup_id": backup_id,
                "sha256": sha,
                "ledger_id": str(report["ledger_id"]),
                "schema_version": str(report.get("schema_version") or ""),
                "event_count": str(report["event_count"]),
                "task_count": str(report["task_count"]),
                "created_at": created_at,
            },
        }
        start = _checked(self.session.post(
            DRIVE_UPLOAD_API + "/files",
            params={"uploadType": "resumable", "supportsAllDrives": "true",
                    "fields": "id,name,size,appProperties,parents"},
            json=metadata,
            headers={"X-Upload-Content-Type": "application/vnd.sqlite3",
                     "X-Upload-Content-Length": str(size)},
            timeout=self.timeout), "Drive resumable upload initialization")
        location = start.headers.get("Location")
        if not location:
            raise DriveBackupError("Drive did not return a resumable upload URL")
        with open(snapshot_path, "rb") as stream:
            uploaded = _checked(self.session.put(
                location, data=stream,
                headers={"Content-Type": "application/vnd.sqlite3",
                         "Content-Length": str(size)},
                timeout=max(self.timeout, 300)), "Drive snapshot upload").json()
        file_id = uploaded.get("id")
        if not file_id:
            raise DriveBackupError("Drive upload response omitted file ID")
        if int(uploaded.get("size", -1)) != size:
            raise DriveBackupError("Drive upload size does not match local snapshot")
        remote_props = uploaded.get("appProperties", {})
        if remote_props.get("sha256") != sha or remote_props.get("station_backup_id") != backup_id:
            raise DriveBackupError("Drive upload metadata does not match local snapshot")
        verified = self._verify_remote(file_id, sha, size)
        return {"status": "uploaded", "file_id": file_id, "name": name,
                "backup_id": backup_id, **verified, "ledger": report}


def upload_snapshot(snapshot_path, env=None, session=None):
    env = os.environ if env is None else env
    folder_id = env.get("STATION_DRIVE_FOLDER_ID", "").strip()
    service_json = env.get("STATION_DRIVE_SERVICE_ACCOUNT_JSON", "").strip()
    if not folder_id or not service_json:
        raise DriveBackupError(
            "STATION_DRIVE_FOLDER_ID and STATION_DRIVE_SERVICE_ACCOUNT_JSON are required")
    if session is None:
        session = build_authorized_session(service_json)
    return DriveBackupUploader(session, folder_id).upload(snapshot_path)


def backup_and_upload(source_db_path, env=None, session=None):
    """Create a consistent SQLite snapshot, upload it, then remove the local temp copy."""
    from ledger_backup import backup
    with tempfile.TemporaryDirectory(prefix="station-drive-backup-") as temp_dir:
        snapshot_path = os.path.join(temp_dir, "ledger-snapshot.sqlite")
        backup(source_db_path, snapshot_path)
        return upload_snapshot(snapshot_path, env=env, session=session)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", help="Configured file-backed SQLite database path")
    args = parser.parse_args()
    try:
        result = backup_and_upload(args.database)
    except Exception as exc:
        print("Drive backup failed: {}".format(exc), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
