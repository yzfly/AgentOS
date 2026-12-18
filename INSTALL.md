# 在 Linux 上启动 AgentOS Developer Preview 1

这是 x86_64 虚拟机预览版。请用普通账户和临时资料，在 QEMU 里试用。避免把系统写入物理磁盘。预览版未签名，SHA-256 可以检查文件是否一致，无法验证发布者身份。

## 准备主机

在 Linux 主机的终端中准备依赖。启动器会在个人目录创建虚拟盘，安装过程无需 U 盘或物理磁盘分区。

- **架构与内存**　运行 `uname -m` 应显示 `x86_64`。虚拟机默认分配 4 GiB 内存和 2 个虚拟 CPU，主机还需要留出运行桌面的内存。
- **磁盘**　下载后，个人数据所在分区还需至少 8 GiB 可用空间。个人虚拟盘容量为 16 GiB，按实际写入占用空间。模型和备份另计。
- **软件**　Python 3.10+、支持 9p 的 QEMU x86_64、qemu-img、xorriso、unsquashfs、e2fsck 和 resize2fs。图形模式还需要 QEMU GTK、PyGObject、GTK 3、Fontconfig 与 SVG 支持。

以 Debian 12 为例，先安装基础工具。只有安装主机软件包需要管理员权限。

~~~sh
sudo apt update &&
sudo apt install python3 qemu-system-x86 qemu-system-common qemu-utils xorriso squashfs-tools e2fsprogs xz-utils curl ca-certificates
~~~

