#!/usr/bin/env python3
"""用 Supprise0901/TVBox_live 的「组播线路」段刷新 🇹🇼咪咕直播 分类。
流程：下载源站 live.txt（直连失败走代理）
     → 取「组播线路」段（全是 miguvideo 线路）
     → 按 url 去重
     → 整组替换 live/live.txt 的 🇹🇼咪咕直播，重建后推送
源站每小时 :05 滚更 miguvideo token，token 有效期约 11 小时，所以靠定时任务持续换新。
"""
import argparse
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
try:  # Actions / 计划任务里 stdout 可能是 GBK
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass
from build import parse_txt, ROOT  # noqa: E402
TXT_SRC = ROOT / "live" / "live.txt"
GROUP = "🇹🇼咪咕直播"
# 「更新时间」行的占位地址，沿用原文件里的写法
STAMP_URL = "https://txmov2.a.kwimgs.com/bs3/video-hls/5199687338554291078_hlsb.m3u8"
SRC_URLS = [
    "https://raw.githubusercontent.com/Supprise0901/TVBox_live/refs/heads/main/live.txt",
    "https://g.blfrp.cn/https://raw.githubusercontent.com/Supprise0901/TVBox_live/refs/heads/main/live.txt",
]
TAKE_GROUP = "组播线路"
UA = {"User-Agent": "Mozilla/5.0"}


def download(url, timeout=30):
    req = urllib.request.Request(url, headers=UA)
    return urllib.request.urlopen(req, timeout=timeout).read().decode("utf-8", "ignore")


def extract_group(text, key):
    """取以 key 命名的分类段，返回 [(名称, 地址)]"""
    rows, hit = [], False
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.endswith(",#genre#"):
            name = line[: -len(",#genre#")]
            hit = key in name
            continue
        if not hit:
            continue
        parts = line.split(",", 1)
        if len(parts) == 2 and parts[0].strip() and parts[1].strip():
            rows.append((parts[0].strip(), parts[1].strip()))
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--push", action="store_true", help="改完直接 git commit + push")
    args = ap.parse_args()
    items = parse_txt(TXT_SRC.read_text(encoding="utf-8-sig"))
    if not items:
        print(f"{TXT_SRC.name} 解析失败")
        return 1
    rows = []
    for u in SRC_URLS:
        try:
            text = download(u)
        except Exception as e:
            print(f"源站不可用（{type(e).__name__}）：{u}")
            continue
        rows = extract_group(text, TAKE_GROUP)
        if rows:
            print(f"源站 {u.split('refs/heads/main/')[-1][:40]}：取 {TAKE_GROUP} {len(rows)} 条")
            break
        print(f"未取到 {TAKE_GROUP}：{u}")
    if not rows:
        rows = [(n, x) for g, n, x in items if g == GROUP]
        print(f"使用本地现有内容：{len(rows)} 条")
    if not rows:
        print("没有可用线路，放弃本次更新")
        return 1
    seen, uniq = set(), []
    for n, u in rows:
        if u in seen:
            continue
        seen.add(u)
        uniq.append((n, u))
    print(f"按 url 去重后 {len(uniq)} 条")
    now = datetime.now(timezone(timedelta(hours=8))).strftime("%Y/%m/%d %H:%M")  # runner 是 UTC，固定北京时间
    lines, order, groups = [], [], {}
    for g, n, u in items:
        if g not in groups:
            order.append(g)
            groups[g] = []
        groups[g].append((n, u))
    if GROUP in groups:
        groups[GROUP] = [(now, STAMP_URL)] + uniq
        print(f"原地替换 {GROUP}")
    else:
        groups[GROUP] = [(now, STAMP_URL)] + uniq
        order.insert(2 if len(order) > 1 else len(order), GROUP)
        print(f"新增 {GROUP}")
    for g in order:
        if not groups.get(g):
            continue
        lines.append(f"{g},#genre#")
        lines.extend(f"{n},{u}" for n, u in groups[g])
        lines.append("")
    TXT_SRC.write_text("\n".join(lines), encoding="utf-8")
    print(f"已写入 {TXT_SRC.name}：{GROUP} {len(uniq)} 条")
    if args.push:
        subprocess.run(["git", "config", "user.name", "LIUJEI"], cwd=ROOT, capture_output=True)
        subprocess.run(["git", "config", "user.email", "1950641438@qq.com"], cwd=ROOT, capture_output=True)
        subprocess.run(["git", "add", "-A"], cwd=ROOT, capture_output=True)
        cm = subprocess.run(["git", "commit", "-m", f"自动更新 {GROUP}：{len(uniq)} 条（TVBox_live 组播线路）"],
                            cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="ignore")
        print(f"$ git commit -> {cm.returncode}")
        if cm.returncode != 0:
            out = cm.stdout + cm.stderr
            if "nothing to commit" in out:
                print("内容无变化，跳过推送")
                return 0
            print(out[-500:])
            return 1
        # 两个分类的定时任务可能重叠：先 rebase 再 push，只试一次，失败就放弃
        for attempt in range(1, 2):
            pr = subprocess.run(["git", "pull", "--rebase", "origin", "main"], cwd=ROOT,
                                capture_output=True, text=True, encoding="utf-8", errors="ignore")
            print(f"$ git pull --rebase（第 {attempt} 次）-> {pr.returncode}")
            if pr.returncode != 0:
                print((pr.stdout + pr.stderr)[-500:])
                subprocess.run(["git", "rebase", "--abort"], cwd=ROOT, capture_output=True)
                time.sleep(5 * attempt)
                continue
            r = subprocess.run(["git", "push", "origin", "main"], cwd=ROOT,
                               capture_output=True, text=True, encoding="utf-8", errors="ignore")
            print(f"$ git push（第 {attempt} 次）-> {r.returncode}")
            if r.returncode == 0:
                break
            print((r.stdout + r.stderr)[-500:])
            time.sleep(5 * attempt)
        else:
            print("rebase/push 失败，放弃本次更新（下个周期再试）")
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
