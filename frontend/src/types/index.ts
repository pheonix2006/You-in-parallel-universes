export enum AppState {
  CAMERA_READY = 'CAMERA_READY',
  COUNTDOWN = 'COUNTDOWN',
  GENERATING = 'GENERATING',
  COMIC_READY = 'COMIC_READY',
  HISTORY = 'HISTORY',
  GALLERY = 'GALLERY',
  THEME_DRAW = 'THEME_DRAW',
}

export type GestureType = 'ok' | 'open_palm' | 'wave' | 'peace' | 'none';

export interface Panel {
  scene: string;
  dialogue: string;
}

export interface ScriptData {
  slang: string;
  origin: string;
  explanation: string;
  panel_count: number;
  panels: Panel[];
  theme_id: string;
  theme_name_zh: string;
}

export interface ScriptResponse {
  code: number;
  message: string;
  data: ScriptData;
}

export interface ComicResponse {
  code: number;
  message: string;
  data: {
    comic_url: string;
    thumbnail_url: string;
    history_id: string;
  };
}

export interface HistoryItem {
  id: string;
  slang: string;
  origin: string;
  explanation: string;
  panel_count: number;
  comic_url: string;
  thumbnail_url: string;
  comic_prompt: string;
  created_at: string;
}

export interface HistoryResponse {
  code: number;
  message: string;
  data: {
    items: HistoryItem[];
    total: number;
    page: number;
    page_size: number;
    total_pages: number;
  };
}

export interface GestureAction {
  gesture: GestureType;
  holdMs: number;
  action: string;
  label: string;
}

export interface ThemeMeta {
  id: string;
  name_zh: string;
  icon: string;
  color: string;
}

export interface SlideData {
  index: number;
  role: string;
  text: string;
  image_hint: string;
  image_prompt: string;
  approved: boolean;
}
