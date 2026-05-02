# LangGraph 测试体系改造设计

## 背景

SlangToon 后端目前有两条 LangGraph 管线：

- `ScriptGraph`: `START -> script_node -> END`
- `ComicGraph`: `START -> prompt_node -> [condense_node] -> comic_node -> save_node -> END`

项目已经有较多测试，后端 unit 全集当前可通过：

```bash
uv run pytest tests/backend/unit -q
```

实测结果为 `336 passed`。这说明单元层基础不错，但现有测试还不能完全承担 LangGraph 多节点工作流的回归保障，主要原因是测试契约漂移、live API 触发边界不清、图级分支覆盖不足。

## 当前问题

### 1. panel_count 契约漂移

当前正式业务规则是 `panel_count` 必须为 `3-6`：

- `backend/app/schemas/script.py`
- `backend/app/schemas/comic.py`
- `backend/app/services/script_service.py`
- `backend/app/prompts/script_prompt.py`

但部分测试和文档仍保留旧的 `8-12` 预期：

- `tests/backend/integration/test_real_api.py`
- `tests/backend/integration/test_trace_v2_integration.py`
- `tests/e2e/e2e_test.py`
- `README.md`

这会导致测试自身不再是可靠真相。实际运行：

```bash
uv run pytest tests/backend/integration/test_trace_v2_integration.py -q
```

结果为 `2 failed, 4 passed`，失败原因正是测试仍构造 `panel_count=8`，而当前 schema / service 已经只接受 `3-6`。

### 2. 图级 happy path 存在，但验证不够强

当前已经有 `graph.ainvoke` 级别测试：

- `tests/backend/unit/test_script_graph.py`
- `tests/backend/unit/test_comic_graph.py`

但 `ComicGraph` 图级测试仍使用 `panel_count=8`，该测试直接调用 graph，绕过了 HTTP schema 校验，因此它通过不代表真实 `/api/generate-comic` 路径可用。

此外，现有图级测试主要验证最终字段存在，缺少对节点执行顺序、conditional edge 分支、提前结束路径和 state 传播契约的断言。

### 3. live API 测试触发条件过宽

`tests/backend/integration/test_real_api.py` 目前根据 `.env` 中是否存在 API key 来决定是否跳过真实 API 测试。只要开发环境有 key，运行 integration 就可能消耗真实 token / 图片生成费用。

需要改为显式 live gate：

```bash
RUN_LIVE_API=1 uv run pytest tests/backend/live -q
```

没有 `RUN_LIVE_API=1` 时，即使 `.env` 有 key，也不调用真实 API。

### 4. camera 激活不应成为后端 workflow 快测前置条件

camera / gesture 是前端入口激活机制。后端 LangGraph 测试应从“已激活后的请求或 state”开始，不应每次依赖真实 camera。

camera 相关行为应保留在前端状态机 / E2E 层验证；后端只验证：

- `/api/generate-script` 能接收 camera 捕获图像字段；
- streaming script 路径会把 `captured_image` 传给 LLM client；
- comic 路径会把 `reference_image` 传给 image-to-image provider。

## 目标

建立可信的 LangGraph 测试分层，让普通开发默认不调用真实 API，但能稳定验证：

1. `ScriptGraph` 和 `ComicGraph` 的 compiled graph 路径；
2. 每个关键节点的输入输出契约；
3. conditional edge 的主要分支；
4. trace 对节点执行结果和失败状态的记录；
5. live API 的最小 smoke 路径；
6. camera 后流程不被入口硬件依赖拖慢。

## 非目标

本次不改业务行为，不改变模型、prompt、图结构或前端状态机。

本次不引入昂贵的全量 live API 回归作为默认测试。

本次不把所有测试重构到全新框架，只修正契约并补关键缺口。

## 测试分层设计

### 1. Unit 层

默认开发快测，不能调用真实外部 API。

覆盖范围：

- schema 校验；
- prompt 构造；
- route 函数；
- node 输入输出契约；
- service parser / validation；
- provider 错误转换。

命令：

```bash
uv run pytest tests/backend/unit -q
```

要求：

- 所有 mock 数据统一使用 `panel_count=3-6`；
- 不使用真实 API key；
- 不访问真实 camera；
- 新增行为必须先写失败测试再实现。

### 2. Fake Graph Integration 层

用于验证 compiled LangGraph，不调用真实 API。

建议放在：

