# ADR-0004：pnpm 使用 hoisted 链接布局

- 状态：**已接受（落地于 M0）**
- 前置：[ADR-0001 技术栈](./0001-tech-stack.md)

## 背景

项目使用 pnpm workspaces 管理多包前端工程。pnpm 默认采用 **isolated** 链接布局：`node_modules` 下
使用指向 `.pnpm/<pkg>@<ver>/node_modules/<pkg>` 的链接（Windows 上为 junction），依赖解析依赖这些链接。

在部分 Windows/受限运行环境（企业安全软件、容器/CI、非管理员账户）中可能遇到：

1. Node ESM 的传递依赖解析沿 junction 路径失败，报 `ERR_MODULE_NOT_FOUND`（例如 openapi-typescript 找不到
   `@redocly/openapi-core`，redocly 又找不到 `pluralize`）；
2. 偶发 `ERR_PNPM_SYMLINK_FAILED / EBUSY`（创建/替换链接时被占用或缺少符号链接权限）。

这会直接阻塞契约生成、类型检查与构建。

## 决策

仓库根 `.npmrc` 固定：

```ini
node-linker=hoisted
```

即 `node_modules` 采用扁平（hoisted）布局，包文件从 pnpm store 以硬链接复制，避免依赖 junction/symlink 解析。

## 影响

**收益**：所有开发者/CI/受限环境行为一致；Node ESM、Vite、契约生成工具链稳定；无需管理员权限。

**代价**：

- 失去 pnpm 的「严格依赖隔离」：包可以 import 未声明的依赖而不会被安装器拦截。
- 缓解：ESLint + TypeScript 的类型/导入检查、CI 门禁；新增依赖走 `pnpm add`（自动写入 package.json）。
- `node_modules` 略大（扁平化 + 平台可选依赖）。

**操作补充**：在 Windows 上安装后若出现原生模块（如 `@rolldown/binding-win32-x64-msvc`）缺失，
执行一次 `pnpm install --force`（当 `package.json` 与 `pnpm-lock.yaml` 未变化但可选依赖不完整时）。

## 备选方案

| 方案 | 放弃原因 |
| --- | --- |
| 保持 isolated（默认） | 在受限运行环境中传递依赖解析失败，阻塞必经流水线 |
| 改用 npm workspaces | 放弃 pnpm 的速度与严格 lockfile 管理；同样有 workspace 链接问题 |
| `node-linker=pnp` | 生态兼容性差（Vite/Tauri 插件），调试成本高 |

## 后续

若团队全部环境均支持 isolated 布局，可删除 `.npmrc` 该项并重新安装；该变更需验证：
`pnpm contracts:check`、`pnpm build:web`、`pnpm test:web` 全绿后再合并。
