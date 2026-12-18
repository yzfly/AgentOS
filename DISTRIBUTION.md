# Developer Preview 1 分发与源码

[发布页](https://github.com/yzfly/AgentOS/releases/tag/v0.16.0-preview.1)同时提供安装镜像、启动器、构建材料和许可文件。自有源码依照 [Apache-2.0](LICENSE) 提供，另见 [NOTICE](NOTICE) 和 [许可范围](LICENSING.md)。各独立组件保留各自的条款。镜像包含只获准随系统提供的第三方二进制。再分发前请核对各组件的权利范围。

## 下载和核对

普通用户请按[安装说明](INSTALL.md)下载三个文件。需要核查全部附件时，在同一目录下载所有手工上传的文件，执行 `sha256sum -c SHA256SUMS`。GitHub 自动生成的仓库快照另按版本标签定位。此版未作发布者离线签名。

| 附件 | 内容 |
| --- | --- |
| AgentOS-0.16-H4.43p2-x86_64.iso | 面向 Linux x86_64 主机上 QEMU 的安装光盘 |
| AgentOS-0.16-H4.43p2-Start.tar.gz | 主机端启动器、图形和终端工具、计算组件 |
| ARTIFACTS.sha256 | 仅覆盖上述两个安装文件，解压前核对 |
| PRIVACY.md | 发出搜索请求、选择网页和保存资料的边界 |
| third-party-notices.tar.gz | 许可、署名、软件包及固件清单、LightSearch 随版授权记录 |
| alpine-1.tar、alpine-2.tar | 两份独立归档。含 Alpine 配方、源码与补丁，覆盖两个版本的内核和离线应用。完整固件仓库不另行打包 |
| debian-1.tar | 对应构建工具、运行库及词典数据的 38 组 Debian 源码描述文件、原件和补丁 |
| upstream-crates.tar | 原始 crates.io 依赖归档，覆盖构建所需的第三方开源 Rust 依赖 |
| supplemental-sources.tar.gz | 安装工具 e2fsprogs、系统盘 Ubuntu GRUB、Whisper 和 llama.cpp 的源码、补丁与构建材料 |
| GitHub Source code | 此标签下的桌面、系统服务、安装器、启动器、TokenCode、点墨、依赖锁和构建脚本 |

## 按组件定位

- 把两份 Alpine 归档展开到同一目录，合并其中的 alpine-1 和 alpine-2 目录内容。由声明包内 records/alpine.tsv、offline.tsv、hardware.tsv 确认二进制版本，再按 recipes.tsv 的来源和提交选择 APKBUILD。index.tsv 中的文件由 SHA-512 前 20 位、连字符和原文件名组成。将对应项按原名放入构建目录，核对配方中的完整 SHA-512，按 [Alpine 打包手册](https://wiki.alpinelinux.org/wiki/Creating_an_Alpine_package)构建。两个内核分别使用 6.18.68-r0 的 lts 配置与 6.18.67-r0 的 virt 配置。安装器另外使用 e2fsprogs 1.47.3-r0，配方提交为 00f1c5f4b16e16ff5dc6ac6dc97e8445e842fecb。
- Debian 与 Ubuntu 的每一组 .dsc 应与所列成员放在一起，用 `dpkg-source -x 文件名.dsc` 解开，按 debian/rules 和 debian/control 中的规则、依赖构建。[Debian 清单](docs/rebuild/debian.tsv)列出版本及描述文件摘要。ISO 引导工具为 Debian GRUB 2.12-9+deb13u4，系统盘内保留 Ubuntu 2.12-1ubuntu7.3 的引导模块。两者补丁不同。
- 自有程序、点墨及 TokenCode 参见[构建说明](CONTRIBUTING.md)。点墨按 GPL-3.0-or-later 提供。音频组件的构建入口见 voice/ 和补充归档中的 whisper/、llama/。CUDA 工具链由构建者按供应商条款自行准备，未作为 SDK 再分发。
- [固件清单](docs/rebuild/firmware.tsv)列出九份 Alpine 软件包中的原版固件及其摘要。保留相应原始声明。MiSans VF 来自[小米](https://hyperos.mi.com/font/download)，字体原件未修改，使用说明和协议位于系统 /usr/share/fonts/agentos。请勿将字体从系统中抽出单独分发。
- LightSearch 0.1.0 作为独立命令行工具提供，只有 SHA-256 为 `eeadd0d8e29257f46f8c4a4b5645f41ead9b6031929c9546ea07fa85b11c2217` 的二进制获准随此版系统分发。实现保留私有，开源依赖仍按各自许可提供。未附带 ClawVPN 私有核心、个人账户、模型权重或发布私钥。

## 复建范围

[从发行介质制作新 ISO](docs/rebuild/README.md)可复用当前公开版中的预编译软件包、系统配置和随版二进制。桌面源码和安装器可修改后重新打包。这个流程依赖已发布的二进制输入。不能仅凭 Git 仓库从源码构建所有组件，也不保证时间戳、分区标识或整个镜像逐字节一致。若对应源码、声明或附件遇到缺失，请在[支持仓库](https://github.com/yzfly/agentos-support/issues)提供组件名称和版本。
