#!/usr/bin/env python3
"""用 kakaxi 上游 IPTV4 源刷新 🇹🇼IPTV4直播 分类（不依赖其他仓库）。
流程：下载 kakaxi iptv.txt（央视频道 / 卫视频道 / 数字频道）
     → 频道名映射到 live.txt 里现有的固定频道表（不新增频道）
     → 跟随 302 实测 m3u8 首个分片速度，多轮探活
     → 每个频道保留最快的 10 条稳定线路（--top 可改）
     → 整组替换 live/live.txt 的 🇹🇼IPTV4直播，重建后推送
分组首行留作更新时间行（初始为空行，首次运行写入北京时间）。
本轮探不到稳定线路的频道，保底沿用上一轮的线路，保证频道表不移位。
"""
import argparse
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
try:  # Actions / 计划任务里 stdout 可能是 GBK
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass
from build import parse_txt, ROOT  # noqa: E402
from update_shenma import probe_stable  # noqa: E402  探活逻辑与神马分类共用
SRC_URLS = [
    "http://kakaxi.indevs.in/iptv.txt",
    "https://kakaxi.indevs.in/iptv.txt",
    "https://gh-proxy.com/http://kakaxi.indevs.in/iptv.txt",
]
TXT_SRC = ROOT / "live" / "live.txt"
GROUP = "🇹🇼IPTV4直播"
# 分组首行的占位地址，沿用其他分类的写法
STAMP_URL = "https://txmov2.a.kwimgs.com/bs3/video-hls/5199687338554291078_hlsb.m3u8"
TAKE_GROUPS = {"央视频道", "卫视频道", "数字频道"}
STAMP_RE = re.compile(r"^\d{4}/\d{2}/\d{2} \d{2}:\d{2}$")
# 源站频道名与本地固定频道名不一致的少数几个（其余靠去掉空格/横杠后比对）
EXCEPT = {
    "中国教育1台": "CETV1台",
    "中国教育2台": "CETV2台",
    "中国教育4台": "CETV4台",
    "CHC动作电影": "动作电影",
    "CHC家庭影院": "家庭影院",
    "CHC影迷电影": "影迷电影",
    "梨园频道": "河南戏曲",
}
UA = {"User-Agent": "okhttp/3.12.1"}


def norm(name):
    return re.sub(r"[\s\-_]", "", name).upper()


