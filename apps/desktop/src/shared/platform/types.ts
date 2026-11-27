/** 平台适配层接口：业务代码只依赖这里，桌面壳（Tauri/Web）是具体实现。 */

export interface StorageAdapter {
  get(key: string): string | null;
  set(key: string, value: string): void;
  remove(key: string): void;
}

export interface NotificationAdapter {
  notify(payload: { title: string; body: string }): Promise<void>;
}

export type PlatformKind = 'tauri' | 'web';

export interface PlatformAdapter {
  readonly kind: PlatformKind;
  readonly storage: StorageAdapter;
  readonly notifications: NotificationAdapter;
  getVersion(): Promise<string>;
  openExternal(url: string): Promise<void>;
}
