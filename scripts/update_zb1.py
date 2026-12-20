#!/usr/bin/env python3
"""更新 ZB1/iptv.txt：拉取远程源，剔除播放不了的线路，只保留可用的。

远程源 https://kakaxi.indevs.in/iptv.txt 自身会更新，本脚本负责拉取 + 探活 + 落盘。
"更新时间" 分类是元信息，不参与检测，原样保留。
"""

import argparse
import concurrent.futures as cf
import subprocess
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build import parse_txt  # noqa: E402
from check_live import probe  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SRC_URL = "https://kakaxi.indevs.in/iptv.txt"
OUT = ROOT / "ZB1" / "iptv.txt"
UA = "okhttp/3.15"
SKIP_GROUPS = {"更新时间"}


def download(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read().decode("utf-8", "ignore")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default=SRC_URL)
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--workers", type=int, default=64)
    ap.add_argument("--timeout", type=float, default=4.0)
    ap.add_argument("--offline", action="store_true", help="强制只用本地文件，不访问源站")
    ap.add_argument("--push", action="store_true", help="完成后自动提交推送")
    ap.add_argument("--skip-if-today", action="store_true", help="当天已运行过则跳过")
    args = ap.parse_args()

    if args.skip_if_today:
        stamp = ROOT / ".last_run"
        if stamp.exists() and stamp.read_text(encoding="utf-8").strip() == datetime.now().strftime("%Y-%m-%d"):
            print("今天已经运行过，跳过")
            return 0

    out = Path(args.out)
    source = f"源站 {args.url}"
    if args.offline:
        text = out.read_text(encoding="utf-8-sig", errors="ignore")
        print(f"读取本地 {out}")
        source = "本地文件（--offline）"
    else:
        # 优先用源站最新内容；源站不可用时回退本地文件，保证自动更新不中断
        try:
            print(f"下载 {args.url}")
            text = download(args.url)
        except Exception as e:
            print(f"源站不可用（{type(e).__name__}: {e}），回退本地文件")
            text = out.read_text(encoding="utf-8-sig", errors="ignore")
            source = "本地文件（源站不可用，已回退）"

    items = parse_txt(text)
    if not items:
        print("源文件没有解析出任何频道")
        return 1

    groups, order = {}, []
    for grp, name, url in items:
        if grp not in groups:
            order.append(grp)
            groups[grp] = []
        groups[grp].append((name, url))

    check = [(g, n, u) for g, n, u in items if g not in SKIP_GROUPS]
    print(f"待检测 {len(check)} 条，并发 {args.workers}，超时 {args.timeout}s")
    start = time.time()
    with cf.ThreadPoolExecutor(max_workers=args.workers) as pool:
        results = list(pool.map(lambda x: probe(x, args.timeout), check))
    alive = [r for r in results if r[3]]
    dead = [r for r in results if not r[3]]
    print(f"可用 {len(alive)} 条，失效 {len(dead)} 条，耗时 {time.time() - start:.0f}s")

    kept = {}
    for grp, name, url, ok, _, _ in alive:
        kept.setdefault(grp, set()).add((name, url))
    alive_names = {(r[0], r[1]) for r in alive}

    lines = [
        "# ZB1 直播源（scripts/update_zb1.py 自动生成）",
        f"# 数据来源：{source}",
        f"# 本次检测 {len(check)} 条，可用 {len(alive)} 条，失效 {len(dead)} 条 {time.strftime('%Y-%m-%d %H:%M:%S')}",
        "",
    ]
    total = 0
    rescue = 0
    for grp in order:
        rows = groups[grp]
        if grp in SKIP_GROUPS:
            keep_rows = rows
        else:
            keep_rows = [(n, u) for n, u in rows if (n, u) in kept.get(grp, set())]
            # 整个频道全部失效时保留原有前 2 条，避免频道彻底消失
            dead_names = []
            for n, _ in rows:
                if (grp, n) not in alive_names and n not in dead_names:
                    dead_names.append(n)
            for n in dead_names:
                cnt = 0
                for n2, u2 in rows:
                    if n2 == n and cnt < 2:
                        keep_rows.append((n2, u2))
                        cnt += 1
                        rescue += 1
            if dead_names:
                order_idx = {row: i for i, row in enumerate(rows)}
                keep_rows.sort(key=lambda x: order_idx.get(x, 0))
        if not keep_rows:
            continue
        lines.append(f"{grp},#genre#")
        lines.extend(f"{n},{u}" for n, u in keep_rows)
        lines.append("")
        total += len(keep_rows)

    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"已写入 {out}，共 {total} 条（其中整频道失效保底保留 {rescue} 条）")
    (ROOT / ".last_run").write_text(datetime.now().strftime("%Y-%m-%d"), encoding="utf-8")

    if args.push:
        cmds = [
            ["git", "add", "-A"],
            ["git", "-c", "user.name=LIUJEI", "-c", "user.email=1950641438@qq.com",
             "commit", "-m", f"自动更新 ZB1 直播源：保留 {len(alive)} 条可用线路"],
            ["git", "pull", "--rebase", "origin", "main"],
            ["git", "push", "origin", "main"],
        ]
        for c in cmds:
            r = subprocess.run(c, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="ignore")
            print(f"$ {' '.join(c[:4])} -> {r.returncode}")
            if r.returncode != 0 and "nothing to commit" not in (r.stdout + r.stderr):
                if c[1] == "pull":
                    subprocess.run(["git", "rebase", "--abort"], cwd=ROOT, capture_output=True)
                print((r.stdout + r.stderr)[-500:])
                return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
