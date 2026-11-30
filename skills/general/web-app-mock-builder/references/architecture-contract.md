# 双端口架构与 Control API 契约

## 目录结构约定

每个独立应用 Mock 保持轻量、自包含：

```text
<app-name>/
├── server.mjs          # 零依赖 Node.js 20+ ESM 双端口服务端
├── public/
│   ├── index.html      # 语义化页面结构（含登录门禁 + 主工作区 + 弹窗）
│   ├── styles.css      # 原生配色变量、多栏布局、细滚动条与响应式样式
│   └── app.js          # 状态渲染、交互处理与 1.5s 增量/保草稿轮询
└── .state/             # 运行时持久化目录（必须加入 .gitignore）
```

## 双端口分配与绑定

- 两个端口均强制绑定 `127.0.0.1`，禁止监听 `0.0.0.0`（除非显式配置环境变量）。
- 推荐端口成对分配：UI 端口 `42x1`，Control 端口 `42x2`，并支持通过环境变量（如 `UI_PORT`、`CTRL_PORT`、`STATE_DIR`）覆盖以便并行测试。

## Control 端口防跨站守卫（强制）

Control 端口用于评测器注入外部事件或读取真值状态，必须阻止浏览器页面通过 `fetch` / XHR 跨站访问：

```js
function isBrowserCrossSite(req) {
  return Boolean(req.headers.origin || req.headers['sec-fetch-site']);
}

if (isBrowserCrossSite(req)) {
  res.writeHead(403, { 'Content-Type': 'application/json' });
  res.end(JSON.stringify({ error: 'Control API rejects browser cross-site requests' }));
  return;
}
```

## Control API 端点规范

| 方法与路径 | 用途 | 要求 |
| :--- | :--- | :--- |
| `GET /state` | 返回完整运行时状态 | 供评测器校验真值，包含完整字段与 `version` / `updatedAt` |
| `POST /event` | 注入任务中途外部扰动事件 | 更新状态、递增版本号并原子落盘，返回更新后的事件结果 |
| `POST /reset` | 恢复确定性初始种子数据 | 重置为默认未登录初始态并原子落盘 |

## UI API 脱敏规范

`GET /api/state` 面向前端渲染，返回前必须剥离账号密码等敏感字段：

```js
function sanitizeStateForUi(state) {
  const clone = structuredClone(state);
  if (Array.isArray(clone.auth?.accounts)) {
    clone.auth.accounts = clone.auth.accounts.map(({ password, ...rest }) => rest);
  }
  return clone;
}
```

## 原子状态落盘

防止进程中断或并发写入导致 JSON 损坏：

```js
async function persistState(filePath, state) {
  const dir = path.dirname(filePath);
  await fs.mkdir(dir, { recursive: true });
  const tmpPath = `${filePath}.${process.pid}.${Date.now()}.tmp`;
  await fs.writeFile(tmpPath, JSON.stringify(state, null, 2), 'utf8');
  await fs.rename(tmpPath, filePath);
}
```

## 前端 1.5s 轮询保草稿原则

1. 在内存中维护输入草稿（按会话/表单 ID 映射）或避免在轮询重绘时覆盖当前 `document.activeElement` 所在的 `<input>` / `<textarea>`。
2. 仅当服务端 `version` / `stateHash` 变化时才执行重绘，避免无意义 DOM 重建打断用户点击或文本选中。
3. 弹窗打开状态、当前选中的标签/频道、滚动位置在轮询刷新后必须保持不变。
