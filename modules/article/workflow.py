import json
from pathlib import Path
from providers.wechat.fetch import fetch
from reading.images import organize

def main():
    request = json.loads(Path("requests/article.json").read_text(encoding="utf-8"))
    out = Path("article-output")
    out.mkdir(exist_ok=True)
    if type(request.get("images",False)) is not bool:
        raise ValueError("images must be boolean")
    rc = fetch(request["url"],out)
    if rc:
        return rc
    manifest = organize(out,request.get("images",False))
    meta = json.loads((out/"article.json").read_text(encoding="utf-8"))
    meta.update(content_path="article.md",raw_path="raw.html",trace_path="trace.json",
                image_manifest="images.json",images_downloaded=sum(i["status"]=="downloaded" for i in manifest))
    (out/"article.json").write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding="utf-8")
    print("Article OK; images:",meta["images_downloaded"],"/",len(manifest))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
