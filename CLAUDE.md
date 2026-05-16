# You in Parallel Universes

> SOLID / KISS / DRY / YAGNI

## Project Overview

**You in Parallel Universes** is an AI-powered **free story comic generator** + **art gallery** for exhibition: user makes OK gesture via camera -> LLM observes photo (expression/posture) + random theme pack world -> generates fun 3-6 panel comic story -> user previews -> confirmed -> Image Gen produces comic strip -> display/download. **Idle 20s auto-enters art gallery mode**, Peace gesture to wake.

### Tech Stack

| Layer | Tech |
|-------|------|
| Frontend | React 19, TypeScript 5.7 (strict), Vite 6, Tailwind CSS 4 |
| Backend | FastAPI, Python 3.12, LangGraph |
| Gesture | MediaPipe Hands (OK / Peace / Open Palm / Wave) |
| Text LLM | Qwen 3.6 Plus (OpenRouter, OpenAI-compatible) |
| Image Gen | GPT-Image-2 (Replicate) — provider switchable (also: Qwen Image 2.0/DashScope, Gemini/OpenRouter) |
| Package | `uv` (Python), `npm` (Frontend) |
| Config | `pydantic-settings` + `.env` |
| Tracing | LangSmith (optional, 7-day retention) |

### Core Workflow

```
Camera -> OK gesture -> /api/generate (SSE) -> theme -> thinking -> script -> comic -> done
     -> Display comic -> [20s idle] -> Art Gallery (history carousel) -> [Peace] -> Back to camera
```

### Frontend State Machine (7 states)

```
                    +-- 20s idle --> GALLERY
                    |                   ^    |
                    |         [Peace]    |    | 8s auto-rotate
                    |                   v    |
  CAMERA_READY ---[OK]---> SCRIPT_LOADING ---> SCRIPT_PREVIEW
       ^  |              |fail                 |               | [Generate]
       |  |              v                     v               v
       |  |        CAMERA_READY        COMIC_GENERATING    COMIC_READY
       |  |                                                       |
       |  +------------------------ COMIC_READY <----------------+
       |  |                          |
       |  |                     [New Story / open_palm]
       |  |                          |
       |  |                          v
       |  |                   CAMERA_READY / HISTORY
       |  |
       |  +--[Peace]--> THEME_DRAW (CSGO-style theme draw)
       |                     |    ^
       |    [Peace] re-draw -+    |
       |                     |
       |    [OK] --> COUNTDOWN (with drawn theme) --> SCRIPT_LOADING
       |                     |
       +----[Open Palm]------+
       |                     |
       |    15s idle --------+
       +---------------------+
```

**Gesture Mapping:**

| Gesture | Current State | Target State |
|---------|---------------|--------------|
| OK | CAMERA_READY | SCRIPT_LOADING |
| Peace | CAMERA_READY | THEME_DRAW (draw) |
| Peace | THEME_DRAW | Re-draw |
| OK | THEME_DRAW | COUNTDOWN (with drawn theme) |
| Open Palm | THEME_DRAW | CAMERA_READY (cancel) |
| Peace | GALLERY | CAMERA_READY (wake) |
| Open Palm | any (non-generating) | CAMERA_READY |

**Idle Rule**: `CAMERA_READY` / `COMIC_READY` idle 20s -> `GALLERY`; `THEME_DRAW` idle 15s -> `CAMERA_READY`

### Requirements

