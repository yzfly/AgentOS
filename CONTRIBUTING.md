# 参与 AgentOS

初次参与可以从[离线示例](examples/offline.py)开始。试着换成缺少一项信息的两份公告，检查「未找到」和「两项不同」在报告里是否容易区分。

## 本地验证

在 Linux 源码根目录执行以下命令。前两条核对指定文件与本次候选记录的一致性。修改相关文件后应预期出现差异。摘要清单没有发布签名，不能单独证明来源。

```sh
sha256sum -c docs/payload.sha256
sha256sum -c docs/screenshots.sha256
python3 -IB examples/offline.py
python3 -IB tests/receipts.py
```

最后一项验证搜索摘要只交付一次、过期清理及并发读取。请在提交时说明操作环境、期望、实测结果和已知限制。只提供合成资料。不要提交密钥、真实账户、会话目录、虚拟盘、模型或完整日志。

## 代码与来源

- `rootfs/` 为候选系统中的桌面、CLI、系统接口和用户初始文件选集。它缺少内核、系统包、运行库等。请勿将它覆盖到宿主机。桌面接入和搜索组件之间的接口在 [web_search.py](rootfs/opt/agentos/web_search.py)。
- `launcher/` 来自同版启动包，`installer/` 包含制作安装介质的部分脚本。脚本依赖预先准备好的构建树，不能在新克隆中直接制作 ISO。
- `token-src/` 是本候选使用的 [TokenCode](https://github.com/yzfly/TokenCode/tree/c1576603a639ee511f717d16d046b26db22a3238) 改编版。保留 [MIT](token-src/LICENSE)、[FreeHand](token-src/LICENSE-FreeHand)、[文件图标](token-src/web/file-icons.LICENSE) 和[模型图标](token-src/web/model-icons.LICENSE) 的署名与许可。系统目录中的同名许可对应这些上游内容。
- `input/` 的原始核心来自[点墨 0.2.10](https://github.com/yzfly/dianmo/tree/f43de4408908ec21b9b5a895641b8990e2843d28)，见 [来源](input/vendor/ORIGIN) 和 [GPL](input/vendor/LICENSE)。子目录的使用说明面向已打包的输入组件，仓库不含预编译程序和完整词典。
- `mobile/`、`android/` 和 `overlay/` 是补充实验源码。构建 Android 工程还需要 SDK、外部依赖和生成的资源。未附应用签名材料。
- LightSearch 仅获授权随 AgentOS 分发指定二进制版本，私有实现单独保管。此仓库不含该二进制、ClawVPN 私有核心、模型权重和字体文件。

## 从公开源码复验两个程序

在干净目录展开公开提交 `cba8eaa83b3e11f4ea27ca464c7e32649f2f068b`，使用 Rust 1.98.0、cargo-zigbuild 0.24.0、Zig、预缓存的依赖和 x86_64 Linux musl 目标。两个程序重新编译后的 SHA-256 均与 H4.43p2 盘内记录逐字节对应。下面的 Bash 命令在仓库根目录运行。首次准备环境需要联网，已经准备好工具链和依赖时可以省略前四条命令。

```bash
rustup toolchain install 1.98.0
rustup target add --toolchain 1.98.0 x86_64-unknown-linux-musl
cargo +1.98.0 install --locked --version 0.24.0 cargo-zigbuild
cargo +1.98.0 fetch --locked --manifest-path token-src/Cargo.toml --target x86_64-unknown-linux-musl

export RUSTUP_TOOLCHAIN=1.98.0 CARGO_PROFILE_RELEASE_STRIP=symbols
export CARGO_NET_OFFLINE=true CARGO_BUILD_JOBS=2
bash input/build.sh x86_64
(
  source scripts/distribution/remap-rust.sh
  cd token-src
  cargo zigbuild --offline --release --locked --target x86_64-unknown-linux-musl --bin tokencode
)
sha256sum -c docs/rust.sha256
```

本次复验使用本地已有工具链和依赖。工具链、依赖或工作路径的差异可能影响结果。出现不同的摘要请记录实际版本与构建日志，切勿直接改写预期值。这两项验证不能替代完整 Linux 系统、安装器和第三方包的重建。

[提交一般问题](https://github.com/yzfly/agentos-support/issues/new?template=bug.yml) · [安全问题私报](SECURITY.md) · [首版进度](PREVIEW-1.md)
