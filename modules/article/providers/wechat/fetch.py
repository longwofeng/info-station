import json
import subprocess
import sys
from pathlib import Path

def main():
    request = json.loads(Path("requests/article.json").read_text(encoding="utf-8"))
    out = Path("article-output")
    out.mkdir(exist_ok=True)
    result = subprocess.run([sys.executable, "third_party/agent-wechat-reader/read_wechat_article.py",
                             request["url"], "--output-dir", str(out), "--quiet"])
    return result.returncode

if __name__ == "__main__":
    raise SystemExit(main())
