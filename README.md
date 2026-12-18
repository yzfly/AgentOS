<div align="center">
  <img src="rootfs/opt/agentos/mark.svg" width="76" alt="AgentOS">
  <h1>AgentOS</h1>
  <strong>Agent 原生，以人为本。</strong><br>
  Agent-Native. Human-Centered.
  <h2><a href="https://github.com/yzfly/AgentOS/releases/download/v0.16.0-preview.1/AgentOS-0.16-H4.43p2-x86_64.iso">下载 AgentOS ISO · x86_64 · 1.07 GiB</a></h2>
  <p><strong><a href="https://github.com/yzfly/AgentOS/releases/download/v0.16.0-preview.1/AgentOS-0.16-H4.43p2-Start.tar.gz">下载启动包 · 73 MiB</a>　·　<a href="https://github.com/yzfly/AgentOS/releases/download/v0.16.0-preview.1/ARTIFACTS.sha256">下载校验文件</a>　·　<a href="INSTALL.md">安装与使用图解</a></strong></p>
  <p><a href="https://github.com/yzfly/AgentOS/releases/tag/v0.16.0-preview.1">Developer Preview 1</a> · Linux x86_64 主机 · QEMU 虚拟机 · 未签名</p>
</div>

AgentOS 是一个以对话为桌面的实验性 Linux 系统。告诉它你想做什么，Agent 可以调用工具、写代码、处理文件。你可以随时打开原文、接手编辑，将结果留在自己的工作目录里。

## 第一次启动

