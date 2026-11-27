#!/usr/bin/env node
/**
 * 契约生成流水线（Contract-First 的「唯一生成入口」）
 *
 * 步骤：
 *   1. 调用服务端脚本导出 contracts/openapi.json 与 contracts/ws-events.v1.json；
 *   2. contracts/openapi.json  → packages/api-client/src/generated/schema.ts
 *   3. contracts/ws-events.v1.json → packages/ws-protocol/src/generated.ts
 *
 * 用法：
 *   pnpm contracts         # 生成并写入（协议变更后必跑，生成物提交到仓库）
 *   pnpm contracts:check   # 仅校验：重新生成并与仓库内容比对（CI 门禁，漂移即失败）
 */
import { execFileSync } from 'node:child_process';
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

import { compile } from 'json-schema-to-typescript';
import openapiTS, { astToString } from 'openapi-typescript';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const CHECK_ONLY = process.argv.includes('--check');

const OPENAPI_JSON = join(ROOT, 'contracts/openapi.json');
const WS_JSON = join(ROOT, 'contracts/ws-events.v1.json');
const API_TYPES = join(ROOT, 'packages/api-client/src/generated/schema.ts');
const WS_TYPES = join(ROOT, 'packages/ws-protocol/src/generated.ts');

const BANNER = `/* eslint-disable */
/**
 * ⚠️ 自动生成文件，请勿手动修改。
 * 来源：%SOURCE%（服务端 Pydantic 模型导出，唯一事实源）
 * 重新生成：pnpm contracts
 */
`;

function runServerExport() {
  const uvBin = process.platform === 'win32' ? 'uv.exe' : 'uv';
  execFileSync(
    uvBin,
    [
      'run',
      '--no-sync',
      '--directory',
      'apps/server',
      'python',
      '-m',
      'app.scripts.export_contracts',
    ],
    { cwd: ROOT, stdio: 'inherit' },
  );
}

async function generate() {
  runServerExport();

  const openapi = JSON.parse(readFileSync(OPENAPI_JSON, 'utf8'));
  const apiAst = await openapiTS(openapi);
  const apiTypes = BANNER.replace('%SOURCE%', 'contracts/openapi.json') + astToString(apiAst);

  const wsSchema = JSON.parse(readFileSync(WS_JSON, 'utf8'));
  const wsBody = await compile(wsSchema, 'WSEventV1', {
    bannerComment: '',
    additionalProperties: false,
    declareExternallyReferenced: true,
    style: { singleQuote: true },
  });
  const wsTypes = `${BANNER.replace('%SOURCE%', 'contracts/ws-events.v1.json')}
// WS v1 事件联合类型（信封 + 全部事件负载）
export type AnyWSEvent = WSEventV1;
${wsBody}`;

  return new Map([
    [API_TYPES, apiTypes],
    [WS_TYPES, wsTypes],
  ]);
}

function writeFile(path, content) {
  mkdirSync(dirname(path), { recursive: true });
  writeFileSync(path, content, 'utf8');
  console.log(`  generated ${path.slice(ROOT.length + 1)}`);
}

async function main() {
  const outputs = await generate();

  if (CHECK_ONLY) {
    const drifted = [];
    for (const [path, content] of outputs) {
      const current = existsSync(path) ? readFileSync(path, 'utf8') : null;
      if (current !== content) drifted.push(path.slice(ROOT.length + 1));
    }
    if (drifted.length > 0) {
      console.error('✖ 契约生成物与源码不一致（请运行 `pnpm contracts` 并提交生成物）：');
      for (const file of drifted) console.error(`  - ${file}`);
      process.exitCode = 1;
      return;
    }
    console.log('✔ 契约生成物与源码一致，无漂移');
    return;
  }

  console.log('契约生成完成：');
  for (const [path, content] of outputs) writeFile(path, content);
  console.log('  （contracts/*.json 已由服务端脚本更新）');
}

main().catch((error) => {
  console.error('契约生成失败：', error);
  process.exitCode = 1;
});
