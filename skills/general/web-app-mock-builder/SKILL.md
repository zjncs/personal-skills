---
name: web-app-mock-builder
description: 构建或重做高保真桌面 Web 应用 Mock 环境（用于动态 Agent 基准测试与扰动评测），包含零依赖双端口架构（UI + 防跨站 Control API）、原生登录门禁、统一线性 SVG 图标体系、草稿保留实时轮询与自动化/浏览器验收。当用户要求制作、重做或打磨高保真 Web App Mock（如协作、会议、IM、社交或 SaaS 桌面网页）时使用。
---

# 高保真桌面 Web 应用 Mock 构建指南

用于从零构建或按原生桌面 Web 标准重做可交互、支持任务中途外部事件扰动（perturbation）的本地 Web 应用环境。

## 1. 先对齐原生桌面 Web 架构

动手写代码前，先按真实产品的**桌面网页版**拆解 4 个维度，避免把移动端页面拉宽或把桌面客户端与网页端错拼：

1. **栏位结构**：明确顶部通用栏、左侧垂直导轨、二级列表栏、主内容区与右侧详情/线程面板的真实层级。
2. **默认首屏与登录门禁**：确定真实应用的登录方式（邮箱/密码、验证码、OAuth、手机扫码、注册新账号）及默认路由。
3. **身份与权限边界**：区分主持人/普通成员、管理员/普通用户、已读/未读状态等界面差异。
4. **扰动事件模型**：明确评测期间会通过 Control API 注入的外部事件类型（新消息、日程变更、状态切换、审批到达、成员加入/离开等）。

## 2. 后端双端口与状态契约

必须遵守零依赖、可重置、可观测、防跨站的后端架构（完整契约见 [architecture-contract.md](./references/architecture-contract.md)）：

- **零第三方依赖**：使用 Node.js 20+ 原生 ESM（`node:http`、`node:fs/promises`、`node:path`、`node:crypto`），无须 `npm install` 或构建步骤。
- **双端口隔离**：
  - **UI 端口**（`127.0.0.1:<ui_port>`）：提供静态前端、`GET /api/state` 与用户交互接口。
  - **Control 端口**（`127.0.0.1:<ctrl_port>`）：仅供评测脚本/外部环境调用，暴露 `POST /event`、`GET /state`、`POST /reset`；凡请求携带 `Origin` 或 `Sec-Fetch-Site` 请求头，一律返回 `403 Forbidden`。
- **状态安全与持久化**：
  - 状态文件通过「写入临时文件 + 原子 `rename`」保存到 `.state/*.json`（`.state/` 不入 Git）。
  - `GET /api/state` 必须脱敏密码与敏感凭据；Control 端口 `GET /state` 返回完整状态供评测器断言。
- **实时轮询不丢草稿**：前端以约 1.5s 间隔轮询 `/api/state`，仅在状态版本号/内容变化时局部刷新，必须保留未发送输入框草稿、当前打开的弹窗、选中会话与滚动位置。

## 3. 原生桌面 Web 视觉与交互标准

所有 Mock 必须达到真实桌面网页质感（逐项检查清单见 [native-fidelity-checklist.md](./references/native-fidelity-checklist.md)）：

- **真实登录门禁**：默认以未登录态启动（`auth.authenticated: false`），支持登录、注册/扫码/OAuth 与退出重登。
- **100% 统一线性单色 SVG 图标**：导航导轨、顶栏、工具栏、操作按钮禁止使用彩色 emoji；统一使用 `fill="none" stroke="currentColor" stroke-width="1.6~1.8"` 的内联 SVG。
- **零破坏沉浸感文案**：可见 UI 中禁止出现「模拟」「Simulate」「Mock」「sandbox」等字样（扫码按钮写成「使用 XX App 扫码登录」或「Continue with QR Code」等自然文案）。
- **克制的排版与滚动条**：自定义细半透明滚动条（`6px`），信息密度对齐原版；敏感字段（会议密码、PMI 等）收纳在详情弹窗或个人设置页，不直接裸露在列表卡片上；时钟读取浏览器本机时区；支持窄屏至 `900px` 无横向溢出。

## 4. 自动化审计与浏览器验收

交付或重做完成后，按顺序执行以下验证：

1. **静态与运行时契约审计**：运行 [audit_mock.mjs](./scripts/audit_mock.mjs) 检查语法、沉浸感文案、导航 emoji、防跨站 403 与 `/api/state` 脱敏：
   ```sh
   node scripts/audit_mock.mjs <mock-dir>
   node scripts/audit_mock.mjs <mock-dir> --ui-port <ui_port> --ctrl-port <ctrl_port>
   ```
2. **重启前清理端口**：若端口被旧进程占用，先用 `lsof -tiTCP:<ports> -sTCP:LISTEN | xargs -r kill` 清理，再干净启动并清空 `.state/` 测试初始态。
3. **浏览器全链路实测（`1440×900`）**：
   - 验证未登录首屏门禁正常渲染且无控制台报错（`0 console errors`、`0 failed requests`）。
   - 完成登录、核心交互（发消息/切栏位/开弹窗/退出重登）。
   - 在输入框保留未发送草稿的状态下，向 Control 端口发送一次 `POST /event`，确认页面自动刷新出新事件且草稿未被清空。
4. **交付收尾**：不提交 `.state/`、日志或临时文件，附上访问地址、测试账号与验收结果。
