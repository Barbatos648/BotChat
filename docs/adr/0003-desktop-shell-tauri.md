# ADR-0003：桌面壳选择 Tauri 2（备选 Electron）

- 状态：**已接受（M0 已按 Tauri 2 落地）**
- 前置：[ADR-0001 技术栈](./0001-tech-stack.md)

> 实施记录：`apps/desktop/src-tauri`（Cargo.toml / tauri.conf.json / capabilities / 图标）与 React 渲染进程已就绪；
> 平台适配层 `src/shared/platform/{tauri,web}.ts` 隔离壳能力。Windows 构建需 MSVC 工具链与 WebView2，
> CI 的 `desktop-check`（windows-latest）验证编译，Electron 退路保持不变。

## 背景

产品定位为**桌面端常驻聊天软件**，需要：系统通知、托盘、开机自启、本地数据库、安全存储（令牌）、自动更新、安装包。后端已确定 Python FastAPI，前端为 React + TypeScript。

候选：Tauri 2（Rust 壳）与 Electron（Node 壳）。

## 决策

**采用 Tauri 2.x 作为桌面壳**；同时用 `apps/desktop/src/shared/platform/` 适配层隔离所有原生能力，保留迁移 Electron（或 Web）的退路。

## 对比结论

| 维度 | Tauri 2 | Electron | 本项目权重 |
| --- | --- | --- | --- |
| 安装包体积 | 约 3–10 MB（依赖系统 WebView） | 约 80–150 MB（自带 Chromium） | 中（下载/更新体验） |
| 内存占用 | 较低 | 较高 | 高（常驻聊天软件） |
| 本地能力 | Rust 侧，官方插件覆盖通知/托盘/更新/SQL/存储 | Node 全能力，生态最大 | 中 |
| 团队学习成本 | 需 Rust 基础（壳层代码量可控） | 纯 TS，上手最快 | **关键差异** |
| 调试体验 | 前端可 DevTools；Rust 侧需 Rust 工具链 | Chromium DevTools 成熟 | 中 |
| 生态/插件 | 官方插件够用，社区较小 | 极成熟 | 中 |
| 跨平台一致性 | 依赖系统 WebView（Windows WebView2 / macOS WKWebView / Linux WebKitGTK） | 一致（自带内核） | 中 |
| 环境要求 | 需 MSVC + Windows SDK + WebView2 + Rust stable | Node 24 即可 | — |

## 理由

1. 聊天软件是**常驻后台**应用，体积与内存优势对产品体验有实际价值；
2. Electron 的核心优势是「与前端同栈」，但本项目后端是 Python，Node 的复用价值已被抵消；
3. Windows 下具备 MSVC/WebView2 即可编译 Tauri 壳；
4. 系统能力需求（通知/托盘/自动更新/本地 SQLite/安全存储）都有官方插件，不需要大量自研 Rust；
5. 平台适配层让「换壳」变成替换实现，而不是重写业务代码。

## 风险与缓解

| 风险 | 缓解 |
| --- | --- |
| 团队无 Rust 经验，编译/依赖问题耗时 | 壳层保持最小（窗口/托盘/更新/插件注册），业务不写 Rust；文档固化环境步骤；代码评审包含 Rust 变更 |
| 官方插件版本升级破坏兼容 | 锁定版本，升级走独立 PR + 手动冒烟 |
| Windows WebView2 缺失（旧系统） | 安装包内置 bootstrapper 检测并引导安装；明确最低系统要求 |
| Linux WebKitGTK 渲染差异 | 首版只承诺 Windows（§里程碑），跨平台后续验证 |
| `link.exe` 被 MSYS2 抢占导致构建失败 | 使用 VS Developer PowerShell 构建；CI 使用 windows-latest 干净环境 |
| 未来确实需要 Electron | `shared/platform` 接口不变，新增 `platform/electron.ts` + 壳工程即可，业务 UI 与 client-core 直接复用 |

## 后果

- 新增 Rust 工具链依赖（`rustup update stable`），CI 桌面打包 job 需安装 Rust + 缓存；
- 自动更新通道需要自建静态文件服务器（放 `deploy/` 规划，M3 实现）；
- 若评审认为团队 Rust 成本不可接受，可在 M0 结束前改为 Electron——代价仅为重写壳层，文档与业务代码不变（这也是本 ADR 明确保留的退路）。
