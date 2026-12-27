#!/usr/bin/env python3
"""合并 sources/ 下的直播源，去重后生成 live/live.txt。"""
import re
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT / "sources"
OUT_TXT = ROOT / "live" / "live.txt"


def parse_txt(text):
    """解析 TVBox txt：分类行以 ,#genre# 结尾，频道行是 名称,地址。"""
    groups, current = [], "其他"
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.endswith(",#genre#"):
            current = line[: -len(",#genre#")].strip() or "其他"
            continue
        parts = line.split(",", 1)
        if len(parts) != 2:
            continue
        name, url = parts[0].strip(), parts[1].strip()
        if name and url:
            groups.append((current, name, url))
    return groups


def parse_m3u(text):
    """解析 m3u：EXTINF 的 group-title 作分类，tvg-name 或末尾逗号后文字作频道名。"""
    groups, pending = [], None
    for raw in text.splitlines():
        line = raw.strip()
        if line.upper().startswith("#EXTINF"):
            grp = re.search(r'group-title="([^"]*)"', line)
            tvg = re.search(r'tvg-name="([^"]*)"', line)
            tail = line.rsplit(",", 1)[-1].strip()
            pending = ((grp.group(1) if grp else "其他").strip() or "其他",
                       (tvg.group(1) if tvg else tail).strip() or tail)
        elif line and not line.startswith("#") and pending:
            groups.append((pending[0], pending[1], line))
            pending = None
    return groups


def load_sources():
    items = []
    if not SRC_DIR.is_dir():
        SRC_DIR.mkdir(parents=True, exist_ok=True)
    for f in sorted(SRC_DIR.iterdir()):
        if f.suffix.lower() not in (".txt", ".m3u", ".m3u8"):
            continue
        # utf-8-sig 兼容记事本保存的带 BOM 文件
        text = f.read_text(encoding="utf-8-sig", errors="ignore")
        got = parse_m3u(text) if f.suffix.lower() in (".m3u", ".m3u8") else parse_txt(text)
        print(f"  {f.name}: {len(got)} 条")
        items.extend(got)
    return items


def dedupe(items):
    """全局按地址去重，保留同名频道的多条线路，按首次出现顺序输出。"""
    seen_url, out = set(), []
    for grp, name, url in items:
        if url in seen_url:
            continue
        seen_url.add(url)
        out.append((grp, name, url))
    return out


def group_items(items):
    order, by_grp = [], {}
    for grp, name, url in items:
        if grp not in by_grp:
            order.append(grp)
            by_grp[grp] = []
        by_grp[grp].append((name, url))
    return order, by_grp


def write_outputs(items):
    order, by_grp = group_items(items)
    txt = ["# ZBTV 主直播源（由 scripts/build.py 自动生成，勿手改）", ""]
    for grp in order:
        txt.append(f"{grp},#genre#")
        for name, url in by_grp[grp]:
            txt.append(f"{name},{url}")
        txt.append("")
    OUT_TXT.write_text("\n".join(txt), encoding="utf-8")
    print(f"输出 {OUT_TXT.relative_to(ROOT)}：{len(items)} 条，{len(order)} 个分类")


def main():
    print(f"扫描 {SRC_DIR}")
    items = load_sources()
    if not items:
        print("sources/ 下没有可用条目，请先放入 .txt 或 .m3u 源文件")
        return 1
    items = dedupe(items)
    write_outputs(items)
    return 0


if __name__ == "__main__":
    sys.exit(main())
