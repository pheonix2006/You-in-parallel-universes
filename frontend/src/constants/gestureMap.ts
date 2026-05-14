import { AppState } from '../types';
import type { GestureAction } from '../types';

export const GESTURE_MAP: Record<AppState, GestureAction[]> = {
  [AppState.CAMERA_READY]: [
    { gesture: 'ok', holdMs: 2000, action: 'startCountdown', label: 'Take Photo' },
    { gesture: 'peace', holdMs: 0, action: 'enterDraw', label: '' },
  ],
  [AppState.THEME_DRAW]: [
    { gesture: 'peace', holdMs: 0, action: 'reDraw', label: '' },
    { gesture: 'ok', holdMs: 2000, action: 'confirmCountdown', label: 'Confirm Theme' },
    { gesture: 'open_palm', holdMs: 0, action: 'cancelDraw', label: '' },
  ],
  [AppState.COUNTDOWN]: [],
  [AppState.GENERATING]: [],
  [AppState.COMIC_READY]: [
    { gesture: 'ok', holdMs: 2000, action: 'startNew', label: 'New Slang' },
  ],
  [AppState.GALLERY]: [
    { gesture: 'peace', holdMs: 0, action: 'wakeUp', label: '' },
  ],
  [AppState.HISTORY]: [],
};
