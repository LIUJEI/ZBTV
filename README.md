# ZBTV

个人电视直播库，集中存放 TVBox 等播放器所需的直播源、EPG 与维护脚本。

## 目录结构

```
ZBTV/
├─ live/
│  ├─ live.txt        主直播源（TVBox txt 格式，播放器订阅此文件）
│  └─ check_report.txt 源可用性检测报告（脚本生成）
├─ api/
│  └─ live.json       TVBox 直播接口配置，可直接导入或作为接口地址
├─ epg/
│  ├─ epg_sources.json EPG 地址配置
│  └─ epg.xml          本地化节目单（脚本生成）
├─ scripts/
│  ├─ build.py        合并 sources/ 下的源，去重后生成 live.txt
│  ├─ check_live.py   并发检测频道可用性，可写回只保留可用频道
│  ├─ sort_by_speed.py 测速排序，每个频道只留最快的 N 条线路
│  └─ fetch_epg.py    抓取 EPG 节目单
└─ sources/           原始源文件放这里（可多份 txt，build.py 自动合并）
```

## 订阅地址

- 直播源 txt：`https://raw.githubusercontent.com/LIUJEI/ZBTV/main/live/live.txt`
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

# 3.5 测速：每个频道只保留最快的 3 条线路
python scripts\sort_by_speed.py --top 3

# 4. 更新 EPG 节目单
python scripts\fetch_epg.py
```

检测和合并完成后提交推送即可，播放器订阅的 raw 地址会跟随更新。

## 自动更新

三个分类由 GitHub Actions 自动更新，本机不再需要任何计划任务：

| 分类 | 工作流 | 频率 | 方式 |
|---|---|---|---|
| `🇨🇳魔盒直播` | `update-shenma.yml` | 每天 4 次（北京 04:30/10:30/16:30/22:30） | 拉神马99直播源（央视频道+卫视频道）+ 测速，整组替换 |
| `🇹🇼咪咕直播` | `update-migu.yml` | 每天 4 次（北京 02:45/08:45/14:45/20:45） | 拉 TVBox_live 的「🇨🇳组播线路」段（miguvideo token）+ 按 url 去重，整组替换 |
| `🇹🇼IPTV4直播` | `update-iptv4.yml` | 每天 1 次（北京 11:10） | 拉 kakaxi IPTV4 源 + 测速，固定频道表、每频道留最快 10 条 |

注：以上是 cron 计划时间（UTC 换算成北京时间），不是实际落地时间。实测该仓库的 GitHub 定时派发会晚 1~8 小时（近期三个任务基本都偏后 5~8 小时，且每天抖动 1~2 小时），所以上表只能当触发顺序参考；真实更新时间以 `live.txt` 各分区首行的时间戳为准。想准点只能绕开 GitHub cron（外部接口触发或本机计划任务），目前接受延迟。

`🇨🇳魔盒直播` 由 `update-shenma.yml` 每天 4 次自动更新（`.github/workflows/update-shenma.yml`）：

```
神马99直播源（央视频道 + 卫视频道，源站按 GBK/UTF-8 自动识别）
  → 按 url 去重
  → 跟随 302 到真实 CDN，取 m3u8 首个分片实测速度
  → 首次失败的线路低并发复核一轮，每频道只保留最快的 2 条（`--top` 可调）
  → 整频道全失效时直接丢弃，不保留无效站位；多余有效线路自然补位
  → 整组替换 🇨🇳魔盒直播，重建后自动推送
```

- 源站：`http://smzb.bypbwxx.top/zhibo/shengma/神马99直播.txt`，该文件的 token 会轮换，旧 token 一律返回 403，所以必须定时重拉
- 源站按 IP 限速，探活并发过高会误杀可用线路，脚本默认 8 并发、失败再复核；可用率低于 50% 时判定为探测环境异常，回退成直接采用源站全部链接
- 源站实测约 6 成线路可用，失效线路不写入，避免播放器乱跳
- 每个频道按实测速度排序，只保留最快的 2 条（`python scripts\update_shenma.py --top 3` 可改）
- 每次刷新会在 `🇨🇳魔盒直播` 首行写入本次运行时间（北京时间）

`🇹🇼咪咕直播` 由 `update-migu.yml` 每天 4 次自动更新（北京时间 02:45、08:45、14:45、20:45，对应 UTC `45 18/0/6/12 * * *`）：

```
上游 TVBox_live 的 live.txt（每小时 :05 滚更，直连失败走代理）
  → 取「🇨🇳组播线路」段（miguvideo token，有效期约 11 小时）
  → 按 url 去重
  → 整组替换 🇹🇼咪咕直播，重建后自动推送
```

- 源站：`https://raw.githubusercontent.com/Supprise0901/TVBox_live/refs/heads/main/live.txt`，备用镜像 `https://g.blfrp.cn/...`
- 源站下载失败或取不到内容时沿用本地旧线路，但仍会写入当前时间戳，所以更新时间行不能单独作为刷新成功的依据
- 每次刷新会在 `🇹🇼咪咕直播` 首行写入本次运行时间（北京时间）

`🇹🇼IPTV4直播` 由 `update-iptv4.yml` 每天 1 次自动更新（11:10）：

```
kakaxi IPTV4 源（央视频道 + 卫视频道 + 数字频道）
  → 按 live.txt 里现有的固定频道表映射频道名，不新增频道
  → 跟随 302 实测 m3u8 首个分片速度，2 轮探活
  → 每个频道只保留最快的 10 条（`--top` 可调）
  → 本轮一条都探不到的频道沿用上一轮线路，频道表不移位
  → 整组替换 🇹🇼IPTV4直播，重建后自动推送
```

- 源站：`http://kakaxi.indevs.in/iptv.txt`（http 比 https 快得多），失败依次改走 https、`gh-proxy.com` 镜像
- 不再依赖 LIUJEI/TB 仓库：`live/live.txt` 里的 880 条就是 TB `live/IPTV.txt` 的原样内容，后续由本仓库自己维护
- 频道表固定在 `live.txt` 里现有的 103 个频道（CCTV、卫视、数字频道等），源站新增频道不会自动加进来
- 源站频道名与本地名字不一致的少数几个（如 `中国教育1台`→`CETV1台`、`CHC动作电影`→`动作电影`）在脚本的 `EXCEPT` 里维护，其余靠去掉空格/横杠后比对
- 线路带 `$浙江电信11` 这类备注后缀，探活时先剥掉再测、写回文件时保留
- 分组首行是更新时间行，初始留空，首次运行后写入北京时间

手动执行（本机）：

```powershell
# 魔盒直播（神马）：拉最新 token + 测速 + 重建 + 推送
python scripts\update_shenma.py --push

# 咪咕直播：拉 TVBox_live 组播线路 + 去重 + 重建 + 推送
python scripts\update_migu.py --push

# IPTV4 分类：拉 kakaxi 源 + 测速 + 重建 + 推送
python scripts\update_iptv4.py --push

# 只想看结果不推送，去掉 --push 即可
```

手动触发云端更新：仓库 Actions 页面选对应工作流 → Run workflow。

注意：live.txt 的魔盒直播、咪咕直播播放链接都带时效 token，依赖对方源站持续滚更与定时任务正常执行，若源站停更或任务长时间未跑，链接过期后会失效。

