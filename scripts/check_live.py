#!/usr/bin/env python3
"""并发检测 live/live.txt 里的直播源是否可用，输出报告，可选写回仅含可用频道。"""

import argparse
import concurrent.futures as cf
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIVE_TXT = ROOT / "live" / "live.txt"
REPORT = ROOT / "live" / "check_report.txt"
TIMEOUT = 6
UA = "okhttp/3.15"


def parse_txt(path):
    groups, current = [], "其他"
    for raw in path.read_text(encoding="utf-8-sig", errors="ignore").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.endswith(",#genre#"):
            current = line[: -len(",#genre#")].strip() or "其他"
            continue
        parts = line.split(",", 1)
        if len(parts) == 2 and parts[0].strip() and parts[1].strip():
            groups.append((current, parts[0].strip(), parts[1].strip()))
    return groups


def probe(item, timeout=TIMEOUT):
    grp, name, url = item
    # 地址末尾的 $线路名 是 TVBox 标注，不属于真实 URL，请求前必须去掉
    real = url.split("$")[0]
    req = urllib.request.Request(real, headers={"User-Agent": UA})
    start = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            # 只读少量数据，避免把整个直播流拉下来
            resp.read(2048)
            return grp, name, url, True, f"HTTP {resp.status}", time.time() - start
    except urllib.error.HTTPError as e:
        return grp, name, url, False, f"HTTP {e.code}", time.time() - start
    except Exception as e:
        return grp, name, url, False, type(e).__name__, time.time() - start


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true", help="将可用频道写回 live/live.txt")
    ap.add_argument("-w", "--workers", type=int, default=32, help="并发数，默认 32")
    args = ap.parse_args()

    items = parse_txt(LIVE_TXT)
    if not items:
        print("live/live.txt 没有可检测的频道")
        return 1

    print(f"开始检测 {len(items)} 条，并发 {args.workers}")
    with cf.ThreadPoolExecutor(max_workers=args.workers) as pool:
        results = list(pool.map(probe, items))

    alive = [r for r in results if r[3]]
    dead = [r for r in results if not r[3]]
    for grp, name, url, ok, info, cost in sorted(results, key=lambda r: (not r[3], r[0], r[1])):
        flag = "OK  " if ok else "FAIL"
        print(f"[{flag}] {grp}/{name}  {info}  {cost:.1f}s  {url}")

    lines = ["# ZBTV 直播源检测报告", f"# 检测数量 {len(items)}，可用 {len(alive)}，失效 {len(dead)}", ""]
    for grp, name, url, ok, info, _ in results:
        lines.append(f"[{'OK' if ok else 'FAIL'}] {grp} | {name} | {info} | {url}")
    REPORT.write_text("\n".join(lines), encoding="utf-8")
    print(f"报告已写入 {REPORT.relative_to(ROOT)}")

    if args.write:
        order, by_grp = [], {}
        for grp, name, url, ok, _, _ in alive:
            if grp not in by_grp:
                order.append(grp)
                by_grp[grp] = []
            by_grp[grp].append((name, url))
        out = ["# ZBTV 主直播源（已过滤失效频道）", ""]
        for grp in order:
            out.append(f"{grp},#genre#")
            out.extend(f"{n},{u}" for n, u in by_grp[grp])
            out.append("")
        LIVE_TXT.write_text("\n".join(out), encoding="utf-8")
        print(f"已写回 {LIVE_TXT.relative_to(ROOT)}（{len(alive)} 条可用）")

    return 0


if __name__ == "__main__":
    sys.exit(main())
