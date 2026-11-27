/** 指数退避重连（带抖动），与具体传输实现解耦，便于单测。 */

export interface BackoffOptions {
  /** 首次重试等待（毫秒） */
  baseMs?: number;
  /** 等待上限（毫秒） */
  maxMs?: number;
  /** 抖动比例（0-1），避免大量客户端同一时刻重连 */
  jitter?: number;
  /** 注入随机数（测试用） */
  random?: () => number;
}

export function computeBackoff(attempt: number, options: BackoffOptions = {}): number {
  const { baseMs = 1000, maxMs = 30_000, jitter = 0.3, random = Math.random } = options;
  const safeAttempt = Math.max(0, Math.floor(attempt));
  const raw = Math.min(maxMs, baseMs * 2 ** safeAttempt);
  const delta = raw * jitter * (random() * 2 - 1);
  return Math.max(0, Math.min(maxMs, Math.round(raw + delta)));
}
