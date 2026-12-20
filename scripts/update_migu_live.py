#!/usr/bin/env python3
"""用 52TOP 最新咪咕源刷新 live 源里的「📡咪咕頻道」分类。

流程：下载 52TOP migu.txt → 探活过滤 → 替换 sources/yyzb.txt 中该分类
     → 重新 build 生成 live/live.txt 与 live/live.m3u → 提交推送。
源站不可用时回退本地 ZB2/migu.txt，保证自动更新不中断。
"""

import argparse
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:  # 计划任务里 stdout 是 GBK，避免中文/emoji 打印时报 UnicodeEncodeError
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass
from build import parse_txt, ROOT  # noqa: E402
from update_zb1 import check_alive, download, parse_m3u_full  # noqa: E402

SRC_URL = "http://www.52top.com.cn:678/downloads/migu.txt"
FALLBACK = ROOT / "ZB2" / "migu.txt"
TXT_SRC = ROOT / "sources" / "yyzb.txt"
GROUP = "📡咪咕頻道"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=48)
    ap.add_argument("--timeout", type=float, default=4.0)
    ap.add_argument("--push", action="store_true", help="完成后重新 build 并提交推送")
    ap.add_argument("--skip-if-today", action="store_true")
    args = ap.parse_args()

    stamp = ROOT / ".last_run_migulive"
    if args.skip_if_today and stamp.exists():
        if stamp.read_text(encoding="utf-8").strip() == datetime.now().strftime("%Y-%m-%d"):
            print("咪咕分类今天已经更新过，跳过")
            return 0

    try:
        print(f"下载 {SRC_URL}")
        text = download(SRC_URL)
        source = SRC_URL
    except Exception as e:
        print(f"源站不可用（{type(e).__name__}: {e}），回退 {FALLBACK.name}")
        text = FALLBACK.read_text(encoding="utf-8-sig", errors="ignore")
        source = f"{FALLBACK.relative_to(ROOT).as_posix()}（源站不可用，已回退）"

    header, entries = parse_m3u_full(text)
    if not entries:
        print("咪咕源没有解析出频道")
        return 1

    check = [(e["group"], e["name"], e["url"]) for e in entries]
    alive, dead = check_alive(check, args.workers, args.timeout)
    alive_keys = {(r[0], r[1], r[2]) for r in alive}

    # 探活结果按原顺序输出；整频道全失效时保底留 2 条
    rows, rescued = [], 0
    seen_names = {}
    for e in entries:
        seen_names.setdefault(e["name"], []).append(e)
    alive_names = {e["name"] for e in entries if (e["group"], e["name"], e["url"]) in alive_keys}
    dead_order = []
    for e in entries:
        if e["name"] not in alive_names and e["name"] not in dead_order:
            dead_order.append(e["name"])

    for e in entries:
        if (e["group"], e["name"], e["url"]) in alive_keys:
            rows.append((e["name"], e["url"]))
    for name in dead_order:
        for e in seen_names[name][:2]:
            rows.append((e["name"], e["url"]))
            rescued += 1

    items = parse_txt(TXT_SRC.read_text(encoding="utf-8-sig"))
    if not items:
        print(f"{TXT_SRC.name} 解析失败")
        return 1

    lines = []
    order, groups = [], {}
    for grp, name, url in items:
        if grp not in groups:
            order.append(grp)
            groups[grp] = []
        groups[grp].append((name, url))

    if GROUP in groups:
        groups[GROUP] = rows
    else:
        order.append(GROUP)
        groups[GROUP] = rows

    for grp in order:
        if not groups[grp]:
            continue
        lines.append(f"{grp},#genre#")
        lines.extend(f"{n},{u}" for n, u in groups[grp])
        lines.append("")
    TXT_SRC.write_text("\n".join(lines), encoding="utf-8")
    print(f"已刷新 {TXT_SRC.name} 的 {GROUP}：{len(rows)} 条（保底 {rescued} 条），来源 {source}")

    stamp.write_text(datetime.now().strftime("%Y-%m-%d"), encoding="utf-8")

    if args.push:
        build = subprocess.run([sys.executable, str(ROOT / "scripts" / "build.py")],
                               cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="ignore")
        print(f"$ build.py -> {build.returncode}")
        if build.returncode != 0:
            print((build.stdout + build.stderr)[-500:])
            return 1
        msg = f"自动更新 {GROUP}：{len(rows)} 条（来源 52TOP 咪咕源）"
        cmds = [
            ["git", "add", "-A"],
            ["git", "-c", "user.name=LIUJEI", "-c", "user.email=1950641438@qq.com", "commit", "-m", msg],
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
