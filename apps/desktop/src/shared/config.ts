/** 运行期配置：全部来自 Vite 环境变量，避免散落硬编码。 */

const DEFAULT_API_BASE_URL = 'http://127.0.0.1:8000';

// 用 `||` 而不是 `??`：CI 传入空字符串时回退到本机默认地址
export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || DEFAULT_API_BASE_URL;

export const WS_URL =
  import.meta.env.VITE_WS_URL || `${API_BASE_URL.replace(/^http/, 'ws')}/ws`;
