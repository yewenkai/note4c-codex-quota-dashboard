# NOTE4C 双看板 6.5.11-note4c.1

基于 2bp 分支 8907e59300fde3b77a385dba9f3070b0de17b4c8，使用 ESP-IDF 6.0.2。只使用匹配的完整补丁，不能和旧版补丁叠加。应用分区和存储分区沿用旧版布局。

| 内容 | 清单 | 设备相册 ID | NVS 版本 |
|---|---|---|---|
| Codex 额度 | /manifest.json | codexquota | revision |
| WeekBoard 日程 | /agenda/manifest.json | weekagenda | agenda_rev |

两个清单各自使用 schemaVersion 1，帧路径相对各自清单目录。原有 HTTPS 地址、只读账号、密码和轮询周期继续生效。每张帧为 400×300 BWRY 2bpp，30,000 字节，按高位到低位打包。每次轮询按页检查本地帧 SHA-256，内容未变时不下载新帧。下载或校验失败不覆盖旧图。设备读取图片，不向 WeekBoard 提交状态。

## 操作

- 上、下键在两张缓存图之间循环切换，仅在看板全屏状态接管短按。等待墨水屏完成全刷后再切换。缺图时保留当前页，并发起缺失页检查。
- 短按确认键检查当前页更新，内容相同时不强制全刷。原有长按手势保留，包括同时长按上下键进入配网、长按下键进入设置、长按确认进入传图模式。
- 看板不跟随相册定时轮播。重启或从设置返回时优先显示上次按键选中的缓存页，缺失时尝试另一页。后台更新只重绘当前可见的看板。
- 配网模式单独创建 STA 网络接口以申请 DHCP 地址，退出时释放。正常联网由 WifiStation 管理另一套接口。
- 局域网相册沿用设备原有 HTTP 服务，同一局域网内可访问设备的客户端可能看到缓存图片。日程不渲染备注。请在可信网络使用。

## 日程服务

部署文件在 deploy/agenda。使用独立 Linux 用户 note4c-agenda，输出目录归该用户、组 www-data，权限 0750。服务使用只读绑定挂载将 WeekBoard 的 tasks.json 映射到私有命名空间，每分钟重新打开快照，不读取登录配置。若源路径不同或文件权限不足，调整绑定和源文件读取权限。单元默认源文件可由该用户读取。服务不访问网络。

在 /opt/note4c-agenda 放置 agenda.py 和 test_agenda.py，创建 venv 并安装 Pillow，当前验证版本为 13.0.0。将 Ubuntu fonts-wqy-zenhei 包解到该目录的 font/ 下。执行 venv/bin/python -B test_agenda.py。将 .service 和 .timer 安装到 /etc/systemd/system，执行 systemctl daemon-reload、systemctl start note4c-agenda.service、systemctl enable --now note4c-agenda.timer。

确保 Nginx 对 /agenda/ 继承看板只读认证并提供静态文件。上线后验证未认证的清单、帧和预览均返回 401，授权访问 /agenda/preview.png 可预览。额度发布程序不需要知道日程路径。服务器以 Asia/Shanghai 判定今天。仅展示日期为今天或 backlog 的未完成任务，分成今天和未排期两组，组内沿用 ord 和 id 排序。内容少时使用 20 像素正文，密集时使用文泉驿正黑 Sharp 16 像素内嵌点阵。数字按整数像素对齐，标题开头的装饰性表情不显示，最多十行。未排期按需预留最多两行，剩余优先分给今天。短英文和地址优先保持完整。长标题自动换行，放不下时用省略号或剩余项数提示。过去、未来、已完成和备注都不显示。日期跨天自动更新，内容相同时不改清单。服务生成失败时保留原清单，可用 journalctl -u note4c-agenda.service 排查。

要暂停日程生成，可停用 note4c-agenda.timer。旧图仍可读取。旧版额度固件只访问根清单，可独立回退。
