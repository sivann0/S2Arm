# S2Arm Mac 本地离线版

适用 Apple Silicon。上游基线 96c8bfcd7。独立工具保存在 tools/mac_offline，官方 S2Arm.app 保留原签名。开发版由本地编译的宿主、DSH 工具及导出器组成。不要直接双击内部的 S2ArmGame.app，它需要配套的游戏运行目录。

## 准备和导出

先在终端进入工作目录，打开受网络限制的官方启动器。这个入口使用单独的设置目录。普通双击官方 App 不会套用离线限制。

```bash
cd "$HOME/S2Arm-Mac"
K=./tools/mac_offline/kit
"$K" gui
```

使用自己有权处理的游戏数据。在启动器中选择本地游戏库，完成导入并生成 Mac 运行版本。缺少游戏专用资源或本地构建材料时应先查看启动器日志。已有可用运行版本可以跳过此步。退出游戏、关闭启动器后再导出。工具需要游戏库内含 game.json 和 image/mac/manifest.json 的游戏文件夹，且宿主位于同一库的 hosts/mac.noindex。不能直接输入原始游戏包、iOS App 或 DMG。

将 G 改为本地游戏文件夹。A、B 选择尚不存在的路径，建议保留两份容量。第一版跟随原库选定的宿主，第二版用已编译的社区宿主，校验宿主 ABI 及着色器链。每个 App 自带宿主和运行镜像，生成后可双击。仅在本机做临时签名，无开发者公证。导出不会带上原库里的个人存档、Mod、金手指或玩家配置。

```bash
G="/实际游戏库/games/游戏文件夹"
A="$HOME/Applications/游戏-原版.app"
B="$HOME/Applications/游戏-社区版.app"
"$K" export "$G" "$A"
"$K" export "$G" "$B" --host build/OfflineHost/S2ArmGame.app
"$K" verify "$B"
```

导出器会校验镜像清单、签名和宿主。请仅导出信任的本地库。宿主在 sandbox-exec 禁止网络的配置下启动，依赖本机仍支持该系统工具。局域网、在线更新和网络服务不可用。离线限制用于阻止进程联网，不能替代对不可信代码的安全隔离。

## 版本与存档

从 verify 输出第一列取 16 位游戏 ID。pin 记录 App 路径及签名元数据摘要。每次 pin 加一条历史，rollback 回到上一次选择。不要删除旧 App，移动后重新 pin。双击固定文件始终打开那一版，run 跟随所选版本。

```bash
ID=$("$K" verify "$B" | awk '{print $1}')
"$K" pin "$A"
"$K" pin "$B"
"$K" run "$ID"
# 退出后可回到 A
"$K" rollback "$ID"
```

同 ID 共享独立存档，保存在 ~/Library/Application Support/S2ArmOffline/游戏ID/data，包含 saves、SaveData 和游玩时间。切换前退出所有该游戏实例，先备份。restore 只接受同 ID 已验证备份，覆盖前另存当前数据。不同游戏补丁版本是否能读旧档由游戏本身决定。回退 App 不会自动回退存档。即时快照与着色器缓存不跨版本恢复。

```bash
"$K" backup "$A"
# 把下面的时间戳替换为上一步输出目录的最后一段
"$K" restore "$B" 20270102-120000-123456
```

## AI 回归和兼容性

```bash
"$K" smoke
"$K" test
"$K" build
"$K" probe "$A"
"$K" probe "$B"
"$K" report
# 需要一次构建、测试、导出和探测时，输出路径必须全新
"$K" regress "$G" "$HOME/Applications/游戏-实验01.app"
```

probe 使用隔离临时玩家目录，不写正式存档。采集宿主日志、可用的 frames.tsv 和第 1、60、180 帧的 PNG。最多约 60 秒，主动停止记 124。只有图像或有效帧间隔才记录 frame-observed。没出帧不等于游戏不兼容，可能是启动慢或后端不支持采集。FPS 优先按有效 wall_us 计算，缺失则尝试日志，仍缺则留空。时间短、起始场景和截图都会影响性能，不用作正式基准。

结果在 ~/Library/Application Support/S2ArmOffline/compatibility.sqlite3 和对应游戏 runs 目录。手动实测后可用以下命令记录，状态可选 playable、issues、broken、untested，只有实测过才用 --fps 填值。

```bash
"$K" note "$B" untested --issue "待测试进入主菜单及读档"
"$K" report > "$HOME/Desktop/s2arm-results.jsonl"
```

可给本机 AI 的指令

> 阅读 tools/mac_offline/README.md，只用已授权的本地数据。先运行 kit test，针对原版和候选版分别执行 probe，对比 report.json、host.log、帧间隔和同帧截图。区分未采集、未出帧、崩溃、渲染错误。只在新分支改一个可复现问题，补回归测试，用新的输出文件名复测。不要上传游戏、截图、存档或本机路径。改动着色器翻译器后需用当前源码重新生成着色器库，不能把仅替换宿主当作新翻译器已生效。

## 社区补丁与恢复

- #3576 保留新版首次写入语义并整合分平面反馈快照。#3418 保留新版 Cx 读路径，合并向量读取。#3449 处理池表循环，#3440 保留新版加锁与专用化函数。重新编译翻译器，旧库全部标记需重新生成。未拿真实游戏着色器集合逐键验证。
- #3592 的改动上游已随 #3591 进入 218c4af50。源码保留这些改动，官方 v0.8.6 界面依旧是发行版。wrhsan 手柄改动从 v0.8.6 对应分支移植。保留 nevenhsu 的分支供以后逐项比较。
- 相同 fork 网络的来源收在 S2Arm-network.bundle。GitHub 保存分支的 mac-preservation 目录提供补丁及恢复指南，保留原主分支。仅在本地保存依赖和安装介质。
- 完整备份要一起复制 ~/S2Arm-2026-12-29/refresh、~/NX-port-preservation、本地游戏库、独立 App、~/Library/Application Support/S2ArmOffline 到另一块磁盘。本机的多个文件夹无法防止磁盘故障。工作目录未提交改动需另存。Xcode、SDK、Metal 工具链仍需有兼容的本机安装。