在 Linux x86_64 桌面上[安装 QEMU 和依赖](INSTALL.md#准备主机)。下载上方**全部三个文件**，放在同一个新文件夹内。下载后为个人盘至少留出 8 GiB 空间。请使用普通账户和测试资料，仅在虚拟机中试用。

打开这个文件夹，在终端运行以下命令。两个文件均显示 `OK` 后，会自动解压并打开图形启动器。

~~~sh
sha256sum -c ARTIFACTS.sha256 &&
tar -xzf AgentOS-0.16-H4.43p2-Start.tar.gz &&
cd AgentOS-0.16-H4.43p2-Start &&
./agentos --gui
~~~

- **先看看桌面**　点「仅试用」→「开始试用」。关机后本次文件会清除。
- **保存自己的工作**　点「安装到虚拟盘」→「确认安装」→「启动 AgentOS」。设置用户名和密码，点「创建并进入」。以后在解压目录运行 `./agentos` 即可。
- **试第一个任务**　在对话框输入「比较示例」。看看两份公告的票价差在哪里，写下判断并保存。无需下载模型或配置 API 密钥。

[纯终端安装](INSTALL.md#纯终端安装) · [常见问题](INSTALL.md#常见问题) · [备份与恢复](INSTALL.md#保护和恢复个人盘) · [源码与第三方声明](DISTRIBUTION.md) · [重建记录](docs/rebuild/README.md)

![首次进入 AgentOS。对话在中间，文件、浏览器、文档、媒体和终端在左侧。](docs/images/first-full-1.png)

<p><a href="#浏览器和网页">浏览器</a> · <a href="#手机上的任务">手机</a> · <a href="#日常桌面">桌面</a> · <a href="#离线试一试">离线试一试</a> · <a href="PREVIEW-1.md">预览版范围</a> · <a href="CONTRIBUTING.md">参与开发</a></p>

## 一句话开始，一份文件结束

下面的图可以点开看原图。先看 0.16-H4.43p2 在 1280 × 800 虚拟机里的实际操作。后面另列 Android 手机端、窄屏实验和早期桌面，方便区分不同环境。

### 浏览器和网页

输入「search the web for rust」，对话里直接出现 5 条摘要。展开列表，勾选 Rust 官网和一篇中文教程。

| 在对话里查看搜索结果 | 选择要核对的网页 |
| :---: | :---: |
| [![在对话里查看搜索结果](docs/images/pending.png)](docs/images/pending.png) | [![选择要核对的网页](docs/images/search-pick.png)](docs/images/search-pick.png) |

想看看网站本来的样子，直接在旁边打开。左侧保留对话，右侧可以阅读、滚动，也可以把当前页加入比较。

| Rust 官网 · 英文首页 | 菜鸟教程 · 中文入门页 |
| :---: | :---: |
| [![Rust 官网 · 英文首页](docs/images/rust-web.png)](docs/images/rust-web.png) | [![菜鸟教程 · 中文入门页](docs/images/tutorial.png)](docs/images/tutorial.png) |

换一个问题，搜索 Python。左侧留着搜索结果，右侧可以从官网进入文档，或切换到另一条结果里的在线编辑器。下图仅展示浏览和阅读。

| 第二次搜索 · Python | Python 官网与示例代码 |
| :---: | :---: |
| [![第二次搜索 · Python](docs/images/python-search.png)](docs/images/python-search.png) | [![Python 官网与示例代码](docs/images/python-official.png)](docs/images/python-official.png) |

| Python 官方文档 | Online Python 编辑器 |
| :---: | :---: |
| [![Python 官方文档](docs/images/python-library.png)](docs/images/python-library.png) | [![Online Python 编辑器](docs/images/python-code.png)](docs/images/python-code.png) |

这次我们关心两件事，去哪里找文档，页面如何解释内存安全。系统保留了网页地址和可复查的摘录。多行都匹配时，可以亲自选一句。

| 核对本次读取的范围 | 选择要引用的原文 |
| :---: | :---: |
| [![核对本次读取的范围](docs/images/page-permission.png)](docs/images/page-permission.png) | [![选择要引用的原文](docs/images/quote.png)](docs/images/quote.png) |

| 正文直读 · 核对两份来源 | 多行命中时查看上下文 |
| :---: | :---: |
| [![正文直读 · 核对两份来源](docs/images/read-both.png)](docs/images/read-both.png) | [![多行命中时查看上下文](docs/images/memory-open.png)](docs/images/memory-open.png) |

在直接读取测试中，虚拟机使用隔离的加密 DNS，两个网站都返回了正文。断网重启后，仍能在「最近文件」里找到报告，打开后可以逐条核对原文和判断。

[![断网重启后重新打开 rust.md，查看两条原文引用和自己的判断](docs/images/direct-report.png)](docs/images/direct-report.png)

另一轮测试的网络把域名解析到了保留地址，系统停止连接。我们在内置浏览器中逐页确认后，使用快照继续比较。断网时，更新失败的网页会保留旧快照。下图是快照任务断网重开后的结果。

| 更新失败时保留所选材料 | 重新打开含引用和判断的报告 |
| :---: | :---: |
| [![更新失败时保留所选材料](docs/images/offline-retry-small.png)](docs/images/offline-retry-small.png) | [![重新打开含引用和判断的报告](docs/images/judgment.png)](docs/images/judgment.png) |

## 手机上的任务

**Android 客户端 · Mobile 05、07、08**　手机上可以先整理需求，也可以完成整次比较。这里用两份虚构的公园公告演示，开放时间相同，日票分别标了 68 元和 78 元。

| 从手机首页开始 | 填写要比较的问题 | 发现两份票价不同 |
| :---: | :---: | :---: |
| [![从手机首页开始](docs/images/mobile-home.png)](docs/images/mobile-home.png) | [![填写要比较的问题](docs/images/mobile-compare.png)](docs/images/mobile-compare.png) | [![发现两份票价不同](docs/images/mobile-prices.png)](docs/images/mobile-prices.png) |

| 看清原文中的报价 | 对照两页网页摘录 | 整理票据照片 |
| :---: | :---: | :---: |
| [![看清原文中的报价](docs/images/mobile-source.png)](docs/images/mobile-source.png) | [![对照两页网页摘录](docs/images/mobile-pages.png)](docs/images/mobile-pages.png) | [![整理票据照片](docs/images/mobile-receipts.png)](docs/images/mobile-receipts.png) |

也可以把草稿交给电脑。接收后先核对问题和网址，再决定是否读取。下图来自 Mobile 08 与 H4.21 的局域网交接测试。

| 在电脑上核对手机草稿 | 把结论留在 Markdown 文档里 |
| :---: | :---: |
| [![在电脑上核对手机草稿](docs/images/handoff-desktop.png)](docs/images/handoff-desktop.png) | [![把结论留在 Markdown 文档里](docs/images/handoff-report.png)](docs/images/handoff-report.png) |

**语音和键盘**　前两张来自 Android 客户端，第三张是 Linux 桌面在 390 像素宽度下的点墨输入界面。

| 选择听写模型 | 核对口述草稿 | 通过屏幕键盘输入拼音 |
| :---: | :---: | :---: |
| [![选择听写模型](docs/images/mobile-speech.png)](docs/images/mobile-speech.png) | [![核对口述草稿](docs/images/mobile-draft.png)](docs/images/mobile-draft.png) | [![通过屏幕键盘输入拼音](docs/images/pinyin.png)](docs/images/pinyin.png) |

**Linux 窄屏布局 · H4.30 至 H4.34 和浏览器开发版**　以下是 GTK 与 WebKit 的窗口测试。手机端应用和 Linux 窄屏界面分别验证，ARM 手机整机启动仍需单独测试。

| 按住说话 | 为不同段落选择模型 | 核对识别结果 |
| :---: | :---: | :---: |
| [![按住说话](docs/images/dictation.png)](docs/images/dictation.png) | [![为不同段落选择模型](docs/images/segments.png)](docs/images/segments.png) | [![核对识别结果](docs/images/transcript.png)](docs/images/transcript.png) |

| 查看 PDF | 核对票据金额 | 播放测试视频 |
| :---: | :---: | :---: |
| [![查看 PDF](docs/images/pdf.png)](docs/images/pdf.png) | [![核对票据金额](docs/images/receipt-check.png)](docs/images/receipt-check.png) | [![播放测试视频](docs/images/video.png)](docs/images/video.png) |

窄屏下浏览器菜单会折叠，系统设置采用单列滚动布局。下面两张网页截图来自本地测试页，用来观察图片尚未载入时的交互。

| 浅色浏览器菜单 | 深色浏览器菜单 | 竖屏网络设置 |
| :---: | :---: | :---: |
| [![浅色浏览器菜单](docs/images/waiting.png)](docs/images/waiting.png) | [![深色浏览器菜单](docs/images/dark.png)](docs/images/dark.png) | [![竖屏网络设置](docs/images/network.png)](docs/images/network.png) |

## 日常桌面

**换一种用法 · 0.15 开发版**　需要直接操作应用时，可以切换到窗口模式。系统和对话入口仍留在顶部。

| 窗口模式与底部应用栏 | 按类别浏览应用商店 |
| :---: | :---: |
| [![窗口模式与底部应用栏](docs/images/window-mode.png)](docs/images/window-mode.png) | [![按类别浏览应用商店](docs/images/app-store.png)](docs/images/app-store.png) |

**写文档和算费用 · 0.7 与 0.13**　左侧保留对话，右侧打开可以继续编辑的文件。

| 起草会议记录 | 在费用表中核对合计 |
| :---: | :---: |
| [![起草会议记录](docs/images/minutes.png)](docs/images/minutes.png) | [![在费用表中核对合计](docs/images/spreadsheet.png)](docs/images/spreadsheet.png) |

**系统设置 · 0.13、0.15 与 H4.34**　从状态栏检查电量和音量，打开网络设置，按需要下载本地模型。图中展示的是设置界面，VPN 节点和具体硬件支持仍在验证。

| 电量、声音和快捷开关 | 查看网络诊断结果 |
| :---: | :---: |
| [![电量、声音和快捷开关](docs/images/quick-controls.png)](docs/images/quick-controls.png) | [![查看网络诊断结果](docs/images/connection.png)](docs/images/connection.png) |

| 按需选择模型 | 听写和朗读偏好 |
| :---: | :---: |
| [![按需选择模型](docs/images/models.png)](docs/images/models.png) | [![听写和朗读偏好](docs/images/voice.png)](docs/images/voice.png) |

| 用屏幕键盘创建用户 | 查找城市和时区 |
| :---: | :---: |
| [![用屏幕键盘创建用户](docs/images/keyboard.png)](docs/images/keyboard.png) | [![查找城市和时区](docs/images/timezone.png)](docs/images/timezone.png) |

**浏览和整理 · 开发桌面**　左图用模拟站点复现慢加载，右图是本地文件查找示例。

| 浏览器内的更多操作 | 在工作目录里查找文件 |
| :---: | :---: |
| [![浏览器内的更多操作](docs/images/reading-menu.png)](docs/images/reading-menu.png) | [![在工作目录里查找文件](docs/images/file-search.png)](docs/images/file-search.png) |

### 第一次开机

| 选择空白虚拟盘或试用桌面 | 创建第一个本地用户 |
| :---: | :---: |
| [![选择空白虚拟盘或试用桌面](docs/images/installer.png)](docs/images/installer.png) | [![创建第一个本地用户](docs/images/account.png)](docs/images/account.png) |

上面两张来自 H4.43p2。当前只在隔离虚拟机中验证安装，请勿将安装脚本指向日常使用的电脑或硬盘。

## 离线试一试

两张公告写着同样的开放时间，日票却分别标价 68 元和 78 元。下面的示例调用桌面使用的比较引擎，找出差异、加入示例判断，生成 Markdown，再从磁盘重新打开任务并校验文件。

在 Linux 上准备 Git 和 Python 3.11 或更新版本。下载源码后，示例只用 Python 标准库，无需管理员权限、模型、API 密钥或网络。

```sh
git clone https://github.com/yzfly/AgentOS.git
cd AgentOS
python3 -IB examples/offline.py
```

终端会打印两条报价和「两份资料的票价不同，出发前请向售票处确认。」示例在临时目录中运行，退出后自动清理。可以修改 [示例中的判断](examples/offline.py) 再跑一遍。它只演示本地任务，不会启动桌面或调用在线搜索。

## 我们在探索什么

我们想知道，操作系统能为 Agent 做到哪一步。一个人说出目标后，Agent 能否识别设备能力，优先使用已有工具，遇到缺口时编写适合当前环境的程序？人在中途改变主意、换设备或失去网络时，能否看懂进度并接着做？

Agent 也参与了这个系统自身的开发，从编写代码到启动虚拟机、检查界面和记录失败。我们把可复验的结果和未解决的问题一起写进[首版记录](PREVIEW-1.md)。[Omarchy](https://github.com/basecamp/omarchy) 等项目在 Linux 桌面设计和日常使用上已有许多值得学习的实践。AgentOS 还在早期，现阶段把精力放在人和 Agent 如何共同完成一项能留下成果的任务上。

## 从哪里读代码

| 想了解的内容 | 从这里开始 |
| --- | --- |
| 对话桌面、窗口与系统控制 | [桌面入口](rootfs/opt/agentos/desktop.py) · [界面](rootfs/opt/agentos/desk.js) · [样式](rootfs/opt/agentos/desk.css) |
| Agent 怎样认识系统 | [内置 Skill](rootfs/etc/agentos/skel/.freehand/skills/agentos/SKILL.md) · [agentos 命令](rootfs/usr/local/bin/agentos) · [TokenCode](token-src) |
| 资料从搜索到成稿 | [搜索接口](rootfs/opt/agentos/web_search.py) · [任务与证据](rootfs/opt/agentos/comparison.py) · [纯终端操作](rootfs/opt/agentos/compare_cli.py) |
| 安装与用户环境 | [启动器](launcher) · [安装器](installer) · [工作目录](rootfs/opt/agentos/workspace.py) |
| 输入、语音和设备 | [点墨](input) · [语音](voice) · [硬件服务](rootfs/opt/agentos/hardwared.py) · [移动端实验](mobile) |

[构建说明与来源](CONTRIBUTING.md) · [一般反馈](https://github.com/yzfly/agentos-support/issues/new?template=bug.yml) · [私密报告安全问题](SECURITY.md)

AgentOS 自有代码采用 [Apache-2.0](LICENSE)。TokenCode、FreeHand、点墨、图标和其他上游组件保留各自许可。品牌图稿另行处理，详见[许可范围](LICENSING.md)。LightSearch 的私有源码与二进制均未放入本仓库。
