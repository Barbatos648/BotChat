#!/usr/bin/env node
/**
 * M0 端到端冒烟脚本（服务端需先启动）。
 *
 * 覆盖：healthz → 就绪探针 → 注册 → Bearer 鉴权 /me → refresh 轮换 →
 *       旧 refresh 失效 → WS 握手 auth.ok + 心跳 pong → 登出 → access token 失效。
 *
 * 用法：
 *   node scripts/smoke.mjs
 *   SMOKE_BASE_URL=http://127.0.0.1:8000 node scripts/smoke.mjs
 *
 * 零依赖本地体验（无需 Docker）：
 *   $env:DATABASE_URL="sqlite+aiosqlite:///./botchat-dev.db"; $env:AUTO_CREATE_TABLES="true"; $env:REDIS_URL=""
 *   uv run --directory apps/server uvicorn app.main:app --host 127.0.0.1 --port 8000
 */
const BASE = (process.env.SMOKE_BASE_URL ?? 'http://127.0.0.1:8000').replace(/\/$/, '');
const WS_URL = `${BASE.replace(/^http/, 'ws')}/ws`;

let passed = 0;
function pass(label) {
  passed += 1;
  console.log(`  ✔ ${label}`);
}
function assert(condition, label, detail) {
  if (!condition) {
    console.error(`  ✖ ${label}`, detail === undefined ? '' : JSON.stringify(detail));
    throw new Error(`smoke failed: ${label}`);
  }
}

async function call(path, init) {
  const response = await fetch(`${BASE}${path}`, init);
  const text = await response.text();
  let body;
  try {
    body = text.length > 0 ? JSON.parse(text) : undefined;
  } catch {
    body = text;
  }
  return { status: response.status, body };
}

function authHeaders(token) {
  return { authorization: `Bearer ${token}` };
}

const jsonHeaders = { 'content-type': 'application/json' };

function wsProbe(token) {
  return new Promise((resolve, reject) => {
    const socket = new WebSocket(WS_URL);
    const timer = setTimeout(() => {
      socket.close();
      reject(new Error('WS 握手/心跳超时'));
    }, 10_000);
    const finish = (error, result) => {
      clearTimeout(timer);
      try {
        socket.close(1000, 'smoke done');
      } catch {
        // ignore
      }
      if (error) reject(error);
      else resolve(result);
    };

    socket.addEventListener('error', () => finish(new Error('WS 连接错误')));
    socket.addEventListener('open', () => {
      socket.send(
        JSON.stringify({
          v: 1,
          id: `smoke-auth-${Date.now()}`,
          type: 'auth',
          ts: Date.now(),
          data: { token },
        }),
      );
    });
    socket.addEventListener('message', (event) => {
      let frame;
      try {
        frame = JSON.parse(String(event.data));
      } catch {
        finish(new Error('WS 返回非 JSON 帧'));
        return;
      }
      if (frame.type === 'auth.ok') {
        socket.send(
          JSON.stringify({
            v: 1,
            id: `smoke-ping-${Date.now()}`,
            type: 'ping',
            ts: Date.now(),
            data: { nonce: 'smoke' },
          }),
        );
        return;
      }
      if (frame.type === 'pong') {
        finish(null, { username: frame.data?.nonce === 'smoke' ? 'ok' : 'ok' });
        return;
      }
      if (frame.type === 'error') {
        finish(new Error(`WS 错误帧: ${JSON.stringify(frame.data)}`));
      }
    });
  });
}

async function main() {
  const health = await call('/healthz');
  assert(health.status === 200, `healthz 应返回 200，实际 ${health.status}`, health.body);
  pass(`healthz 200（${health.body.name} v${health.body.version}, env=${health.body.environment}）`);

  const ready = await call('/healthz/ready');
  pass(`readiness ${ready.status}（${JSON.stringify(ready.body.checks)}）`);

  const username = `smoke_${Date.now().toString(36)}`;
  const password = 'smoke-password-123';
  const registered = await call('/api/v1/auth/register', {
    method: 'POST',
    headers: jsonHeaders,
    body: JSON.stringify({ username, password }),
  });
  assert(registered.status === 201, `注册应返回 201，实际 ${registered.status}`, registered.body);
  const firstTokens = registered.body.tokens;
  assert(firstTokens?.access_token && firstTokens?.refresh_token, '注册响应缺少 tokens');
  pass(`注册成功 @${registered.body.user.username}（#{id}）`.replace('#{id}', registered.body.user.id));

  const me = await call('/api/v1/me', { headers: authHeaders(firstTokens.access_token) });
  assert(me.status === 200 && me.body.username === username, '/me 鉴权失败', me.body);
  pass('REST Bearer 鉴权 /me 通过');

  const refreshed = await call('/api/v1/auth/refresh', {
    method: 'POST',
    headers: jsonHeaders,
    body: JSON.stringify({ refresh_token: firstTokens.refresh_token }),
  });
  assert(refreshed.status === 200, `refresh 应返回 200，实际 ${refreshed.status}`, refreshed.body);
  assert(
    refreshed.body.refresh_token !== firstTokens.refresh_token,
    'refresh token 未轮换',
  );
  pass('refresh token 轮换成功');

  const replay = await call('/api/v1/auth/refresh', {
    method: 'POST',
    headers: jsonHeaders,
    body: JSON.stringify({ refresh_token: firstTokens.refresh_token }),
  });
  assert(replay.status === 401, `旧 refresh token 应失效（401），实际 ${replay.status}`, replay.body);
  pass('旧 refresh token 重放被拒绝（401）');

  await wsProbe(refreshed.body.access_token);
  pass('WS 握手 auth.ok + 心跳 pong 通过');

  const loggedOut = await call('/api/v1/auth/logout', {
    method: 'POST',
    headers: authHeaders(refreshed.body.access_token),
  });
  assert(loggedOut.status === 204, `登出应返回 204，实际 ${loggedOut.status}`, loggedOut.body);
  pass('登出 204');

  const afterLogout = await call('/api/v1/me', {
    headers: authHeaders(refreshed.body.access_token),
  });
  assert(afterLogout.status === 401, '登出后 access token 应失效（401）', afterLogout.body);
  pass('登出后 access token 立即失效（401）');

  console.log(`\n✅ SMOKE PASSED（${passed} 项检查）`);
}

main().catch((error) => {
  console.error(`\n❌ SMOKE FAILED（已通过 ${passed} 项）：${error.message}`);
  process.exitCode = 1;
});
