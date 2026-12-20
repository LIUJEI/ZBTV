#!/usr/bin/env python3
"""抓取 EPG 节目单并本地化到 epg/epg.xml，供 TVBox 订阅使用。"""

import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONF = ROOT / "epg" / "epg_sources.json"
OUT = ROOT / "epg" / "epg.xml"
UA = "okhttp/3.15"


def main():
    cfg = json.loads(CONF.read_text(encoding="utf-8"))
    url = cfg.get("primary")
    if not url:
        print("epg_sources.json 缺少 primary")
        return 1

    print(f"拉取 {url}")
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = resp.read()

    if b"<tv" not in data[:2000]:
        print("返回内容不是 EPG XML，放弃写入")
        return 1

    OUT.write_bytes(data)
    print(f"已更新 {OUT.relative_to(ROOT)}（{len(data) / 1024:.0f} KB）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
