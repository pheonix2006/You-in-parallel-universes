export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || '';

export const API_ENDPOINTS = {
  GENERATE: '/api/generate',                     // unified SSE endpoint
  GENERATE_SCRIPT: '/api/generate-script',       // deprecated
  GENERATE_SCRIPT_STREAM: '/api/generate-script-stream', // deprecated
  GENERATE_COMIC: '/api/generate-comic',         // kept for standalone use
  HISTORY: '/api/history',
  THEMES: '/api/themes',
} as const;

export const TIMEOUTS = {
  SCRIPT_REQUEST: 360_000, // 6 min — 匹配后端 LLM 超时 300s + 余量
  COMIC_REQUEST: 400_000,
  HISTORY_REQUEST: 10_000,
} as const;
