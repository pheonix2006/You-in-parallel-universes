# Tests

本项目所有测试集中在此目录下，按层级和类型组织。

## 目录结构

```
tests/
├── backend/
│   ├── unit/            # 后端单元测试 (pytest, 无外部 API)
│   ├── integration/     # 后端 fake 集成测试 (fake LLM/图片, 无外部 API)
│   └── live/            # 后端 live API smoke 测试 (真实 API, 需 RUN_LIVE_API=1)
├── frontend/
│   ├── unit/            # 前端单元测试 (Vitest)
│   └── e2e/             # 前端 E2E 测试 (Playwright)
└── e2e/                 # 全链路 E2E 测试
```

## 运行命令

### 后端单元测试

不调用真实外部 API，验证 schema、prompt、node、service 等模块契约。

```bash
uv run pytest tests/backend/unit -q
```

### 后端 fake integration 测试

不调用真实外部 API，用 fake LLM / fake image provider 验证 compiled LangGraph、trace 和 HTTP 链路。

```bash
uv run pytest tests/backend/integration -m "not live" -q
```

### 后端 live API smoke 测试

默认跳过。只有显式设置 `RUN_LIVE_API=1` 时才会调用真实外部 API。

```bash
RUN_LIVE_API=1 uv run pytest tests/backend/live -q -s
```

### 前端单元测试

```bash
cd frontend && npx vitest run
```

### 前端 E2E 测试

```bash
cd frontend && npx playwright test
```

### 全链路手动 E2E

```bash
uv run python tests/e2e/e2e_test.py
```

前置条件：后端已启动 (`uv run python backend/run.py`)，`.env` 已配置有效 API Key。
