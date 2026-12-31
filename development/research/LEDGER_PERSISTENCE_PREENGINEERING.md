# Information Station Ledger Persistence — Pre-Engineering Review

Date: 2026-12-31
Repository: longwofeng/info-station
Branch: default-test
Status: PRE-ENGINEERING / NO PRODUCTION CHANGES

## Executive decision
Google Drive is backup/archive, not the live SQL database. The service needs a durable transactional primary store before Drive backup can protect the ledger.

Recommended direction: bounded Neon Free PostgreSQL pilot, subject to user approval of an isolated test project; retain SQLite for local/offline tests; use Google Drive for off-site verified backups; use a narrow Google OAuth user grant for personal My Drive, not a standalone service account.

## 1. Render constraints
Render Free web services have ephemeral filesystems. Local SQLite files are lost on redeploy, restart, or spin-down. Free web services cannot attach persistent disks. Render Free PostgreSQL expires 30 days after creation. Therefore neither :memory: nor a file path on the Free web service is a durable primary ledger.
Sources: https://render.com/docs/free ; https://render.com/docs/disks ; https://render.com/docs/deploys

## 2. Primary database candidates
Neon Free: 1 GB/project, 100 CU-hours/project/month, up to 2 CU, scale-to-zero after 5 minutes, 5 GB public transfer/month. PostgreSQL is a natural fit, but cold wake-up and monthly CU/egress limits need measurement. Source: https://neon.com/docs/introduction/plans

Supabase Free: 500 MB database quota; projects can pause after about seven days of low activity. Data remains and can be resumed, but availability is interrupted. Sources: https://supabase.com/kb/faqs/platform/database-only-cost ; https://supabase.com/kb/faqs/platform/free-project-pausing

Render Free PostgreSQL is not suitable as durable primary storage because it expires after 30 days. Paid Render disk + SQLite is a viable alternative but requires paid compute and disk. Source: https://render.com/docs/disks

Recommendation: Neon is the first candidate for an isolated low-traffic pilot if the goal is to keep the Render web service Free. This is not yet a production provider decision. Measure cold start, CU-hours, egress, query latency, and availability before committing.

## 3. Current database compatibility findings
gateway/server.py currently uses one module-level sqlite3.Connection with check_same_thread=False. Core tables are tasks(id TEXT PRIMARY KEY, owner TEXT, spec TEXT, created REAL, run INTEGER), request_events(id INTEGER PRIMARY KEY, ts REAL, payload TEXT, event_id TEXT), and ledger_meta(key TEXT PRIMARY KEY, value TEXT NOT NULL). A unique partial index protects non-NULL request_events.event_id values.

Hourly quota is currently computed by counting tasks created in the preceding hour for an owner/key. The tasks table is operational state, not disposable analytics. Request events are append-only and idempotent by event_id. ledger_meta stores schema_version, ledger_id, and coverage metadata. The approved default quota is 600/hour; do not ask the user again.

PostgreSQL migration requires a small DB adapter, bounded connection pool, explicit transaction boundaries, schema migrations, replacement of SQLite-only INSERT OR IGNORE and glob behavior, and an atomic per-key quota reservation strategy. A read-count-then-insert sequence alone can race under concurrency. Preserve SQLite for local tests and keep API/MCP contracts unchanged.

## 4. Google Drive authentication correction
The current gateway/drive_backup.py assumes a service-account JSON credential and drive.file scope. This is not sufficient for writing into a personal My Drive folder. Google documents that standalone service accounts have no personal Drive storage quota and cannot own files; they must use Shared Drives or OAuth 2.0 on behalf of a human user. Personal Google accounts cannot create Shared Drives.

Recommended path: OAuth 2.0 user authorization with offline access and refresh token, dedicated Info-Station OAuth client, and drive.file scope. Use a Picker-based flow so the user explicitly selects/opens the dedicated Info-Station folder, granting access to that selected item rather than broad drive access. Store client secret and refresh token only in Render Secrets. If the narrow Picker-based grant cannot be implemented, stop and present the exact scope trade-off before requesting broader access.
Sources: https://developers.google.com/workspace/drive/api/guides/about-shareddrives ; https://developers.google.com/workspace/drive/api/guides/api-specific-auth ; https://developers.google.com/identity/protocols/oauth2/service-account

## 5. Drive backup architecture
Live database remains PostgreSQL (or paid-disk SQLite if that option is selected). Drive is not mounted as a database. Create consistent DB snapshots (pg_dump for PostgreSQL or sqlite3.Connection.backup for SQLite), calculate SHA-256/size/schema/ledger identity/counts/coverage, upload resumably, read back and verify, and keep a documented retention policy. Never delete the last known-good backup. Restore only into a fresh isolated database and never overwrite production automatically.

Backup failure must not break API/MCP processing. Do not mark success before remote verification. Same backup ID plus same hash is idempotent; same ID with different content is rejected.

## 6. Existing uploader gaps
The current uploader is a useful starting point but not production-ready:
- Authentication assumes a service account; replace with the narrow OAuth user refresh-token flow for personal My Drive.
- It initializes resumable upload but sends the entire file in one PUT; interrupted chunk/session recovery is not implemented.
- Lookup and upload are not atomic; concurrent workers may create duplicates. Add locking/reconciliation.
- It is SQLite-only; PostgreSQL needs pg_dump and a restore runbook.
- No scheduler, retry queue, retention job, or operational health signal is connected.
- Existing tests use Mock Drive responses and do not validate OAuth, Picker grants, or real Drive API access from Render.

## 7. Implementation sequence
PE-01 Database provider spike: after approval, create an isolated Neon test project; add adapter and PostgreSQL schema/migrations; run SQLite/PostgreSQL test parity; add quota race tests; measure cold start/reconnect/usage.
PE-02 OAuth setup helper: prepare local OAuth + Picker setup; request drive.file only; produce refresh token without printing or committing it; verify list/upload/download; document exact Render Secret names.
PE-03 Backup pipeline: PostgreSQL dump + Drive upload; resumable chunk recovery, retry/backoff, duplicate reconciliation, retention, restore drills.
PE-04 Production readiness: review DB limits, backup recovery point, health checks and rollback. No production deployment or main merge without separate authorization.

## User decisions already established
- Default per-key hourly quota 600: approved; do not ask again.
- P1 management panel may be opened when production cutover is authorized.
- P2 research is paused.
- Preserve existing external API/MCP contract.
- Continue using default-test; do not create branches without prior approval.
- Do not deploy production or modify Render settings/secrets during pre-engineering.

## Current status
RESEARCH_COMPLETE / IMPLEMENTATION_NOT_STARTED. Next safe step is PE-01 in an isolated test database after provider/test-project approval. PE-02 can be prepared as local setup code, but user consent/Picker and Render Secret entry require the user.