- Python 3.12+, Node.js 18+, [uv](https://docs.astral.sh/uv/)
- API Keys: OpenRouter (Qwen 3.6 Plus) + Replicate (GPT-Image-2), or DashScope (Qwen Image 2.0) or OpenRouter (Gemini)

---

## Project Structure

```
YouInParallelUniverses/
├── backend/                      # FastAPI backend
│   ├── run.py                    # Backend entry (uvicorn, port 8889)
│   └── app/
│       ├── main.py               # App factory + lifespan + CORS + static mount
│       ├── config.py             # Pydantic Settings (from ../.env)
│       ├── dependencies.py       # FastAPI DI
│       ├── logging_config.py     # Logging (file + console + request_id)
│       ├── middleware.py         # RequestIdMiddleware
│       ├── routers/
│       │   ├── generate.py       # POST /api/generate (unified SSE endpoint)
│       │   ├── comic.py          # POST /api/generate-comic (standalone)
│       │   ├── history.py        # GET  /api/history
│       │   ├── themes.py         # GET  /api/themes (theme metadata)
│       │   └── traces.py         # GET  /api/traces
│       ├── schemas/
│       │   ├── common.py         # ApiResponse envelope + ErrorCode
│       │   ├── script.py         # ScriptData / Panel (panel_count: 3-6)
│       │   ├── comic.py          # ComicRequest / ComicResponse
│       │   └── history.py        # HistoryItem / HistoryResponse
│       ├── services/
│       │   ├── llm_client.py           # Vision LLM (OpenAI-compatible, retry + backoff)
│       │   ├── image_gen_client.py     # Backward-compatible wrapper -> provider
│       │   ├── image_gen/              # Provider abstraction layer
│       │   │   ├── base.py             # BaseImageGenProvider (abstract)
│       │   │   ├── dashscope_provider.py   # Qwen Image 2.0 (DashScope)
│       │   │   ├── openrouter_provider.py  # Gemini (OpenRouter)
│       │   │   ├── replicate_provider.py   # GPT-Image-2 (Replicate, default)
│       │   │   └── factory.py          # create_image_gen_client()
│       │   ├── history_service.py      # History CRUD (JSON file)
│       │   └── comic_service.py        # (legacy, now handled by graph)
│       ├── graphs/                     # LangGraph workflows
│       │   ├── state.py                # WorkflowState (TypedDict)
│       │   ├── pipeline_graph.py       # PipelineGraph: unified script-to-comic LangGraph
│       │   ├── comic_graph.py          # ComicGraph: standalone comic-only LangGraph
│       │   ├── trace_models.py         # Trace data models (NodeRecord with input field)
│       │   ├── trace_store.py          # Trace file storage + retention
│       │   └── trace_collector.py      # stream_with_trace + invoke_with_trace
│       ├── nodes/                      # LangGraph nodes
│       │   ├── script_node.py          # Generate story + script (uses chat_stream + SSE writer)
│       │   ├── prompt_node.py          # Build visual prompt from panels
│       │   ├── condense_node.py        # Truncate prompt if > 950 tokens
│       │   ├── comic_node.py           # Image gen (2688x1536, 16:9)
│       │   ├── save_node.py            # Save image + history record
│       │   └── revise_node.py          # Sensitive content retry (rewrite panels, 1 retry max)
│       └── prompts/
│           ├── script_prompt.py        # Story + script system prompt (photo analysis + theme world)
│           ├── comic_prompt.py         # Visual composition prompt + token counting
│           ├── condense_prompt.py      # Prompt condensation
│           ├── revise_prompt.py        # Sensitive content revision prompt
│           └── theme_packs.py          # Theme pack definitions (world_setting + visual_style)
│   ├── scripts/                        # 离线工具脚本
│   │   └── generate_theme_assets.py   # 主题概念图预生成 CLI（需从 backend/ 目录运行）
│   └── assets/                         # 预生成静态素材
│       └── themes/                     # 按主题 ID 组织
│           └── {theme_id}/
│               ├── concept.png         # 全尺寸概念图（THEME_DRAW 用）
│               ├── concept_thumb.png   # 缩略图
│               ├── meta.json           # prompt + 参数 + 审核状态
│               └── slides/             # 预生成幻灯片（COMIC_GENERATING 用）
│                   ├── slide_1.png + slide_1.json
│                   ├── slide_2.png + slide_2.json
│                   ├── slide_3.png + slide_3.json
│                   ├── slide_4.png + slide_4.json
│                   └── slide_5.png + slide_5.json
├── frontend/                     # React 19 + TypeScript + Vite
│   ├── vite.config.ts            # Vite config + API proxy -> localhost:8889
│   ├── tsconfig.app.json         # strict: true
│   └── src/
│       ├── main.tsx
│       ├── App.tsx               # Root: 8-state machine + idle timer + gallery
│       ├── components/
│       │   ├── CameraView/           # Camera feed + gesture overlay
│       │   ├── ThemeDrawView/        # CSGO-style theme draw animation
│       │   ├── ThemeConceptBackground/ # 主题概念图全屏背景（GENERATING 状态展示）
│       │   ├── ThemeSlideshow/          # COMIC_GENERATING 阶段的沉浸式图文幻灯片
│       │   ├── ScriptPreview/        # Story title + panel preview
│       │   ├── ComicDisplay/         # Fullscreen immersive comic + auto-fading labels
│       │   ├── GalleryView/          # Fullscreen museum-style crossfade carousel
│       │   ├── HistoryList/          # History list
│       │   ├── GlowBackground/      # Animated glow background
│       │   ├── GestureProgressRing/  # Gesture hold progress indicator
│       │   ├── GestureHint/          # Gesture instruction overlay
│       │   ├── GlassButton.tsx       # Glass-morphism button
│       │   ├── PageTransition.tsx    # Page transition animation
│       │   ├── LoadingOrb.tsx        # Loading animation
│       │   └── ErrorDisplay.tsx      # Error display
│       ├── hooks/
│       │   ├── useCamera.ts              # Camera stream management
│       │   ├── useMediaPipeHands.ts      # MediaPipe Hands init
│       │   ├── useGestureDetector.ts     # Frame-level gesture recognition
│       │   └── useGestureConfirm.ts      # Gesture hold/confirmation logic
│       ├── services/
│       │   └── api.ts                # Fetch wrapper + SSE generate() + legacy REST endpoints
│       ├── types/
│       │   └── index.ts              # AppState (8), GestureType (ok|peace|open_palm|wave|none)
│       ├── constants/
│       │   └── index.ts              # API_BASE_URL / ENDPOINTS / TIMEOUTS
│       └── utils/
│           └── gestureAlgo.ts        # detectGesture + WaveBuffer + detectWave
├── tests/
│   ├── backend/
│   │   ├── conftest.py               # Shared fixtures
│   │   ├── unit/                     # 29 test files (all services/nodes/graphs/routes)
│   │   └── integration/              # Real API + LangSmith + trace tests
│   ├── frontend/
│   │   ├── unit/                     # Vitest (smoke.test.ts)
│   │   └── e2e/                      # Playwright (core-flow.spec.ts)
│   └── e2e/                          # Full-stack E2E (e2e_test.py)
├── pyproject.toml                # Python deps (FastAPI, LangGraph, LangSmith, etc.)
├── start.py                      # Unified launcher (backend:8889 + frontend:5174)
└── .env.example                  # API keys + provider config template
```

### Backend Module Dependencies

```
routers/  -->  services/  -->  (llm_client | image_gen/ | prompts/ | storage/)  -->  schemas/ + config
              graphs/    -->  nodes/  -->  (services | prompts)
```

**LangGraph Pipelines:**
1. **PipelineGraph** (primary): `START -> script_node -> prompt_node -> [condense_node] -> comic_node -> [save_node | revise_node -> prompt_node] -> END` — unified script-to-comic pipeline with SSE streaming, sensitive retry, and trace collection
2. **ComicGraph** (standalone): `START -> prompt_node -> [condense_node] -> comic_node -> save_node -> END` — standalone comic generation (kept for independent use)

**Key Infrastructure:**
- `stream_with_trace()` — executes PipelineGraph with dual-stream (updates + custom events) and trace collection
- `_sanitize_for_storage()` — replaces base64 images with placeholders in traces, preserves prompts
- `NodeRecord.input` — captures full node input state for each node execution
- Frontend uses single `generate()` SSE function (`theme -> thinking -> script -> comic -> done`)

---

## API Spec

### Envelope

```json
{ "code": 0, "message": "success", "data": { ... } }
```

### Endpoints

| Endpoint | Method | Request | Response data |
|----------|--------|---------|---------------|
| `/api/generate` | POST | `{ captured_image? }` | SSE stream: `theme -> thinking -> script -> comic -> done \| error` |
| `/api/generate-comic` | POST | `{ slang, origin, explanation, panel_count, panels }` | `{ comic_url, thumbnail_url, history_id }` (standalone use) |
| `/api/history` | GET | `?page&page_size` | `{ items, total, page, page_size, total_pages }` |
| `/api/themes` | GET | - | `{ items: ThemePack[] }` |
| `/api/traces` | GET | `?days&limit` | Trace records |
| `/api/config` | GET | - | `{ script_timeout_s, comic_timeout_s }` |
| `/health` | GET | - | `{ status, app }` |

### Conventions

- **Field naming**: `snake_case` everywhere (`panel_count`, `comic_url`, `page_size`)
- **panel_count**: 3-6 (for 2x2/2x3 grid layouts)
- **Vite proxy**: `/api`, `/data`, and `/assets` -> `http://localhost:8889`
- **Comic storage**: `data/comics/YYYY-MM-DD/{uuid}.png`
- **Image size**: 2688x1536 (16:9 landscape)

### Error Codes

```python
class ErrorCode:
    BAD_REQUEST = 40001
    SCRIPT_LLM_FAILED = 50001
    SCRIPT_LLM_INVALID = 50002
    COMIC_LLM_FAILED = 50003
    COMIC_LLM_INVALID = 50004
    IMAGE_GEN_FAILED = 50005
    IMAGE_DOWNLOAD_FAILED = 50006
    INTERNAL_ERROR = 50007
```

---

## Testing

### Structure

```
tests/backend/unit/       # 29 files — all modules covered
tests/backend/integration/ # Real API, LangSmith, trace v2
tests/frontend/unit/      # Vitest smoke tests
tests/frontend/e2e/       # Playwright core-flow
tests/e2e/                # Full-stack E2E
```

### Shared Fixtures (conftest.py)

- `tmp_data_dir` — temp data dir + env vars
- `client` — httpx AsyncClient (ASGI)
- `mock_script_data` — mock LLM script response
- `mock_comic_prompt` — mock visual prompt
- `mock_image_gen_b64` — mock 64x64 PNG

### Naming Convention

```python
def test_<method>_<scenario>_<expected>(): ...
```

---

## Code Standards

### Python Backend

- FastAPI + Pydantic v2, `httpx` async with retry + backoff
- `pydantic-settings` from `../.env`, `logging.getLogger(__name__)`
- Custom exceptions per client: `LLMTimeoutError`, `LLMApiError`, `ImageGenApiError`, `ImageGenTimeoutError`
- Image gen provider abstraction: `BaseImageGenProvider` -> Replicate (default) / DashScope / OpenRouter (factory pattern)
- Type annotations: Python 3.12 style

### TypeScript Frontend

- React 19 function components + Hooks, Vite 6, Tailwind CSS 4
- `tsconfig.app.json` strict: true
- Component structure: one directory per component (`.tsx` + `.test.tsx`)
- App-level state machine (7 states), no global state library
- Gesture confirmation via `useGestureConfirm` hook (hold-to-activate pattern)

### Principles

- **S**: Routers = HTTP only, business logic in services/nodes, data in schemas
- **O**: Extend via Pydantic models, image gen via provider abstraction (Replicate / DashScope / OpenRouter)
- **D**: Settings injected, image gen via factory
- **KISS**: No over-abstraction for current scale
- **DRY**: Shared fixtures in conftest, shared types in `types/index.ts`
- **YAGNI**: Only implement what's needed now

---

## Quick Commands

```bash
# Start all (backend + frontend)
python start.py

# Backend only (port 8889)
uv run python backend/run.py

# Frontend only (port 5174)
cd frontend && npm run dev

# Backend unit tests
uv run pytest tests/backend/unit/ -v

# Backend integration tests (needs API keys)
uv run pytest tests/backend/integration/test_real_api.py -v -s

# Frontend unit tests
cd frontend && npx vitest run

# Frontend type check
cd frontend && npx tsc --noEmit

# Frontend build
cd frontend && npm run build

# Frontend E2E
cd frontend && npx playwright test

# Full-stack E2E
uv run python tests/e2e/e2e_test.py

# 主题概念图素材生成（需从 backend/ 目录运行，确保 .env 加载）
cd backend && uv run python scripts/generate_theme_assets.py --all           # 为所有主题生成
cd backend && uv run python scripts/generate_theme_assets.py --theme cyberpunk  # 单个主题
cd backend && uv run python scripts/generate_theme_assets.py --status       # 查看状态
cd backend && uv run python scripts/generate_theme_assets.py --approve <id> # 审核通过
cd backend && uv run python scripts/generate_theme_assets.py --theme <id> --prompt "..." --force  # 自定义 prompt 重跑

# 主题幻灯片素材生成
cd backend && uv run python scripts/generate_theme_assets.py --slides --all                 # 为所有主题生成 slides
cd backend && uv run python scripts/generate_theme_assets.py --slides --theme cyberpunk     # 单个主题
cd backend && uv run python scripts/generate_theme_assets.py --slides --theme cyberpunk --force  # 覆盖
cd backend && uv run python scripts/generate_theme_assets.py --slides --theme cyberpunk --text-only   # 仅重写文案
cd backend && uv run python scripts/generate_theme_assets.py --slides --theme cyberpunk --image-only  # 仅重生图片
cd backend && uv run python scripts/generate_theme_assets.py --approve-slides cyberpunk     # 审核通过所有 slides
cd backend && uv run python scripts/generate_theme_assets.py --approve-slide cyberpunk 1    # 审核通过单张 slide
```

---

## Pre-commit Checklist

- [ ] `uv run pytest tests/backend/unit/ -v` passes
- [ ] `cd frontend && npx vitest run` passes
- [ ] `cd frontend && npx tsc --noEmit` zero errors
- [ ] New/modified backend code has tests
- [ ] API fields use `snake_case`
- [ ] Frontend/backend types in sync
- [ ] SOLID / KISS / DRY / YAGNI
- [ ] No duplicate code
- [ ] Dependency direction: `routers -> services/nodes -> clients/prompts/storage -> schemas/config`