def download(url, timeout=60):
    req = urllib.request.Request(url, headers=UA)
    return urllib.request.urlopen(req, timeout=timeout).read().decode("utf-8", "ignore")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--push", action="store_true", help="改完直接 git commit + push")
    ap.add_argument("--top", type=int, default=10, help="每个频道最多保留几条最稳线路")
    ap.add_argument("--rounds", type=int, default=2, help="每条线路探活轮数，全通过才算稳定")
    ap.add_argument("--workers", type=int, default=16)
    ap.add_argument("--timeout", type=float, default=6.0)
    ap.add_argument("--no-probe", action="store_true", help="跳过探活，直接采用源站链接")
    args = ap.parse_args()
    items = parse_txt(TXT_SRC.read_text(encoding="utf-8-sig"))
    if not items:
        print(f"{TXT_SRC.name} 解析失败")
        return 1
    # 固定频道表 = 分组里现有的频道名（首行时间戳行不算频道）
    order, prev = [], {}
    for g, n, u in items:
        if g != GROUP or STAMP_RE.match(n):
            continue
        if n not in prev:
            order.append(n)
            prev[n] = []
        prev[n].append(u)
    if not order:
        print(f"{GROUP} 里没有频道表，无法确定固定频道")
        return 1
    print(f"固定频道表 {len(order)} 个，现有线路 {sum(len(v) for v in prev.values())} 条")
    by_norm = {norm(n): n for n in order}
    rows = []
    for u in SRC_URLS:
        try:
            text = download(u)
        except Exception as e:
            print(f"源站不可用（{type(e).__name__}）：{u}")
            continue
        if ",#genre#" not in text:
            print(f"源站内容异常：{u}")
            continue
        print(f"源站 {urllib.parse.urlsplit(u).netloc}")
        for g, n, x in parse_txt(text):
            if g not in TAKE_GROUPS:
                continue
            tgt = EXCEPT.get(n) or by_norm.get(norm(n))
            if tgt:
                rows.append((tgt, x))
        break
    if not rows:
        rows = [(n, u) for n in order for u in prev[n]]
        print(f"使用本地现有内容：{len(rows)} 条")
    seen, uniq, label = set(), [], {}
    for n, u in rows:
        base = u.split("$", 1)[0]  # 去掉 TVBox 的 $线路备注 后缀再探活，否则代理会 404
        if not base:
            continue
        label.setdefault(base, u)  # 写回文件时保留 $浙江电信 这类线路备注
        if base in seen:
            continue
        seen.add(base)
        uniq.append((n, base))
    hit = len({n for n, _ in uniq})
    print(f"映射到频道 {hit}/{len(order)} 个，按 url 去重后 {len(uniq)} 条")
    scored = []
    if args.no_probe:
        print("跳过探活，直接采用源站链接")
        scored = [(n, u, args.rounds, 0.0) for n, u in uniq]
    else:
        with ThreadPoolExecutor(max_workers=args.workers) as ex:
            futs = [ex.submit(probe_stable, it, args.rounds, args.timeout) for it in uniq]
            for i, f in enumerate(as_completed(futs), 1):
                r = f.result()
                if r:
                    scored.append(r)
                if i % 100 == 0:
                    print(f"  进度 {i}/{len(uniq)}，有响应 {len(scored)}")
        full = [r for r in scored if r[2] >= args.rounds]
        print(f"探活完成：{args.rounds} 轮全通过 {len(full)} 条，仅部分通过 {len(scored) - len(full)} 条")
        if not full:
            print("全部线路都不稳定，疑似探测环境异常，放弃本次更新")
            return 1
        # 稳定线路排前面，不足 top 条的频道用「部分通过」的线路补齐
        scored = full + [r for r in scored if r[2] < args.rounds]
    by_name = {}
    for n, u, p, s in scored:
        by_name.setdefault(n, []).append((p, s, u))
    final, fallback, cut = [], 0, 0
    for n in order:
        lst = sorted(by_name.get(n, []), key=lambda x: (-x[0], -x[1]))
        if not lst:  # 本轮没有一条能播，沿用上一轮线路，保证频道不移位
            fallback += 1
            final.extend((n, u) for u in prev[n][: args.top])
            continue
        if len(lst) > args.top:
            cut += len(lst) - args.top
        final.extend((n, label.get(u, u)) for _, _, u in lst[: args.top])
    print(f"写入 {len(order)} 个频道 / {len(final)} 条线路"
          f"（每频道最多 {args.top} 条，截断 {cut} 条，沿用上轮 {fallback} 个频道）")
    now = datetime.now(timezone(timedelta(hours=8))).strftime("%Y/%m/%d %H:%M")  # runner 是 UTC，固定北京时间
    lines, groups, grp_order = [], {}, []
    for g, n, u in items:
        if g not in groups:
            grp_order.append(g)
            groups[g] = []
        groups[g].append((n, u))
    if GROUP in groups:
        groups[GROUP] = [(now, STAMP_URL)] + final
        print(f"原地替换 {GROUP}")
    else:
        groups[GROUP] = [(now, STAMP_URL)] + final
        grp_order.append(GROUP)
        print(f"新增 {GROUP}")
    for g in grp_order:
        if not groups.get(g):
            continue
        lines.append(f"{g},#genre#")
        lines.extend(f"{n},{u}" for n, u in groups[g])
        lines.append("")
    TXT_SRC.write_text("\n".join(lines), encoding="utf-8")
    print(f"已写入 {TXT_SRC.name}：{GROUP} {len(final)} 条")
    if args.push:
        subprocess.run(["git", "config", "user.name", "LIUJEI"], cwd=ROOT, capture_output=True)
        subprocess.run(["git", "config", "user.email", "1950641438@qq.com"], cwd=ROOT, capture_output=True)
        subprocess.run(["git", "add", "-A"], cwd=ROOT, capture_output=True)
        cm = subprocess.run(["git", "commit", "-m", f"自动更新 {GROUP}：{len(order)} 频道 {len(final)} 条（kakaxi IPTV4 源）"],
                            cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="ignore")
        print(f"$ git commit -> {cm.returncode}")
        if cm.returncode != 0:
            out = cm.stdout + cm.stderr
            if "nothing to commit" in out:
                print("内容无变化，跳过推送")
                return 0
            print(out[-500:])
            return 1
        for attempt in range(1, 4):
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
            print("rebase/push 连续失败，放弃本次更新")
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
