# BotChat 通信网关（Rust，实验性）

> 状态：**实验性模块**。CI 已覆盖 `cargo fmt --check` + `cargo check`；还没有 Rust 集成测试；
> 默认部署仍使用 `apps/server` 内置的 FastAPI WebSocket 网关（`/ws`）。

## 定位

独立的 WebSocket 通信层，业务与数据库仍由 `apps/server`（FastAPI）负责：

```text
客户端 ──WebSocket──> gateway(Rust, 8001) ──REST──> server(Python, 8000) ──SQL──> SQLite/PostgreSQL
```

网关只处理长连接、鉴权、心跳与广播；REST 业务与数据模型只在 Python 侧维护，
因此后续可以独立伸缩通信层，而不复制业务逻辑。

## 已实现

| 方向 | 事件 | 说明 |
| --- | --- | --- |
| C→S | `auth` | 首帧鉴权（或 `?token=` 查询参数），失败回 `error` 并断开 |
| C→S | `ping` | 回 `pong`（带 nonce） |
| C→S | `message.send` | 转发 REST 落库 → 回 `message.ack` → 向会话其他在线成员广播 `message.created` |
| C→S | `message.read` | 广播 `receipt.read` |
| C→S | `typing.start` / `typing.stop` | 转发 `typing`（不落库） |
| S→C | `auth.ok` / `pong` / `message.ack` / `message.created` / `receipt.read` / `error` | 与 `apps/server/app/modules/realtime/schemas.py` 的 v1 信封一致 |

- 信封格式：`{v, id, ts, type, reply_to?, data}`
- 鉴权：用客户端令牌调用 `GET /api/v1/me` 校验，网关不自行解析 JWT
- 在线表：`user_id -> 多连接`，支持同一用户多端
- 消息内容：**原样透传端到端加密信封**，网关不解密

## 运行

```powershell
# 1) 启动业务服务（Python）
pnpm dev:server:sqlite

# 2) 启动网关（另开一个终端）
cargo run --manifest-path apps/gateway/Cargo.toml --release

# 健康检查
# http://127.0.0.1:8001/healthz
```

环境变量：`GATEWAY_PORT`（默认 8001）、`BOTCHAT_API_BASE`（默认 `http://127.0.0.1:8000`）。

根脚本也提供快捷命令：

```powershell
pnpm gateway:check   # cargo check
pnpm gateway:dev     # cargo run（debug）
```

## 与 `apps/server` 内 realtime 模块的关系

| 实现 | 状态 | 说明 |
| --- | --- | --- |
| `apps/server/app/modules/realtime` | 默认 | FastAPI 内置 WS 网关，随服务端一起部署 |
| `apps/gateway` | 实验性 | 独立 Rust WS 网关，CI 覆盖编译检查；尚未接入生产链路 |

两者共享 v1 事件信封；后续需要收敛为单一入口（ADR 待补），在此之前不要同时对外暴露两套 `/ws`。

## 待办

1. **契约同步（✅ 已完成）**：`contracts/ws-events.v1.json` 的 `content` 已随 M1-RT 改为
   `CipherEnvelope`（REST 与 WS 一致）；Rust 网关原样透传，客户端需发送密文信封。
2. **集成测试**：补 Rust 集成测试（tokio + tokio-tungstenite），并补网关与桌面端的联调脚本。
3. **补齐事件**：`sync.required`、`presence.update`、`ai.*`（M2）、慢消费者背压（`WS_CLOSE_SLOW_CONSUMER`）。
4. **收敛入口（M1-RT-6，未完成）**：与 `apps/server/realtime` 收敛为单一 WS 入口，避免两套 `/ws` 同时对外。
