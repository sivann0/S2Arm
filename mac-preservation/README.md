# Mac 离线开发备份

此目录在个人 fork 的独立保存分支上。工作基线为 96c8bfcd7435d4c14c8bedbbdb9003788c67d1c5，集成提交为 fc107d0fc2df0e2596b1d94db37fe122e6685fd2。请从下方 Git 包恢复后开发，当前分支根目录沿用旧版主线。

从个人仓库的 offline-2027-01-02 草稿附件取 S2Arm-network.bundle，与此处 Mac-integration.bundle 放在同一目录。草稿只有具备相应权限的账号能访问。校验后离线执行

```bash
shasum -a 256 -c SHA256SUMS
git clone -b jhaizhou-ops/main S2Arm-network.bundle S2Arm-Mac
git -C S2Arm-Mac fetch "$PWD/Mac-integration.bundle" local/mac-offline:local/mac-offline
git -C S2Arm-Mac switch local/mac-offline
git -C S2Arm-Mac fsck --connectivity-only
```

[安装、导出、回归和存档指南](mac_offline/README.md) 适用于恢复出来的工作目录。本机另有自包含的 S2Arm-Mac-full.bundle，可直接克隆 local/mac-offline。

[原分支指针](heads.txt) 均在网络包的 community 下。nevenhsu、wrhsan、shengyifan、bduan、freefrank、n06ody 和 jhaizhou-ops 的分支按作者分组。patches 是参考差异，原始 diff 依赖各自基线，不能直接顺序打在新版上。3591-3592 为上游合入记录。实际解决冲突和重编译的结果已在集成 Git 包中。

源码沿用上游 LICENSE 与第三方许可。未上传游戏、个人存档、证书、个人日志或本机下载的依赖。
