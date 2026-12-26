# AI subtitle body fetch — bounded cloud verification

## Verified
- Workflow [51974350041](https://github.com/longwofeng/video-fetcher/actions/runs/51974350041) completed successfully as a job, but application result remains TRACKS_FOUND, not subtitle body success.
- Browser-captured protobuf exposed ai-zh, ai-en and ai-ja track metadata.
- Direct HTTPS GET for each track's returned URL failed at DNS resolution: getaddrinfo ENOTFOUND subtitle.bilibili.com.
- No subtitle cue JSON, timestamped transcript or SRT obtained. No ASR or account credentials used.
- Previous protobuf tree diagnostic run [51974217077](https://github.com/longwofeng/video-fetcher/actions/runs/51974217077) confirmed each track message uses field 3 for language and field 5 for signed URL bytes. The URL value includes control bytes in the path; blindly UTF-8-decoding the field is not a validated URL reconstruction.
- The GitHub job conclusion 'success' means the probe ran; it is not proof of a successful subtitle extraction.

## Next investigation
Resolve whether field 5 is encoded/encrypted and identify the canonical subtitle CDN endpoint through documented open-source implementations. Validate video identity and track association before returning transcript text. Do not guess captions or assume login required.

Status: TRACKS_FOUND / BODY_FETCH_DNS_BLOCKED / NO_TRANSCRIPT.
