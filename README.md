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

三个分类都由 GitHub Actions 自动更新，本机不再需要任何计划任务：

| 分类 | 工作流 | 频率 | 方式 |
|---|---|---|---|
| `🇨🇳魔盒直播` | `update-shenma.yml` | 每天 4 次（北京 09:45/15:45/21:45/03:45） | 拉神马99直播源（央视频道+卫视频道）+ 测速，整组替换 |
| `🇹🇼咪咕直播` | `update-migu.yml` | 每天 4 次（北京 08:15/14:15/20:15/02:15） | 拉 TVBox_live 滚更源，直接替换该分类线路 |
| `🇹🇼魔盒IPTV4` | `update-iptv4.yml` | 每天 1 次（北京 11:10） | 拉 TB 仓库 IPTV4 源 + 测速，固定频道表、每频道留最快 10 条 |

- 咪咕线路来自 `https://github.com/Supprise0901/TVBox_live`，该仓库每小时 :05 滚更 miguvideo token；脚本取其中的 `组播线路` 段（全是 miguvideo 线路），按 url 去重后整组替换 `🇹🇼咪咕直播`，其他分类原样保留
- miguvideo token 有效期约 11 小时（实测 07:06 的 token 到 17:40 开始陆续失效、18:10 全部过期），因此每天抓取 4 次、间隔 6 小时即可
- 咪咕更新不做探活，直接采用源里最新链接（runner 在海外，探测国内源不可靠）
- miguvideo 校验 `Referer: https://www.miguvideo.com/`，本机手动测试播放时才需要带上，否则全部返回 605
- 每次刷新会在 `🇹🇼咪咕直播` 首行写入本次运行时间（北京时间）；源站直连失败时自动改走代理重试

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

`🇹🇼魔盒IPTV4` 由 `update-iptv4.yml` 每天 1 次自动更新（11:10）：

```
TB 仓库 live/IPTV.txt 的 🇹🇼魔盒IPTV4 段
  → 按 live.txt 里现有的固定频道表映射频道名，不新增频道
  → 跟随 302 实测 m3u8 首个分片速度，2 轮探活
  → 每个频道只保留最快的 10 条（`--top` 可调）
  → 本轮一条都探不到的频道沿用上一轮线路，频道表不移位
  → 整组替换 🇹🇼魔盒IPTV4，重建后自动推送
```

- 源站：`https://raw.githubusercontent.com/LIUJEI/TB/master/live/IPTV.txt`，直连失败依次改走 `g.blfrp.cn`、`gh-proxy.com` 镜像
- 分类内容与 TB 仓库 `live/IPTV.txt` 的 `🇹🇼魔盒IPTV4` 段一致，另外两个合集（`🇭🇰传媒合集`、`🇭🇰珍藏合集`）不取
- 频道表固定在 `live.txt` 里现有的 103 个频道（CCTV、卫视、数字频道等），源站新增频道不会自动加进来
- 频道名按去掉空格/横杠后比对，`CCTV1` 与 `CCTV-1` 视为同一频道
- 分组首行是更新时间行，初始留空，首次运行后写入北京时间

手动执行（本机）：

```powershell
# 魔盒直播（神马）：拉最新 token + 测速 + 重建 + 推送
python scripts\update_shenma.py --push

# 咪咕分类：从 TVBox_live 换最新 token + 重建 + 推送
python scripts\update_migu.py --push

# IPTV4 分类：拉 kakaxi 源 + 测速 + 重建 + 推送
python scripts\update_iptv4.py --push

# 只想看结果不推送，去掉 --push 即可
```

手动触发云端更新：仓库 Actions 页面选对应工作流 → Run workflow。

注意：live.txt 的咪咕、神马播放链接都带时效 token，依赖对方源站持续滚更；对方若停更，链接过期后会被逐步剔除而无法补新。

