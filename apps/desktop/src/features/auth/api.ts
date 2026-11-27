import { createApiClient, type AuthResponse, type UserOut } from '@botchat/api-client';

import { API_BASE_URL } from '../../shared/config';
import { getAccessToken, useAuthStore } from './store';

/** 全局唯一 REST 客户端（token 从 store 实时读取，避免闭包过期）。 */
export const apiClient = createApiClient({
  baseUrl: API_BASE_URL,
  getAccessToken,
  onUnauthorized() {
    // TODO(M1-UI-5): 当前 401 直接清理登录态；M1 用 refresh token 静默续期并重放请求。
    // 任务清单见仓库根目录 TODO.md 的「M1-UI · 桌面聊天界面」。
    useAuthStore.getState().clear();
  },
});

export async function login(username: string, password: string): Promise<UserOut> {
  const response: AuthResponse = await apiClient.login({ username, password });
  useAuthStore.getState().setSession(response.tokens, response.user);
  return response.user;
}

export async function register(
  username: string,
  password: string,
  displayName?: string,
): Promise<UserOut> {
  const response: AuthResponse = await apiClient.register({
    username,
    password,
    display_name: displayName ?? null,
  });
  useAuthStore.getState().setSession(response.tokens, response.user);
  return response.user;
}

export async function logout(): Promise<void> {
  try {
    if (getAccessToken() !== null) await apiClient.logout();
  } catch {
    // 服务端不可达也要清理本地登录态
  } finally {
    useAuthStore.getState().clear();
  }
}

export function fetchMe(): Promise<UserOut> {
  return apiClient.me();
}
