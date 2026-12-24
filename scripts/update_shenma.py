#!/usr/bin/env python3
"""用「神马99直播」源自带的 token 列表刷新 📡神马頻道 分类。

流程：下载源站 txt（GBK/UTF-8 自动识别，取 央视频道 + 卫视频道 两组）
     → 按 url 去重
     → 探活：跟随 302 到真实 CDN，取 m3u8 首个分片实测速度（非 m3u8 退回首包探测）
     → 整组替换 sources/yyzb.txt 的 📡神马頻道，重建 live.txt/live.m3u 并推送

源站 token 会轮换（旧 token 返回 403），所以靠定时任务持续拉最新列表。
海外 runner 探活可能大面积误判，可用 --no-probe 直接采用源站链接。
"""

import argparse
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

SRC_URLS = [
    "http://smzb.bypbwxx.top/zhibo/shengma/%E7%A5%9E%E9%A9%AC99%E7%9B%B4%E6%92%AD.txt",
    "http://smzb.bypbwxx.top/zhibo/shengma/神马99直播.txt",
]
TXT_SRC = ROOT / "live" / "live.txt"
GROUP = "🇨🇳神马頻道"
HOME = "🇨🇳魔盒直播"
# 「更新时间」行的占位地址，沿用原文件里的写法
STAMP_URL = "https://txmov2.a.kwimgs.com/bs3/video-hls/5199687338554291078_hlsb.m3u8"
HOME_SHENMA = "神马时间："
TAKE_GROUPS = {"央视频道", "卫视频道"}
UA = {"User-Agent": "okhttp/3.12.1"}
# 探活可用率低于该值时视为探测环境异常（如海外 runner 被墙），回退成直接采用源站链接
MIN_ALIVE_RATE = 0.5


def download(url, timeout=30):
    req = urllib.request.Request(url, headers=UA)
    raw = urllib.request.urlopen(req, timeout=timeout).read()
    for enc in ("utf-8-sig", "gb18030"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "ignore")


def probe(item, timeout=8.0):
    """返回 (name, url, MB/s)；不可用返回 None。"""
    name, url = item
    try:
        t0 = time.time()
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
            real = r.geturl()  # 302 之后的真实地址，分片要基于它拼接
            buf = b""
            while time.time() - t0 < 2.0 and len(buf) < 131072:
                chunk = r.read(8192)
                if not chunk:
                    break
                buf += chunk
        if not buf:
            return None
        if buf[:7] != b"#EXTM3U":
            dt = max(time.time() - t0, 0.001)
            if len(buf) < 8192:
                return None
            return name, url, len(buf) / dt / 1024 / 1024
        segs = [l.strip() for l in buf.decode("utf-8", "ignore").splitlines()
                if l.strip() and not l.startswith("#")]
        if not segs:
            return None
        seg = urllib.parse.urljoin(real, segs[0])
        t1 = time.time()
        with urllib.request.urlopen(urllib.request.Request(seg, headers=UA), timeout=timeout) as sr:
            data = sr.read()
        dt = max(time.time() - t1, 0.001)
        if len(data) < 1024:
            return None
        return name, url, len(data) / dt / 1024 / 1024
    except Exception:
        return None


