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

## 自动更新

三个源各配了一对 Windows 计划任务，每天最多执行一次：

| 源文件 | 每天定时 | 登录后 | 更新方式 | 日志 |
|---|---|---|---|---|
| `ZB1/iptv.txt` | 06:00 | 5 分钟 | 拉取源站 + 探活过滤 | `update.log` |
| `ZB2/migu.txt` | 06:10 | 7 分钟 | 拉取 52TOP 源站 + 探活过滤 | `update_zb2.log` |
| `live/live.txt` 的 `📡咪咕頻道` | 每 2 小时 | 9 分钟 | 拉 TVBox_live 滚更源替换该分类线路，再重建 live.txt/live.m3u | `update_migulive.log` |

- 任务名：`ZBTV_ZB1_*`、`ZBTV_ZB2_*`、`ZBTV_MiguLive_*`（各有 AutoUpdate 和 OnLogon 两个）
- 每个源独立标记文件 `.last_run_iptv`、`.last_run_migu`、`.last_run_migulive`，当天已跑过就跳过
- ZB1 源站 `https://kakaxi.indevs.in/iptv.txt`、ZB2 源站 `http://www.52top.com.cn:678/downloads/migu.txt`，拉取失败时都自动回退本地文件；某频道全部失效时保底保留 2 条
- 咪咕分类的线路来自 `https://github.com/Supprise0901/TVBox_live`（该仓库每小时滚更 miguvideo token），ZBTV 每 2 小时按频道名搬运最新链接；miguvideo 校验 Referer，探活必须带 `Referer: https://www.miguvideo.com/`，否则全部返回 605 被误判失效
- 自动提交推送，推送前先 `pull --rebase`，避免远程有新提交导致失败

手动执行：

```powershell
# ZB1：拉源站 + 探活 + 推送
python scripts\update_zb1.py --push

# ZB2：拉 52TOP 源站 + 探活 + 推送
python scripts\update_zb1.py --out ZB2\migu.txt --url http://www.52top.com.cn:678/downloads/migu.txt --push

# live.txt 的咪咕分类：从 TVBox_live 换最新 token + 重建 + 推送
python scripts\update_migu_live.py --push

# 只想看结果不推送，去掉 --push 即可；只测本地文件加 --offline
```

重新注册计划任务（需管理员，右键对应 ps1 用 PowerShell 运行）：
`scripts\register_task.ps1`（ZB1）、`scripts\register_task_zb2.ps1`（ZB2）、`scripts\register_task_migulive.ps1`（咪咕分类）。

注意：ZB2 的咪咕播放链接带时效 token，只能靠源站更新换代；若源站停更，链接过期后会被逐步剔除而无法补新。live.txt 的咪咕分类同理，依赖 TVBox_live 持续滚更。