有桌面环境时再安装图形组件。服务器可跳过，解压后按[纯终端安装](#纯终端安装)操作。

~~~sh
sudo apt install qemu-system-gui python3-gi gir1.2-gtk-3.0 fontconfig librsvg2-common
~~~

## 下载三个文件

将这三个附件放到同一个新目录，保留原始文件名。

- [AgentOS-0.16-H4.43p2-x86_64.iso](https://github.com/yzfly/AgentOS/releases/download/v0.16.0-preview.1/AgentOS-0.16-H4.43p2-x86_64.iso)
- [AgentOS-0.16-H4.43p2-Start.tar.gz](https://github.com/yzfly/AgentOS/releases/download/v0.16.0-preview.1/AgentOS-0.16-H4.43p2-Start.tar.gz)
- [ARTIFACTS.sha256](https://github.com/yzfly/AgentOS/releases/download/v0.16.0-preview.1/ARTIFACTS.sha256)

[完整发布页](https://github.com/yzfly/AgentOS/releases/tag/v0.16.0-preview.1)还提供[第三方声明、对应源码与构建说明](DISTRIBUTION.md)。普通试用无需下载各份源码归档。

也可以在主机终端一次下载这三个文件。选用下面的命令时，请在新目录中执行。下载中断可以重新运行。

~~~sh
base=https://github.com/yzfly/AgentOS/releases/download/v0.16.0-preview.1
for file in AgentOS-0.16-H4.43p2-x86_64.iso AgentOS-0.16-H4.43p2-Start.tar.gz ARTIFACTS.sha256
do
  curl -fL --retry 3 -C - -o "$file" "$base/$file" || break
done
~~~

## 校验并解压

在存放三个文件的目录里，以普通用户执行。两个文件都应显示 `OK`。若出现 `FAILED`，请停止并重新下载有问题的文件。保留 ISO 在解压目录旁边。

~~~sh
sha256sum -c ARTIFACTS.sha256 &&
tar -xzf AgentOS-0.16-H4.43p2-Start.tar.gz &&
cd AgentOS-0.16-H4.43p2-Start
~~~

接下来从图形或纯终端中选一种。两种方式使用同一个个人盘，只需安装一次。

## 图形安装与首次登录

在刚进入的解压目录执行 `./agentos --gui`。如果没有自动识别镜像，点「选择 ISO 文件」，选中刚下载的 `.iso`。

| 你想做什么 | 操作 | 关机之后 |
| --- | --- | --- |
| 先看桌面 | 点「仅试用」，在虚拟机里点「开始试用」 | 本次文件清除，个人盘不会挂载 |
| 长期保留工作 | 点「安装到虚拟盘」，核对目录，点「确认安装」 | 账户、设置和文档保存在个人盘 |

安装完成后点「启动 AgentOS」。输入用户名，例如 `lin`，再输入两遍密码，点「创建并进入」。用户名以小写英文字母开头，可包含小写字母、数字、短横线和下划线，最长 24 个字符。密码为 8 至 128 个字符。

| 创建本地用户 | 登录后的对话桌面 |
| :---: | :---: |
| [![首次创建用户](docs/images/account.png)](docs/images/account.png) | [![对话桌面](docs/images/first-full-1.png)](docs/images/first-full-1.png) |

**第一次使用**　在对话框输入「比较示例」，核对 68 元和 78 元两份票价，写下自己的判断，保存到虚拟机里的 `~/agent`。这个任务无需联网或模型。要继续联网试用，请看[直接搜索](#直接搜索)。

**下次启动**　在系统内正常关机，等虚拟机退出。回到主机上的 `AgentOS-0.16-H4.43p2-Start` 目录运行 `./agentos`，用原账户登录，从「最近文件」打开上次保存的文档。切换用户时可在登录页选「创建新用户」。

## 纯终端安装

在主机解压目录运行。已安装的用户只运行第二行。请先关闭正在使用同一虚拟盘的图形会话。

~~~sh
./agentos --install --headless &&
./agentos --headless
~~~

1. 看到 `Login:` 时，首次输入 `/new`，按提示输入用户名和两遍密码。输入密码时屏幕不会显示字符。已有账户直接输入用户名。
2. 登录后在虚拟机中执行 `agentos --help` 查看命令。可用 `pwd` 查看当前工作目录。主机上的 `./agentos` 负责启动虚拟机，虚拟机内的 `agentos` 用来操作系统。
3. 输入 `exit` 退出账户。在 `Login:` 处输入 `/poweroff`，再输入 `yes` 正常关机。下次在主机解压目录运行 `./agentos --headless`。

## 常见问题

| 现象 | 处理方式 |
| --- | --- |
| 找不到 ISO 或校验文件 | 检查三个下载文件是否在一起、文件名是否多了 `(1)`。在下载目录执行校验，在解压出的子目录里启动。 |
| 找不到 GTK 或图形窗口 | 检查图形组件，确认在 Linux 桌面终端执行。若使用 SSH 连接服务器，优先使用纯终端模式。 |
| 安装提示空间不足 | 用 `df -h "${XDG_DATA_HOME:-$HOME}"` 检查个人盘所在分区，留足空间再试。 |
| 提示已存在个人盘 | 直接运行 `./agentos` 或 `./agentos --headless`。不要覆盖原盘。 |
| 启动慢，提示正在使用软件模拟 | 主机当前无法使用 KVM。软件模拟可继续启动，速度较慢。 |
| 重启后文档不见了 | 确认上次选择了安装，并使用同一个主机用户、数据目录和 AgentOS 账户登录。试用会话不会保存文件。 |

## 直接搜索

在对话中输入「搜一下 Rust 官网」。发送一次就开始搜索，无需再点确认。点「停止搜索」可以中止。点「调整搜索」可以改词，按回车再搜。选择其他引擎会立即重新搜索。默认必应，选自动可能会查询多个引擎。

启用模型时，助手可以直接获取公开搜索摘要和链接并继续回答。命令行运行 `agentos search --json -- 'Rust 官网'`。只输入公开关键词，避免填写个人资料、私有网址或令牌。搜索不会自动打开网页、读取本地文件或把结果写入文档。手动选择分享来源的独立入口仍可使用。

## 进阶练习与旧版升级

1. 联网，输入「帮我搜索 Rust 编程语言官网」。回车后直接查看摘要和出处。点来源才会打开原文。搜索摘要可能有误，网站也可能要求验证。必要时用内置浏览器直接访问官网。
2. 比较两份真实资料，检查读取前的确认。尝试添加和删除条目，修改结论，返回后再试，保存并重启核对。遇到阻断请记录具体步骤和提示，保留原始文件。
3. 旧盘用户仅从已关机的 H4.43p1 标准盘运行 `./agentos --upgrade`。回退时关机，用旧启动器打开旧盘。两个版本各自保存，后续改动不会同步。首次试用无需升级。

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