```text
tests/backend/integration/test_script_graph_contract.py
tests/backend/integration/test_comic_graph_contract.py
tests/backend/integration/test_trace_v2_integration.py
```

覆盖范围：

- `ScriptGraph` 用 fake LLM 跑 `graph.ainvoke`；
- `ComicGraph` 用 fake image provider 跑 `graph.ainvoke`；
- `ComicGraph` 用 `graph.astream(..., stream_mode="updates")` 断言节点顺序；
- condense 分支；
- errors 提前结束分支；
- reference image 分支；
- trace 成功和失败记录。

命令：

```bash
uv run pytest tests/backend/integration -m "not live" -q
```

要求：

- 不调用真实 API；
- 每个测试断言 workflow 契约，而不只是最终字段存在；
- 图级测试必须至少覆盖一条完整 `graph.ainvoke` 或 `graph.astream`。

### 3. Live API Smoke 层

用于最小真实 API 验证，必须显式开启。

建议放在：

```text
tests/backend/live/test_live_smoke.py
```

命令：

```bash
RUN_LIVE_API=1 uv run pytest tests/backend/live -q -s
```

覆盖范围：

- 真实 `ScriptGraph` 返回 `3-6` panels，且结构可解析；
- 真实 `ComicGraph` 使用固定小输入生成图片并保存；
- 可选：完整 `ScriptGraph -> ComicGraph` 一条最小链路。

要求：

- 没有 `RUN_LIVE_API=1` 时全部 skip；
- 使用 `pytest.mark.live` 标记；
- 输入尽量小，断言结构，不断言自然语言全文；
- 明确记录运行命令，避免把 fake integration 汇报成 live 测试。

### 4. Manual / Full Stack E2E 层

保留 `tests/e2e/e2e_test.py` 作为人工或发布前检查，不纳入默认开发快测。

需要修正其中旧的 `8-12` panel 预期为 `3-6`。

该层验证：

- 真实后端服务可达；
- HTTP API 串联可用；
- 图片 URL 可访问；
- history 可查询；
- 基础验证错误正确返回。

## 关键契约

### panel_count

唯一标准：`3 <= panel_count <= 6`，且 `len(panels) == panel_count`。

所有测试、fixture、README、E2E 输出都必须使用这一标准。

### ScriptGraph

有效输出必须包含：

- `slang`
- `origin`
- `explanation`
- `panel_count`
- `panels`

无效模型输出必须被识别为 invalid script，而不是静默通过。

### ComicGraph

正常短 prompt 路径：

```text
prompt_node -> comic_node -> save_node
```

超长 prompt 路径：

```text
prompt_node -> condense_node -> comic_node -> save_node
```

错误提前结束路径：

```text
prompt_node -> END
condense_node -> END
```

图片生成分支：

- 无 `reference_image`：调用 `generate_from_text`
- 有 `reference_image`：调用 `generate`

### Trace

trace 必须记录：

- `flow_type`
- `status`
- 节点名称列表；
- 成功时的关键节点输出；
- 失败时的 `failed` 状态；
- 大 base64 字段应 sanitize，不写入完整图片数据。

## TDD 执行要求

每个实现任务必须遵循 RED / GREEN / VERIFY：

### RED

先写测试，运行并确认失败。失败原因必须是目标行为缺失或旧契约错误，而不是 import error、拼写错误或环境缺失。

### GREEN

只做最小修改让测试通过。

### VERIFY

运行相关测试集合，并在交付说明中列出实际命令。

禁止：

- 先改实现再补测试；
- 只测试 mock 自身行为；
- 把 fake integration 说成 live API；
- 只写“应该通过”而不运行命令。

## 验收标准

完成后应满足：

1. 后端 unit 全集通过：

```bash
uv run pytest tests/backend/unit -q
```

2. fake integration 通过，且不调用真实 API：

```bash
uv run pytest tests/backend/integration -m "not live" -q
```

3. live 测试默认 skip：

```bash
uv run pytest tests/backend/live -q
```

4. 显式 live smoke 可运行：

```bash
RUN_LIVE_API=1 uv run pytest tests/backend/live -q -s
```

5. 所有 `8-12` panel 测试残留被移除或改为 `3-6`。

6. `tests/README.md` 和 `README.md` 的测试说明与真实测试分层一致。

7. 任何新补的 LangGraph 行为测试都包含 `graph.ainvoke` 或 `graph.astream` 层面的断言。

