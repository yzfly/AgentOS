# 在 Linux 上启动 AgentOS Developer Preview 1

这是 x86_64 虚拟机预览版。请用普通账户和临时资料，在 QEMU 里试用。避免把系统写入物理磁盘。预览版未签名，SHA-256 可以检查文件是否一致，无法验证发布者身份。

## 下载三个文件

将这三个附件放到同一个新目录，保留原始文件名。

- [AgentOS-0.16-H4.43p2-x86_64.iso](https://github.com/yzfly/AgentOS/releases/download/v0.16.0-preview.1/AgentOS-0.16-H4.43p2-x86_64.iso)
- [AgentOS-0.16-H4.43p2-Start.tar.gz](https://github.com/yzfly/AgentOS/releases/download/v0.16.0-preview.1/AgentOS-0.16-H4.43p2-Start.tar.gz)
- [ARTIFACTS.sha256](https://github.com/yzfly/AgentOS/releases/download/v0.16.0-preview.1/ARTIFACTS.sha256)

[完整发布页](https://github.com/yzfly/AgentOS/releases/tag/v0.16.0-preview.1)还提供[第三方声明、对应源码与构建说明](DISTRIBUTION.md)。普通试用无需下载各份源码归档。

## 准备主机

Linux x86_64 主机需安装 Python 3.10+、QEMU x86_64（含 9p）、qemu-img、xorriso、unsquashfs、e2fsck、resize2fs。图形启动器另需 QEMU GTK 后端、PyGObject、GTK 3、Fontconfig 和 SVG 支持。下载完成后在数据盘留出至少 8 GiB 可用空间。虚拟盘初始容量为 16 GiB，实际占用随写入增长，备份另需空间。

在下载目录执行以下命令。校验失败时请停止，重新下载文件。

~~~sh
sha256sum -c ARTIFACTS.sha256 &&
tar -xzf AgentOS-0.16-H4.43p2-Start.tar.gz &&
cd AgentOS-0.16-H4.43p2-Start &&
./agentos --gui
~~~

选择「安装到虚拟盘」，确认位置，完成后点「启动 AgentOS」。创建本地账户并登录。希望保留数据时请选择安装。没有图形环境时，在解压目录运行 `./agentos --install --headless`，安装完成后运行 `./agentos --headless`。终端登录界面输入 `/poweroff` 并确认可关机。

## 直接搜索

在对话中输入「搜一下 Rust 官网」。发送一次就开始搜索，无需再点确认。点「停止搜索」可以中止。点「调整搜索」可以改词，按回车再搜。选择其他引擎会立即重新搜索。默认必应，选自动可能会查询多个引擎。

启用模型时，助手可以直接获取公开搜索摘要和链接并继续回答。命令行运行 `agentos search --json -- 'Rust 官网'`。只输入公开关键词，避免填写个人资料、私有网址或令牌。搜索不会自动打开网页、读取本地文件或把结果写入文档。手动选择分享来源的独立入口仍可使用。

## 试着完成一件事

1. 不配置模型。先断网，在桌面输入「比较示例」。核对两份票价资料，改写结论，保存到工作目录 ~/agent。正常关机重启，重新登录检查文件。
2. 联网，输入「帮我搜索 Rust 编程语言官网」。回车后直接查看摘要和出处。点来源才会打开原文。搜索摘要可能有误，网站也可能要求验证。必要时用内置浏览器直接访问官网。
3. 比较两份真实资料，检查读取前的确认。尝试添加和删除条目，修改结论，返回后再试，保存并重启核对。遇到阻断请记录具体步骤和提示，保留原始文件。
4. 旧盘用户仅从已关机的 H4.43p1 标准盘运行 `./agentos --upgrade`。回退时关机，用旧启动器打开旧盘。两个版本各自保存，后续改动不会同步。首次试用无需升级。

## 保护和恢复个人盘

先在虚拟机内正常关机，等 QEMU 退出。以下命令在同一个主机终端运行。请把备份放在空间足够且仅自己能访问的位置。示例创建唯一目录，避免覆盖历史备份。

~~~sh
umask 077
disk="${XDG_DATA_HOME:-$HOME/.local/share}/AgentOS/host-0.14/installed-0.16-H4.43p2.qcow2"
backup=$(mktemp -d "$HOME/agentos-backup.XXXXXX") &&
cp --sparse=always "$disk" "$backup/disk.qcow2" &&
cmp "$disk" "$backup/disk.qcow2" &&
(cd "$backup" && sha256sum disk.qcow2 > SHA256SUMS) &&
printf '%s\n' "$backup"
~~~

恢复到新的数据目录并核对文件。保留原盘。每次启动该恢复副本都要使用同一个 XDG_DATA_HOME。

~~~sh
(cd "$backup" && sha256sum -c SHA256SUMS) &&
restored=$(mktemp -d "$HOME/agentos-restore.XXXXXX") &&
dir="$restored/AgentOS/host-0.14" &&
mkdir -p "$dir" &&
cp --sparse=always "$backup/disk.qcow2" "$dir/${disk##*/}" &&
qemu-img check "$dir/${disk##*/}" &&
XDG_DATA_HOME="$restored" ./agentos --headless
~~~

停止使用时先关机。若曾添加应用菜单，移除主机用户数据目录 applications 下的 ren.agentos.Start.desktop。移走解压目录和 ISO 后，虚拟盘和备份仍独立存在。确认备份可登录、文档完整后，再按需单独删除不再使用的测试副本。



## 使用边界与反馈

ISO 不含模型权重或 ClawVPN 核心。可用直连和手动代理。搜索会把关键词直接发给搜索服务。请阅读[搜索与隐私](PRIVACY.md)。首版验证集中在 Linux x86_64 的 QEMU BIOS 模式，其他主机、UEFI、裸机、ARM、手机、Android 应用和 GPU 加速均不在本次支持承诺内。

[报告一般问题](https://github.com/yzfly/agentos-support/issues)或[私报安全问题](https://github.com/yzfly/agentos-support/security/advisories/new)。请勿附虚拟盘、账号、令牌或含个人资料的日志。
