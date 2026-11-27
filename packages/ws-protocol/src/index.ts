/**
 * WS 协议包：
 * - 事件类型由 contracts/ws-events.v1.json 生成（与后端契约一一对应）；
 * - 传输层信封做运行时校验（防止脏数据炸 UI），负载类型由 TS 静态校验。
 */
import { z } from 'zod';

export * from './generated';

/** 信封运行时结构（客户端→服务端 / 服务端→客户端 共用）。 */
export const wsEnvelopeSchema = z.object({
  v: z.literal(1),
  id: z.string().min(1),
  type: z.string().min(1),
  ts: z.number(),
  reply_to: z.string().nullish(),
  data: z.unknown(),
});

export type WSEnvelopeMessage = z.infer<typeof wsEnvelopeSchema>;

/** 解析一条来自服务端的原始帧：信封不合法直接抛错，负载交给上层按 type 分发。 */
export function parseEnvelope(raw: unknown): WSEnvelopeMessage {
  const value = typeof raw === 'string' ? JSON.parse(raw) : raw;
  return wsEnvelopeSchema.parse(value);
}

/** 客户端构造帧时的最小输入：id / ts / v 由工具补齐。 */
export interface OutgoingEventInit {
  type: string;
  data: unknown;
  reply_to?: string | null;
  id?: string;
  ts?: number;
}

export function buildEnvelope(event: OutgoingEventInit): WSEnvelopeMessage {
  return {
    v: 1,
    id: event.id ?? createShortId(),
    type: event.type,
    ts: event.ts ?? Date.now(),
    reply_to: event.reply_to ?? null,
    data: event.data,
  };
}

function createShortId(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID();
  }
  return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
}
