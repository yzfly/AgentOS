# AgentOS 许可范围

## 自有代码

项目所有者已选定 [Apache License 2.0](LICENSE)（SPDX 标识 `Apache-2.0`）。除已有其他许可声明的部分外，本仓库中由 AgentOS 项目原创并有权授权的源代码采用该许可，包括桌面和系统服务的原创代码、Agent 接口、安装工具、构建脚本及测试。项目署名见 [NOTICE](NOTICE)。

可按许可条款使用、修改、商用和再分发。分发时应随附许可原文，在修改过的文件中清楚注明改动，保留适用的版权、专利、商标及署名信息，并按第 4 条传递适用的 NOTICE 内容。许可包含第 3 条限定的专利授权。具体权利和义务以[英文原文](https://www.apache.org/licenses/LICENSE-2.0)为准。

Unless otherwise specified, original source code in this repository that the AgentOS project is entitled to license is licensed under the Apache License, Version 2.0. Third-party material and separately licensed components retain their respective terms. The scope excludes branding, artwork, fonts, datasets, model weights, and other non-code assets.

## 分开处理的内容

| 内容 | 适用范围与核对位置 |
|---|---|
| 点墨 Linux 输入组件与内置的 dianmo-core | 保留 input/Cargo.toml 的 GPL-3.0-or-later 声明。来源和许可见 input/vendor/ORIGIN 与 input/vendor/LICENSE。 |
| TokenCode、FreeHand 和上游图标 | 保留 vendor 中相应源码归档内的 LICENSE、LICENSE-FreeHand、web/file-icons.LICENSE 和 web/model-icons.LICENSE。 |
| Linux、系统包、启动工具、驱动、第三方 Agent 和应用 | 逐项适用来源项目的条款。随 ISO 分发时需核对许可证、署名、对应源码和其他交付要求。[Linux 内核许可说明](https://docs.kernel.org/process/license-rules.html)解释了内核与用户空间的边界。 |
| 字体、词典、模型权重、数据及其他非代码素材 | 各自核对来源、使用与再分发条件。按需下载的资源也保留上游条款。 |
| AgentOS 名称、圆角 A 标志、助手形象及其他品牌设计 | 本次自有代码授权不包括品牌图稿。商标使用遵循适用法律及许可第 6 条，不得暗示官方背书。 |

## 发布检查

新源码包随附 LICENSE、NOTICE 和本说明。交付二进制文件时同步提供适用的许可与署名材料。各版本的第三方清单、源码对应关系和可重建性还须单独验收。历史镜像与版本归档保持原样。对外分发前，按 PREVIEW-1.md 的 P07 在实际候选上逐项确认。
