# ADR-0002：模块化单体 + 契约先行 + 事件驱动

- 状态：**已接受（M0 落地并验证边界守卫）**
- 前置：[ADR-0001 技术栈](./0001-tech-stack.md)

> 实施记录：`core/principals.py` 承载主体注册表（替代独立 principals 模块）；鉴权依赖放 `api/deps.py`（避免 core 依赖业务模块）；
> 边界由 `tests/architecture/test_module_boundaries.py` 强制；契约流水线 `pnpm contracts` / `contracts:check` 已生效。

## 背景

项目同时包含 IM 域（身份、会话、消息、实时、同步）与 AI 域（Bot、Provider、流式运行、配额），且要求「便于维护、后续功能扩展」。需要现在就定死**代码边界**，否则两域会互相渗透成一个大泥球。

团队规模：小团队（1–4 人 + AI 辅助），首版无独立运维能力。

## 决策

1. **部署形态：模块化单体（modular monolith）**
   单仓库、单服务进程（`apps/server`），业务按**垂直切片模块**组织（`modules/<domain>/`），每个模块内部分层 `router → service → repository → models`。
2. **跨模块通信规则**
   - 同步需求：只能调用对方 `__init__` 导出的 `service`；
   - 异步解耦：通过领域事件总线（进程内 + Redis 适配）；
   - 禁止跨模块 import `models.py` / `repository.py`（CI 用 import-linter + 架构测试强制）。
3. **统一主体抽象（Principal）**
   会话成员与消息发送者统一为 `(principal_type, principal_id)`；`users` 与 `bots` 向 `principals` 注册 provider，`conversations`/`messages` 只依赖抽象，消除 `conversations ↔ bots` 循环依赖。
4. **契约先行（contract-first）**
   服务端 Pydantic 模型是唯一事实源，导出 OpenAPI + WS JSON Schema，前端类型由代码生成；生成物入仓并由 CI 校验漂移。
5. **事件驱动承载扩展**
   消息落库后发布 `MessageCreated` 等领域事件；Bot 触发、未读、通知、审计、内容安全都是订阅者，新增能力不修改消息主链路。
6. **服务拆分延后且有路径**
   部署演进：单进程 → 多 worker + Redis 广播 → 拆 realtime → 拆 bot worker；每级都有明确触发条件（见 architecture.md §11）。**先拆部署，再拆代码。**

## 理由

- 小团队过早微服务化会引入分布式事务、跨服务调试、部署编排成本，收益为负；
- 垂直切片让「一个功能一次改一个目录」，减少并行冲突，便于按人分工与后续拆分；
- 契约生成直接解决前后端联调与协议漂移，是本项目最值钱的工程投资；
- 事件订阅是 IM → AI 扩展最自然的接缝：Bot 只是消息事件的消费者，不是消息链路的一部分。

## 备选方案与放弃理由

| 备选 | 放弃理由 |
| --- | --- |
| 早期微服务（identity/message/realtime 独立服务） | 团队与流量都不需要；事务与调试成本高 |
| 传统三层横向分层（controllers/services/repositories 全平行） | 目录按技术层拆散，功能演进要跨多个目录改，模块边界靠自觉 |
| 不生成契约，前后端各写 DTO | 联调成本高、协议漂移不可控（历史项目通病） |
| 消息主链路直接调用 AI（不做事件） | AI 故障/慢请求会拖垮消息发送；无法扩展多订阅者 |
| 以 Principal 外键分别建 `user_members` / `bot_members` 两张表 | 会话/消息/权限逻辑全部分叉，违背 IM+AI 统一模型的目标 |

## 后果

**正面**：模块可独立测试与演进；分工冲突小；新增 AI 能力大多是「加一个订阅者/适配器」；拆分服务时边界已就绪。

**负面/需承担**：

- 需要维护 CI 架构守卫（import-linter、架构测试、CODEOWNERS），否则规则会腐化；
- 事件驱动会引入最终一致（例如 Bot 回复、通知），需要在 UI 上正确表达「处理中」；
- 契约生成链路需要维护脚本与生成物，前期搭建有一次性成本；
- 单进程内的事件总线在异常重启时可能丢失事件（首版接受；M3 用 outbox 表加固，见 architecture.md §14 风险表）。
