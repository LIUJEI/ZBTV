#!/usr/bin/env python3
"""探活并更新直播源：支持 TVBox txt 和 m3u 两种格式。

- 默认从源站下载最新内容，源站不可用时回退本地文件
- 剔除播放不了的线路；某频道全部失效时保底保留原有 2 条
- 自动识别 txt / m3u，按原格式写回
- 带 --push 时自动提交推送；--skip-if-today 保证每个源每天最多跑一次
- 推送若与远程改动冲突，会以远程为基线重写本次结果后重试

ZB1：python scripts/update_zb1.py --push --skip-if-today
"""

import argparse
import concurrent.futures as cf
import re
import subprocess
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:  # 计划任务里 stdout 是 GBK，避免中文/emoji 打印时报 UnicodeEncodeError
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass
from build import parse_txt  # noqa: E402
from check_live import probe  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_URL = "https://kakaxi.indevs.in/iptv.txt"
DEFAULT_OUT = ROOT / "ZB1" / "iptv.txt"
UA = "okhttp/3.15"
SKIP_GROUPS = {"更新时间"}


def download(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read().decode("utf-8", "ignore")


def parse_m3u_full(text):
    """解析 m3u，保留 EXTINF 原始行以便原样写回。"""
    entries, header, pending = [], "", None
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.upper().startswith("#EXTM3U"):
            header = line
        elif line.upper().startswith("#EXTINF"):
            pending = line
        elif line.startswith("#"):
            continue
        elif pending:
            grp = re.search(r'group-title="([^"]*)"', pending)
            entries.append({
                "extinf": pending,
                "url": line,
                "group": (grp.group(1).strip() if grp else "其他") or "其他",
                "name": pending.rsplit(",", 1)[-1].strip() or "未命名",
            })
            pending = None
    return header, entries


def check_alive(check, workers, timeout):
    print(f"待检测 {len(check)} 条，并发 {workers}，超时 {timeout}s")
    start = time.time()
    with cf.ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(lambda x: probe(x, timeout), check))
    alive = [r for r in results if r[3]]
    dead = [r for r in results if not r[3]]
    print(f"可用 {len(alive)} 条，失效 {len(dead)} 条，耗时 {time.time() - start:.0f}s")
    return alive, dead


def pick_dead_backup(rows, alive_keys, group, limit=2):
    """某频道一条都探测不通时，保留原有前 limit 条，避免频道消失。"""
    dead_names, picked = [], []
    for name, url in rows:
        if (group, name, url) not in alive_keys and name not in dead_names:
            dead_names.append(name)
    for name in dead_names:
        cnt = 0
        for name2, url2 in rows:
            if name2 == name and cnt < limit:
                picked.append((name2, url2))
                cnt += 1
    return picked


def build_txt(items, alive_keys, source, stats):
    groups, order = {}, []
    for grp, name, url in items:
        if grp not in groups:
            order.append(grp)
            groups[grp] = []
        groups[grp].append((name, url))

    lines = [
        "# 直播源（scripts/update_zb1.py 自动生成）",
        f"# 数据来源：{source}",
        f"# {stats}",
        "",
    ]
    total = rescue = 0
    for grp in order:
        rows = groups[grp]
        if grp in SKIP_GROUPS:
            keep = rows
        else:
            keep = [(n, u) for n, u in rows if (grp, n, u) in alive_keys]
            backup = pick_dead_backup(rows, alive_keys, grp)
            if backup:
                keep.extend(backup)
                rescue += len(backup)
                idx = {row: i for i, row in enumerate(rows)}
                keep.sort(key=lambda x: idx.get(x, 0))
        if not keep:
            continue
        lines.append(f"{grp},#genre#")
        lines.extend(f"{n},{u}" for n, u in keep)
        lines.append("")
        total += len(keep)
    return "\n".join(lines), total, rescue


