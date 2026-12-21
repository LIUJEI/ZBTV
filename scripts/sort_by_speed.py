#!/usr/bin/env python3
"""按实测速度排序指定分类的频道线路，每个频道保留最快的 N 条。

测速口径：TCP 建连 + 读到 HTTP 首包数据的耗时，读不到数据视为不可用。
地址末尾的 $线路名 标注会在测速时去掉，输出时保留原样。
"""

import argparse
import concurrent.futures as cf
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build import parse_txt  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SRC = ROOT / "sources" / "yyzb.txt"
UA = "okhttp/3.15"


def probe(item, timeout):
    grp, name, url = item
    real = url.split("$")[0]
    start = time.time()
    try:
        req = urllib.request.Request(real, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            resp.read(2048)
        return item, time.time() - start
    except Exception:
        return item, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=str(DEFAULT_SRC))
    ap.add_argument("--out", default=None, help="输出文件，默认覆盖 --src")
    ap.add_argument("--group", default="📡IPV4频道", help="要处理的分类名")
    ap.add_argument("--top", type=int, default=3)
    ap.add_argument("--workers", type=int, default=64)
    ap.add_argument("--timeout", type=float, default=3.0)
    args = ap.parse_args()

    src, out = Path(args.src), Path(args.out or args.src)
    items = parse_txt(src.read_text(encoding="utf-8-sig"))
    target = [x for x in items if x[0] == args.group]
    if not target:
        print(f"分类 {args.group} 没有条目")
        return 1

    print(f"{args.group}：{len(target)} 条，并发 {args.workers}，超时 {args.timeout}s")
    with cf.ThreadPoolExecutor(max_workers=args.workers) as pool:
        results = list(pool.map(lambda x: probe(x, args.timeout), target))

    alive = [(it, cost) for it, cost in results if cost is not None]
    print(f"可连通 {len(alive)} 条，不可达 {len(target) - len(alive)} 条")

    by_name = {}
    for it, cost in alive:
        by_name.setdefault(it[1], []).append((cost, it))

    selected = set()
    for name, lst in by_name.items():
        lst.sort(key=lambda x: x[0])
        for _, it in lst[: args.top]:
            selected.add((it[1], it[2]))

    # 完全不可达的频道回退保留原始前 N 条，避免频道直接消失
    dead, fallback = [], set()
    for grp, name, url in target:
        if name not in by_name:
            if name not in fallback:
                fallback.add(name)
                dead.append(name)
    for name in dead:
        kept_n = 0
        for grp, n, url in target:
            if n == name and kept_n < args.top:
                selected.add((n, url))
                kept_n += 1

    head = [
        f"# {args.group}：每个频道保留最快 {args.top} 条（scripts/sort_by_speed.py 生成）",
        f"# 实测可连通 {len(alive)} 条 / 共 {len(target)} 条；{len(dead)} 个频道全部不可达，已按原顺序保留",
        "",
    ]
    lines = list(head)
    groups, order_grp = {}, []
    for grp, name, url in items:
        if grp not in groups:
            order_grp.append(grp)
            groups[grp] = []
        groups[grp].append((name, url))
    for grp in order_grp:
        lines.append(f"{grp},#genre#")
        for name, url in groups[grp]:
            if grp != args.group or (name, url) in selected:
                lines.append(f"{name},{url}")
        lines.append("")

    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"已写入 {out}，保留 {len(selected)} 条")
    return 0


if __name__ == "__main__":
    sys.exit(main())
