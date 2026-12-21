# ZBTV

个人电视直播库，集中存放 TVBox 等播放器所需的直播源、EPG 与维护脚本。

## 目录结构

```
ZBTV/
├─ live/
│  ├─ live.txt        主直播源（TVBox txt 格式，播放器订阅此文件）
│  ├─ live.m3u        同一份频道的 m3u 版本（通用播放器用）
│  └─ check_report.txt 源可用性检测报告（脚本生成）
├─ api/
│  └─ live.json       TVBox 直播接口配置，可直接导入或作为接口地址
├─ epg/
│  ├─ epg_sources.json EPG 地址配置
│  └─ epg.xml          本地化节目单（脚本生成）
├─ scripts/
│  ├─ build.py        合并 sources/ 下的源，去重后生成 live.txt 与 live.m3u
│  ├─ check_live.py   并发检测频道可用性，可写回只保留可用频道
│  ├─ sort_by_speed.py 测速排序，每个频道只留最快的 N 条线路
│  └─ fetch_epg.py    抓取 EPG 节目单
└─ sources/           原始源文件放这里（可多份 txt / m3u，build.py 自动合并）
```

## 订阅地址

- 直播源 txt：`https://raw.githubusercontent.com/LIUJEI/ZBTV/main/live/live.txt`
- 直播源 m3u：`https://raw.githubusercontent.com/LIUJEI/ZBTV/main/live/live.m3u`
- TVBox 直播接口：`https://raw.githubusercontent.com/LIUJEI/ZBTV/main/api/live.json`

直连 GitHub 慢时把域名换成镜像：`https://gh-proxy.com/raw.githubusercontent.com/...`

## 格式说明

`live.txt` 采用 TVBox 直播格式，分类行以 `,#genre#` 结尾，下一行起每行 `频道名,播放地址`：

```
央视,#genre#
CCTV1,http://你的源地址/CCTV1.m3u8
CCTV2,http://你的源地址/CCTV2.m3u8

卫视,#genre#
湖南卫视,http://你的源地址/hunan.m3u8
```

## 日常维护

```powershell
# 1. 把收集到的源丢进 sources/（txt 或 m3u 均可），然后合并去重
python scripts\build.py

# 2. 检测可用性，只看报告
python scripts\check_live.py

# 3. 检测并把失效频道剔除后写回 live.txt
python scripts\check_live.py --write

# 3.5 测速：每个频道只保留最快的 3 条线路（默认处理 📡IPV4频道 分类）
python scripts\sort_by_speed.py --top 3

# 4. 更新 EPG 节目单
python scripts\fetch_epg.py
```

检测和合并完成后提交推送即可，播放器订阅的 raw 地址会跟随更新。

## 自动更新

两个分类都由 GitHub Actions 自动更新，本机不再需要任何计划任务：

| 分类 | 工作流 | 频率 | 方式 |
|---|---|---|---|
| `📡IPV4频道` | `update-ipv4.yml` | 每天北京时间 06:10 | kakaxi 源 + 频道名规范化 + ts 片段测速 |
| `📡咪咕頻道` | `update-migu.yml` | 每天 4 次（北京 08:15/14:15/20:15/02:15） | 拉 TVBox_live 滚更源，直接替换该分类线路 |

`📡IPV4频道` 不走本机任务，由 GitHub Actions 每天北京时间 06:10 自动更新（`.github/workflows/update-ipv4.yml`）：

```
kakaxi 源（央视频道/卫视频道/数字频道）
  → 频道名规范化（IPTVz 规则，CCTV1→CCTV-1）
  → 下载 m3u8 首个 ts 片段实测速度（非 m3u8 退回首包探测）
  → 三组合并去重，频道内按速度排序
  → 替换 live.txt 的 📡IPV4频道，重建后自动推送
```

手动触发：仓库 Actions 页面选 `update-ipv4` → Run workflow；本地跑 `python scripts\update_ipv4.py --push`。

- 咪咕线路来自 `https://github.com/Supprise0901/TVBox_live`，该仓库每小时 :05 滚更 miguvideo token
- miguvideo token 有效期约 11 小时（实测 07:06 的 token 到 17:40 开始陆续失效、18:10 全部过期），因此每天抓取 4 次、间隔 6 小时即可
- 海外 runner 探测国内源不可靠，工作流用 `--no-probe` 直接采用源里最新链接，不做探活
- miguvideo 校验 `Referer: https://www.miguvideo.com/`，本机手动探活时必须带上，否则全部返回 605 被误判失效

`📡IPV4频道` 分类已把原 `ZB1/iptv.txt` 的频道合并进来（按 url 去重、只保留探活通过的线路），该文件与它的自动更新均已移除。

手动执行（本机）：

```powershell
# 咪咕分类：从 TVBox_live 换最新 token + 重建 + 推送
python scripts\update_migu_live.py --push

# IPV4 分类：拉源 + 规范化 + 测速 + 重建 + 推送
python scripts\update_ipv4.py --push

# 只想看结果不推送，去掉 --push 即可
```

手动触发云端更新：仓库 Actions 页面选对应工作流 → Run workflow。

注意：live.txt 的咪咕播放链接带时效 token，依赖 TVBox_live 持续滚更；对方若停更，链接过期后会被逐步剔除而无法补新。

