# 系统盘重建记录

本次用 H4.43p2 做对照。重建验证件没有公开下载，摘要仅用于辨认这轮测试。

| 实测项目 | 结果 |
| --- | --- |
| ISO 大小 | 1,153,871,872 字节 |
| ISO SHA-256 | `c373717d2bf5067c4995f09a28496e2fdc0b731502c191dfdc870c2a2096e68d` |
| system.raw SHA-256 | `200f4afd26ba450c85faf17b9e590de57aa42e6ded8a9dc7272998aaaf27a0ea` |
| 安装介质冷启动 | 79.08 秒到安装器就绪，16 GiB 空白虚拟盘无写入 |
| 系统盘单独启动 | 临时写层，68.85 秒到首次欢迎页 |

两次都在 QEMU TCG 的 BIOS 模式下完成，2 核、3072 MiB、断网。耗时为单次观察。UEFI 只核对了启动记录。两次启动分开进行，尚未用这张新 ISO 跑完安装与建号。

| 安装介质 | 系统盘 |
| --- | --- |
| ![安装器](../images/rebuilt-installer.png) | ![首次欢迎页](../images/rebuilt-welcome.png) |

## 系统盘怎样生成

从原候选取文件摘要、路径、链接目标和权限作为对照。另建空目录，从构建缓存、系统基础树、软件包及编译结果逐一取回 23,587 个内容相符的普通文件。生成新的 ext4 分区后复核 29,190 个目录项的类型、权限、用户和组，运行 e2fsck。重新生成 BIOS 引导区、EFI 分区、压缩文件和 ISO。此前曾直接复用旧 agentos.sfs，本次从新磁盘压缩生成。

[封装脚本](image.sh)和[文件属性校验](fs.py)记录从准备好的文件树到 ISO 的步骤。用 [Debian 容器](../../installer/Dockerfile)运行，工作目录必须为空白构建目录，内含 tree 和 attributes.json。属性表将每个相对路径映射到包含文件类型的模式、UID、GID 和链接目标。另需把本目录映射为 /build，把 [EFI 配置](uefi.cfg) 映射为 /uefi.cfg，把重建好的安装内核、initrd 与菜单所在目录映射为 /newboot。容器内执行 bash /build/image.sh。不要挂载宿主磁盘。

目录树仍依赖历史构建文件。406 个单独下载的 Alpine 包通过验签，另外两个旧版本 linux-virt 6.18.67-r0、sqlite-libs 3.53.4-r0 在本轮尝试的镜像站未能取回。八条基础系统记录另由 minirootfs 提供。上述脚本只覆盖封装阶段，公开仓库还不能独立生成所有输入。

## 分发材料

- [Debian 源码表](debian.tsv)依次为源码包名、版本、成员数、dsc 文件 SHA-256。通过 Debian 签名索引核对密钥环，核验 38 份源码描述文件的签名和成员摘要。范围含构建工具、运行库与输入法数据。
- [固件清单](firmware.tsv)记录 1,089 个普通文件及其软件包。内容与九个通过签名验证的 Alpine 包相同。已在分发材料中补入 [Realtek 声明](LICENCE.rtlwifi_firmware.txt)。
- [分发说明](../../DISTRIBUTION.md)列出对应的附件和适用声明。私有 LightSearch 仅随系统分发指定二进制。

## 从本次公开预览版构建

以下命令以公开版 ISO 为预编译组件来源，重新建立可编辑目录树。先在 Linux 上准备 Docker 和至少 24 GiB 的可用空间。在本标签源码根目录放入原始 ISO。没有挂载宿主块设备的需要。

~~~bash
docker build -t agentos-dp1-tools -f installer/Dockerfile .
out=$(mktemp -d "$PWD/agentos-build.XXXXXX")
docker run --rm --network none --cap-drop ALL --security-opt no-new-privileges \
  -u "$(id -u):$(id -g)" -w /work \
  -v "$out:/work" \
  -v "$PWD/AgentOS-0.16-H4.43p2-x86_64.iso:/release.iso:ro" \
  -v "$PWD/docs/rebuild:/build:ro" \
  -v "$PWD/docs/rebuild/uefi.cfg:/uefi.cfg:ro" \
  -v "$PWD/rootfs:/source/rootfs:ro" \
  -v "$PWD/installer:/source/installer:ro" \
  agentos-dp1-tools bash /build/bootstrap.sh
(cd "$out" && sha256sum -c proof/ISO.sha256)
~~~

[入口](bootstrap.sh)先核对本版原始 ISO，读取目录、链接与权限。[文件核对](bootstrap.py)按顺序计算 23,587 个普通文件的摘要，并核对清单整体摘要。然后用仓库 rootfs 下的同名源文件覆盖相应内容，重建安装器、文件系统和光盘。结果是新目录里的 rebuilt.iso。修改过的镜像请另行命名，在隔离虚拟机验证。原始启动器严格绑定官方预览版的 SHA-256，不能与自制 ISO 混用。

本标签的原始源码覆盖 111 个同名文件。与 ISO 比较时，services.py 有一处注释省去了测试设备代号，运行逻辑相同。若自行修改源码，日志中的 MODIFIED 会列出其他内容差异。

该流程已在断网构建容器里实测，输入为发布页 ISO、安装器与公开源码。生成的验证件 SHA-256 为 `7545bec35f5da53fa2eb06250c4035abe6fd40b70e606c72f865b5b0536b4032`。在 QEMU BIOS 下冷启动，55.17 秒到达安装器，空白测试盘无写入。此摘要仅用于追踪一次重建，下载时请以 ARTIFACTS.sha256 为准。
