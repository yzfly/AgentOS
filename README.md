<div align="center">
  <img src="rootfs/opt/agentos/mark.svg" width="76" alt="AgentOS">
  <h1>AgentOS</h1>
  <strong>Agent 原生，以人为本。</strong><br>
  Agent-Native. Human-Centered.
  <p><a href="#离线试一试">离线试一试</a> · <a href="PREVIEW-1.md">首版进度</a> · <a href="https://github.com/yzfly/agentos-support/issues/new?template=pilot.yml">报名试用</a> · <a href="CONTRIBUTING.md">参与开发</a></p>
</div>

AgentOS 是一个以对话为桌面的实验性 Linux 系统。告诉它你想做什么，Agent 可以调用工具、写代码、处理文件。你可以随时打开原文、接手编辑，将结果留在自己的工作目录里。

![首次进入 AgentOS。对话在中间，文件、浏览器、文档、媒体和终端在左侧。](docs/images/first-full-1.png)

**当前开放源码预览 0.16-H4.43p2。** 可以在 Linux 上离线运行下方示例。截图来自 x86_64 虚拟机内的开发候选，公开 ISO 和启动包仍在验收。仓库暂不具备从零重建整张镜像的全部输入。

## 一句话开始，一份文件结束

在对话框里输入「search the web for rust」。搜索工具直接返回 5 条摘要。你可以先判断哪些值得看，再选择要读的原文。

![对话里出现 Rust 搜索结果，并标明尚未读取原文](docs/images/pending.png)

这次测试选择了 Rust 官网和一篇中文教程。测试网络下直接读取受阻，我们在浏览器打开网页，确认后用页面快照比较。右侧的报告保留了原文行号。遇到没有证据支持的项目，它会显示「未找到」。

![并排查看对话与 rust.md，核对引用和个人判断](docs/images/judgment.png)

如果断网，先前核对过的材料仍在，旧快照会标出更新时间和重试失败原因。这次在虚拟机里写下「needs verification」，保存为 `~/agent/rust.md`，关机后断网重启，读回的文件与原件逐字节一致。

<details>
<summary>查看断网重试和首次安装界面</summary>

![断网重试时保留已读材料与选择](docs/images/offline-retry-small.png)

安装助手提供试用桌面和安装到空白磁盘两条路径。图中是专门创建的虚拟磁盘。现阶段请勿将安装脚本指向日常使用的电脑或硬盘。

![在虚拟机中选择空白磁盘，或先试用桌面](docs/images/installer.png)
</details>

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

Agent 也参与了这个系统自身的开发，从编写代码到启动虚拟机、检查界面和记录失败。我们把可复验的结果和未解决的问题一起写进[首版记录](PREVIEW-1.md)。[Omarchy](https://github.com/basecamp/omarchy) 等项目在 Linux 桌面设计和日常使用上已有许多值得学习的实践。AgentOS 还在早期，现阶段把精力放在一件事上，让人和 Agent 共同完成一项能留下成果的任务。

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