def probe_stable(item, rounds=3, timeout=8.0):
    """多轮探活：稳定优先，返回 (name, url, 通过轮数, 中位速率)；一轮都没过返回 None。"""
    speeds = []
    for _ in range(rounds):
        r = probe(item, timeout)
        if r:
            speeds.append(r[2])
        time.sleep(0.2)
    if not speeds:
        return None
    speeds.sort()
    return item[0], item[1], len(speeds), speeds[len(speeds) // 2]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--timeout", type=float, default=8.0)
    ap.add_argument("--push", action="store_true")
    ap.add_argument("--no-probe", action="store_true", help="跳过探活，直接采用源站链接")
    ap.add_argument("--offline", action="store_true", help="不下载源站，用本地现有内容")
    ap.add_argument("--top", type=int, default=3, help="每个频道最多保留几条最稳线路")
    ap.add_argument("--rounds", type=int, default=3, help="每条线路探活轮数，全通过才算稳定")
    args = ap.parse_args()

    items = parse_txt(TXT_SRC.read_text(encoding="utf-8-sig"))
    if not items:
        print(f"{TXT_SRC.name} 解析失败")
        return 1

    rows = []
    if not args.offline:
        text = None
        for u in SRC_URLS:
            try:
                text = download(u)
                if ",#genre#" in text:
                    print(f"源站 {urllib.parse.unquote(u)}")
                    break
                text = None
            except Exception as e:
                print(f"源站不可用（{type(e).__name__}: {e}）：{urllib.parse.unquote(u)}")
        if text is None:
            print("源站均不可用，回退本地现有内容")
        else:
            parsed = parse_txt(text)
            rows = [(n, x) for g, n, x in parsed if g in TAKE_GROUPS]
            print(f"取 央视频道+卫视频道：{len(rows)} 条")
    if not rows:
        rows = [(n, x) for g, n, x in items if g == GROUP]
        print(f"使用本地现有内容：{len(rows)} 条")

    seen, uniq = set(), []
    for n, u in rows:
        if u in seen:
            continue
        seen.add(u)
        uniq.append((n, u))
    print(f"按 url 去重后 {len(uniq)} 条")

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
                if i % 50 == 0:
                    print(f"  进度 {i}/{len(uniq)}，有响应 {len(scored)}")
        full = [r for r in scored if r[2] >= args.rounds]
        print(f"探活完成：{args.rounds} 轮全通过 {len(full)} 条，仅部分通过 {len(scored) - len(full)} 条")
        if not full:
            print("全部线路都不稳定，疑似探测环境异常，放弃本次更新")
            return 1
        if len(full) / len(uniq) < MIN_ALIVE_RATE:
            print(f"稳定率 {len(full) / len(uniq):.0%} 低于 {MIN_ALIVE_RATE:.0%}，"
                  f"疑似探测环境异常，回退为直接采用源站全部链接")
            scored = [(n, u, args.rounds, 0.0) for n, u in uniq]
        else:
            # 稳定线路排前面；不足 TOP 条的频道用「部分通过」的线路补齐，保证每台都有 TOP 条
            scored = full + [r for r in scored if r[2] < args.rounds]

    # 频道顺序按源站首次出现，同一频道内「稳定性 → 速率」排序，最多留 TOP 条；
    # 整台一条稳定线路都没有时保底保留源站前 2 条，避免整台消失
    order_names = list(dict.fromkeys(n for n, _ in uniq))
    by_name = {}
    for n, u, p, s in scored:
        by_name.setdefault(n, []).append((p, s, u))
    final, cut, rescued = [], 0, 0
    for n in order_names:
        lst = sorted(by_name.get(n, []), key=lambda x: (-x[0], -x[1]))
        if len(lst) > args.top:
            cut += len(lst) - args.top
        if lst:
            final.extend((n, u) for _, _, u in lst[:args.top])
        else:
            for u in [uu for nn, uu in uniq if nn == n][:args.top]:
                final.append((n, u))
                rescued += 1
    print(f"频道 {len(order_names)} 个，有稳定线路 {len(by_name)} 个，"
          f"每频道最多 {args.top} 条（截断 {cut} 条，兜底 {rescued} 条）")

    lines, order, groups = [], [], {}
    now = datetime.now(timezone(timedelta(hours=8))).strftime("%Y/%m/%d %H:%M")  # GitHub runner 是 UTC，固定用北京时间
    for g, n, u in items:
        # 首页的「神马时间：」行每次刷新时改写成本次时间
        if g == HOME and n.startswith(HOME_SHENMA):
            n = f"{HOME_SHENMA}{now}"
        if g not in groups:
            order.append(g)
            groups[g] = []
        groups[g].append((n, u))
    if GROUP in groups:
        groups[GROUP] = [(now, STAMP_URL)] + final
        print(f"原地替换 {GROUP}")
    else:
        groups[GROUP] = [(now, STAMP_URL)] + final
        order.insert(1 if order else 0, GROUP)
        print(f"新增 {GROUP}（排在首位之后）")

    for g in order:
        if not groups.get(g):
            continue
        lines.append(f"{g},#genre#")
        lines.extend(f"{n},{u}" for n, u in groups[g])
        lines.append("")
    TXT_SRC.write_text("\n".join(lines), encoding="utf-8")
    print(f"已写入 {TXT_SRC.name}：{GROUP} {len(final)} 条")

    if args.push:
        # rebase 同样需要 committer 身份，先在仓库内固定配置，避免 runner 报 "Please tell me who you are"
        subprocess.run(["git", "config", "user.name", "LIUJEI"], cwd=ROOT, capture_output=True)
        subprocess.run(["git", "config", "user.email", "1950641438@qq.com"], cwd=ROOT, capture_output=True)
        build = subprocess.run([sys.executable, str(ROOT / "scripts" / "build.py"), "--m3u-only"],
                               cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="ignore")
        print(f"$ build.py --m3u-only -> {build.returncode}")
        if build.returncode != 0:
            print((build.stdout + build.stderr)[-500:])
            return 1
        msg = f"自动更新 {GROUP}：{len(final)} 条（神马99直播源，{args.rounds}轮稳定探活）"
        subprocess.run(["git", "add", "-A"], cwd=ROOT, capture_output=True)
        cm = subprocess.run(["git", "commit", "-m", msg], cwd=ROOT,
                            capture_output=True, text=True, encoding="utf-8", errors="ignore")
        print(f"$ git commit -> {cm.returncode}")
        if cm.returncode != 0:
            out = cm.stdout + cm.stderr
            if "nothing to commit" in out:
                print("内容无变化，跳过推送")
                return 0
            print(out[-500:])
            return 1

        # 两个分类的定时任务可能重叠：先 rebase 再 push，失败重试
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