def build_m3u(header, entries, alive_keys, stats):
    keep_idx = set()
    for i, e in enumerate(entries):
        if (e["group"], e["name"], e["url"]) in alive_keys:
            keep_idx.add(i)
    # 保底：整频道失效时保留前 2 条
    by_channel = {}
    for i, e in enumerate(entries):
        by_channel.setdefault((e["group"], e["name"]), []).append(i)
    rescue = 0
    for (grp, name), idxs in by_channel.items():
        if not any(i in keep_idx for i in idxs):
            for i in idxs[:2]:
                keep_idx.add(i)
                rescue += 1

    lines = [header or "#EXTM3U", f"# {stats}"]
    for i in sorted(keep_idx):
        lines.append(entries[i]["extinf"])
        lines.append(entries[i]["url"])
    return "\n".join(lines), len(keep_idx), rescue


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default=DEFAULT_URL, help="源站地址，配合 --offline 可忽略")
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    ap.add_argument("--workers", type=int, default=64)
    ap.add_argument("--timeout", type=float, default=4.0)
    ap.add_argument("--offline", action="store_true", help="强制只用本地文件，不访问源站")
    ap.add_argument("--push", action="store_true", help="完成后自动提交推送")
    ap.add_argument("--skip-if-today", action="store_true", help="当天已运行过则跳过")
    args = ap.parse_args()

    out = Path(args.out)
    if not out.is_absolute():
        out = ROOT / out
    stamp = ROOT / f".last_run_{out.stem}"
    if args.skip_if_today and stamp.exists():
        if stamp.read_text(encoding="utf-8").strip() == datetime.now().strftime("%Y-%m-%d"):
            print(f"{out.name} 今天已经更新过，跳过")
            return 0

    source = f"源站 {args.url}"
    if args.offline:
        text = out.read_text(encoding="utf-8-sig", errors="ignore")
        print(f"读取本地 {out}")
        source = "本地文件（--offline）"
    else:
        try:
            print(f"下载 {args.url}")
            text = download(args.url)
        except Exception as e:
            print(f"源站不可用（{type(e).__name__}: {e}），回退本地文件")
            text = out.read_text(encoding="utf-8-sig", errors="ignore")
            source = "本地文件（源站不可用，已回退）"

    is_m3u = text.lstrip().upper().startswith("#EXTM3U")
    if is_m3u:
        header, entries = parse_m3u_full(text)
        if not entries:
            print("m3u 文件没有解析出任何频道")
            return 1
        check = [(e["group"], e["name"], e["url"]) for e in entries]
    else:
        items = parse_txt(text)
        if not items:
            print("txt 文件没有解析出任何频道")
            return 1
        check = [x for x in items if x[0] not in SKIP_GROUPS]

    alive, dead = check_alive(check, args.workers, args.timeout)
    alive_keys = {(r[0], r[1], r[2]) for r in alive}
    stats = (f"检测 {len(check)} 条，可用 {len(alive)} 条，失效 {len(dead)} 条 "
             f"{time.strftime('%Y-%m-%d %H:%M:%S')}")

    if is_m3u:
        content, total, rescue = build_m3u(header, entries, alive_keys, stats)
    else:
        content, total, rescue = build_txt(items, alive_keys, source, stats)

    out.write_text(content, encoding="utf-8")
    print(f"已写入 {out}，共 {total} 条（其中整频道失效保底保留 {rescue} 条）")
    stamp.write_text(datetime.now().strftime("%Y-%m-%d"), encoding="utf-8")

    if args.push:
        rel = out.relative_to(ROOT).as_posix()
        return push_with_retry(content, out, f"自动更新 {rel}：保留 {len(alive)} 条可用线路")
    return 0


def git(*args, timeout=120):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True,
                          encoding="utf-8", errors="ignore", timeout=timeout)


def push_with_retry(content, out, msg, attempts=3):
    """提交推送；遇到远程同时改同一文件导致的变基冲突，就以远程为基线重写生成文件后重试。"""
    for i in range(1, attempts + 1):
        git("add", "-A")
        git("-c", "user.name=LIUJEI", "-c", "user.email=1950641438@qq.com", "commit", "-m", msg)
        pull = git("pull", "--rebase", "origin", "main")
        if pull.returncode != 0:
            git("rebase", "--abort")
            print(f"第 {i} 次推送：与远程冲突，改以远程为基线重写 {out.name}")
            git("fetch", "origin", "main")
            git("reset", "--soft", "origin/main")
            out.write_text(content, encoding="utf-8")
            continue
        push = git("push", "origin", "main")
        print(f"$ git push -> {push.returncode}")
        if push.returncode == 0:
            return 0
        print((push.stdout + push.stderr)[-300:])
    print(f"重试 {attempts} 次仍未推送成功")
    return 1


if __name__ == "__main__":
    sys.exit(main())
