"""Write compact, verified reuse telemetry into workflow artifacts."""
import json
import os
from pathlib import Path


def build_stats(root, env):
    root = Path(root)
    frame_only = env.get('FRAME_ONLY') == 'true'
    frame_ok = False
    meta_path = root / 'frames' / 'frame.json'
    frame_path = root / 'frames' / 'frame.png'
    if frame_only and meta_path.is_file() and frame_path.is_file():
        try:
            meta = json.loads(meta_path.read_text())
            frame_ok = (meta.get('status') != 'error' and
                        meta.get('frame_file') == 'frame.png' and
                        frame_path.stat().st_size > 0)
        except (OSError, ValueError):
            pass
    video_reused = (env.get('REUSED') == 'true' or frame_only) and (root / 'video.mp4').is_file()
    return {
        'schema': 1,
        'video_reused': bool(video_reused),
        'ocr_track_reused': env.get('CACHED_OCR') == 'true',
        'speech_track_reused': env.get('CACHED_SPEECH') == 'true',
        'frame_extraction_succeeded': bool(frame_ok),
    }


def write_stats(root, env):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    target = root / 'reuse-stats.json'
    target.write_text(json.dumps(build_stats(root, env), separators=(',', ':')) + '\n')
    return json.loads(target.read_text())


if __name__ == '__main__':
    write_stats(Path(os.getenv('OUTPUT_DIR', 'output')), os.environ)
