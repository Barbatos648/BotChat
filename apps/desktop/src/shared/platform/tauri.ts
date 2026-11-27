import type { PlatformAdapter } from './types';
import { webPlatform } from './web';

/**
 * Tauri 实现：M0 只接只读能力（版本号/本地存储/外部链接）。
 * M1+ 接入官方插件：通知(notification)、安全存储(stronghold/keyring)、本地 SQL。
 */
export function createTauriPlatform(): PlatformAdapter {
  return {
    ...webPlatform,
    kind: 'tauri',
    async getVersion() {
      try {
        const appApi = await import('@tauri-apps/api/app');
        return await appApi.getVersion();
      } catch {
        return webPlatform.getVersion();
      }
    },
    async openExternal(url) {
      // M1 接入 @tauri-apps/plugin-opener；当前退化为系统浏览器打开
      await webPlatform.openExternal(url);
    },
  };
}
