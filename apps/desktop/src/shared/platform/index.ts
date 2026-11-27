import { createTauriPlatform } from './tauri';
import type { PlatformAdapter } from './types';
import { webPlatform } from './web';

export * from './types';

let cached: PlatformAdapter | null = null;

/** 获取当前平台实现：Tauri 壳内用 Tauri 能力，浏览器内用 Web 实现。 */
export function getPlatform(): PlatformAdapter {
  if (cached !== null) return cached;
  const isTauri = typeof window !== 'undefined' && window.__TAURI_INTERNALS__ !== undefined;
  cached = isTauri ? createTauriPlatform() : webPlatform;
  return cached;
}
