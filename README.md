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

# 3.5 测速：每个频道只保留最快的 3 条线路（默认处理 📡IPV6频道 分类）
python scripts\sort_by_speed.py --top 3

# 4. 更新 EPG 节目单
python scripts\fetch_epg.py
```

检测和合并完成后提交推送即可，播放器订阅的 raw 地址会跟随更新。

## 自动更新（ZB1 源）

Windows 计划任务每天自动拉取源站、剔除失效线路并推送：

- `ZBTV_ZB1_AutoUpdate`：每天 06:00 运行
- `ZBTV_ZB1_OnLogon`：每次登录后 5 分钟运行
- 两个任务共用 `.last_run` 标记，**每天最多执行一次**
- 源站 `https://kakaxi.indevs.in/iptv.txt` 拉取失败时自动回退本地文件，不会中断
- 某频道全部线路失效时保底保留原有 2 条，避免频道消失
- 运行日志：仓库根目录 `update.log`

手动执行一次（不依赖任务计划）：

```powershell
python scripts\update_zb1.py --push
```

只想检测本地文件、不访问源站：`python scripts\update_zb1.py --offline`

重新注册计划任务（需管理员，右键 `scripts\register_task.ps1` 用 PowerShell 运行）。
