# 点墨 Linux 输入组件

这个压缩包适用于同架构的 Linux 图形环境。包含点墨 Rust 输入状态机、GTK 3 适配器、离线词典、33 套键盘布局、附加字体和一个可复制全文的输入板。AgentOS 桌面已经内置这些能力。独立输入板只处理自己的窗口，未注册为整个 Linux 发行版的全局输入法。

## 使用

1. 需要 Python 3、PyGObject、GTK 3、SQLite、Fontconfig 和中日韩字体。Debian 或 Ubuntu 的对应包为 python3、python3-gi、gir1.2-gtk-3.0、libfontconfig1、fonts-noto-cjk。Alpine 对应 python3、py3-gobject3、gtk+3.0、font-noto-cjk。
2. 在图形会话里解压并执行 ./start.sh。键盘随窗口宽度调整。点击语言按钮，选择全拼、九宫格、日语、韩语或其他语言。用 F8 收起或展开键盘，Ctrl + Space 切换英文和上一次选择的语言。
3. 试试输入 nihao、九宫格 64426 或日语 nihon。按空格选首项，点候选词选其他结果，Esc 清除组合。全拼也可使用数字选词。只有点击「复制全文」才会把文本放到系统剪贴板。关闭输入板前请先复制需要保留的内容。

## 集成

在 GTK 3 应用中创建一个包含编辑区的纵向 Gtk.Box，用 dianmo.Keyboard(window, box) 初始化。对 Gtk.Entry、Gtk.TextView 或 WebKit2.WebView 调用 keyboard.watch(widget)。保留实例到窗口关闭。不要给登录窗口启用词典，使用 login=True。Linux 后端以 UTF-8 管道交换当前组合状态，无需网络或语音模型。物理键盘布局使用标准 XKB 键位。桌面系统需提供触摸事件和字体。

Dianmo 0.2.10 的 dianmo-core 来自 yzfly/dianmo，版本记录和许可证保存在 dianmo 目录。AgentOS 使用 Linux 专用词典适配器，不包含 Windows 注入组件。词典数据来自 Rime 简体拼音和 SKK，布局来自 XKB，附加字体来自 Noto。日语以假名和单次词条转换为主，长句请分词输入。未移植 Windows 点墨的全部功能。
