# You in Parallel Universes

AI-powered interactive comic generator. Stand in front of the camera, make a gesture, and AI writes and draws a personalized comic about "the other you" in a parallel universe.

## Demo

[**You in Parallel Universes — Final Project (UCUG-1505 2026 Spring)**](https://www.bilibili.com/video/BV1JFLV6yEEF/)

<!-- TODO: Add a project screenshot or GIF here -->
<!-- ![Screenshot](docs/screenshot.png) -->

## How It Works

1. **Draw a theme** — Hold up a peace sign to shuffle through 20 parallel universe themes (cyberpunk, Studio Ghibli, ancient dynasty, etc.). Make an OK sign to lock one in.
2. **Strike a pose** — The camera takes your photo. The AI reads your expression, pose, clothing, who's standing next to you, and the background.
3. **Get your comic** — AI writes a short story based on your photo, then renders it into a multi-panel comic strip. You're the main character.

When nobody's using it, the installation turns into an art gallery, cycling through all the comics people have made. Peace gesture to wake it up.

## Highlights

- **Personalized** — Every comic is based on your actual photo, not a random character. Your face, your friends, your vibe.
- **20 unique themes** — Each run picks a random world, so even 10 people in a row get completely different results.
- **Real-time streaming** — Watch the AI write your story panel by panel instead of staring at a loading bar.
- **Auto language detection** — The system switches between Chinese and English based on who's in the photo.
- **Art gallery mode** — Idle for 20 seconds and the installation becomes a museum-style exhibition of past creations.

## Quick Start

### Prerequisites

- Python 3.12+, Node.js 18+, [uv](https://docs.astral.sh/uv/)
- API keys: [OpenRouter](https://openrouter.ai/) (Qwen 3.6 Plus) + [Replicate](https://replicate.com/) (GPT-Image-2)

### Install & Run

```bash
# Clone and configure
git clone <repo-url> && cd you-in-parallel-universes
cp .env.example .env   # Fill in your API keys

# Install
uv sync
cd frontend && npm install && cd ..

# Start (both frontend + backend)
python start.py
```

Frontend: `http://localhost:5173` | Backend: `http://localhost:8888`

## Tech Stack

| Layer | Tech |
|-------|------|
| Frontend | React 19, TypeScript, Vite 6, Tailwind CSS 4 |
| Backend | FastAPI, Python 3.12, LangGraph |
| Gesture | MediaPipe Hands |
| Story AI | Qwen 3.6 Plus via OpenRouter |
| Image AI | GPT-Image-2 via Replicate |

## License

MIT
