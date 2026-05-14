import { useRef, useState, useEffect, useCallback } from 'react';
import { AppState } from './types';
import type { ScriptData, HistoryItem, ThemeMeta } from './types';
import { useCamera } from './hooks/useCamera';
import { useGestureDetector } from './hooks/useGestureDetector';
import { useGestureConfirm } from './hooks/useGestureConfirm';
import { useMediaPipeHands } from './hooks/useMediaPipeHands';
import { generate, getHistory, fetchConfig, fetchThemes } from './services/api';
import GlowBackground from './components/GlowBackground/GlowBackground';
import PageTransition from './components/PageTransition';
import CameraView from './components/CameraView/CameraView';
import { CountdownCapture } from './components/CountdownCapture';
import ComicDisplay from './components/ComicDisplay/ComicDisplay';
import HistoryList from './components/HistoryList/HistoryList';
import GalleryView from './components/GalleryView/GalleryView';
import GestureProgressRing from './components/GestureProgressRing/GestureProgressRing';
import GestureHint from './components/GestureHint/GestureHint';
import ErrorDisplay from './components/ErrorDisplay';
import LoadingOrb from './components/LoadingOrb';
import ThinkingDisplay from './components/ThinkingDisplay/ThinkingDisplay';
import ThemeDrawView from './components/ThemeDrawView/ThemeDrawView';
import ThemeConceptBackground from './components/ThemeConceptBackground/ThemeConceptBackground';
import ThemeSlideshow from './components/ThemeSlideshow/ThemeSlideshow';

function App() {
  const [appState, setAppState] = useState<AppState>(AppState.CAMERA_READY);
  const [scriptData, setScriptData] = useState<ScriptData | null>(null);
  const [comicUrl, setComicUrl] = useState<string>('');
  const [historyItems, setHistoryItems] = useState<HistoryItem[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [galleryItems, setGalleryItems] = useState<HistoryItem[]>([]);
  // eslint-disable-next-line @typescript-eslint/no-unused-vars
  const [_referenceImage, setReferenceImage] = useState<string | null>(null);
  const [thinkingText, setThinkingText] = useState('');
  const [generatingPhase, setGeneratingPhase] = useState<'thinking' | 'comic'>('thinking');
  const [themeName, setThemeName] = useState('');
  const [themes, setThemes] = useState<ThemeMeta[]>([]);
  const [drawnTheme, setDrawnTheme] = useState<ThemeMeta | null>(null);
  const [drawKey, setDrawKey] = useState(0);
  // 从 SSE theme 事件获取的主题 ID（OK 手势场景下 drawnTheme 为 null）
  const [sseThemeId, setSseThemeId] = useState('');
  // 当前活跃的主题 ID（用于生成阶段的背景展示）
  const activeThemeId = sseThemeId || scriptData?.theme_id || drawnTheme?.id || '';

  const appStateRef = useRef<AppState>(appState);
  const setAppStateSync = useCallback((newState: AppState) => {
    appStateRef.current = newState;
    setAppState(newState);
  }, []);

  // ── Fetch backend config (timeouts) ──
  useEffect(() => {
    fetchConfig();
  }, []);

  // ── Fetch themes on mount ──
  useEffect(() => {
    fetchThemes()
      .then((resp) => setThemes(resp.data))
      .catch(() => { /* themes unavailable — draw path disabled */ });
  }, []);

  // ── Navigation ──
  const goHome = useCallback(() => {
    setScriptData(null);
    setComicUrl('');
    setReferenceImage(null);
    setError(null);
    setThemeName('');
    setSseThemeId('');
    setDrawnTheme(null);
    setAppStateSync(AppState.CAMERA_READY);
  }, [setAppStateSync]);


  // ── Idle Timer ──
  const IDLE_TIMEOUT_MS = 20_000;
  const IDLE_STATES = new Set([AppState.CAMERA_READY, AppState.COMIC_READY]);
  const GLOW_STATES = new Set([AppState.GENERATING]);
  const idleTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const startIdleTimer = useCallback(() => {
    if (idleTimerRef.current) clearTimeout(idleTimerRef.current);
    idleTimerRef.current = setTimeout(() => setAppStateSync(AppState.GALLERY), IDLE_TIMEOUT_MS);
  }, [setAppStateSync]);

  const resetIdleTimer = useCallback(() => { startIdleTimer(); }, [startIdleTimer]);

  useEffect(() => {
    if (IDLE_STATES.has(appState)) startIdleTimer();
    else if (idleTimerRef.current) { clearTimeout(idleTimerRef.current); idleTimerRef.current = null; }
    return () => { if (idleTimerRef.current) clearTimeout(idleTimerRef.current); };
  }, [appState, startIdleTimer]);

  // ── drawnTheme lifecycle: only valid within one round ──
  // Any transition TO CAMERA_READY resets drawnTheme so the next round
  // starts clean — whether via goHome, GALLERY wave, or error recovery.
  useEffect(() => {
    if (appState === AppState.CAMERA_READY) {
      setDrawnTheme(null);
    }
  }, [appState]);

  // THEME_DRAW idle: 15s → CAMERA_READY
  const drawIdleRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    if (appState === AppState.THEME_DRAW) {
      drawIdleRef.current = setTimeout(() => {
        setDrawnTheme(null);
        setAppStateSync(AppState.CAMERA_READY);
      }, 15_000);
    }
    return () => {
      if (drawIdleRef.current) clearTimeout(drawIdleRef.current);
    };
  }, [appState, setAppStateSync]);

  // ── Camera ──
  const { videoRef, isReady, error: cameraError, restart: restartCamera } = useCamera();

  // ── Unified generation: script → comic (single SSE stream) ──
  const handleGenerate = useCallback(async (capturedImage: string) => {
    setReferenceImage(capturedImage);
    setError(null);
    setThinkingText('');
    setGeneratingPhase('thinking');
    setAppStateSync(AppState.GENERATING);

    try {
      await generate(
        (text) => setThinkingText((prev) => prev + text),
        (data) => {
          setScriptData(data);
          setGeneratingPhase('comic');
        },
        (comicData) => {
          setComicUrl(comicData.comic_url);
          setAppStateSync(AppState.COMIC_READY);
        },
        (msg) => { throw new Error(msg); },
        (theme) => {
          setThemeName(theme.theme_name_zh);
          if (theme.theme_id) setSseThemeId(theme.theme_id);
        },
        capturedImage,
        drawnTheme?.id,
      );
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Failed to generate';
      setError(msg);
      setAppStateSync(AppState.CAMERA_READY);
    }
  }, [setAppStateSync, drawnTheme]);

  // ── Gesture detection (frame-level) ──
  // [UNUSED] Wave handler — Gallery now uses peace gesture via gestureMap.
  // Kept because useGestureDetector still accepts onWaveDetected callback.
  const handleWaveDetected = useCallback(() => {
    if (appStateRef.current === AppState.GALLERY) {
      setAppStateSync(AppState.CAMERA_READY);
    }
  }, [setAppStateSync]);

  const { processLandmarks, currentGesture } = useGestureDetector({
    onWaveDetected: handleWaveDetected,
  });

  const handleMediaPipeResults = useCallback(
    (landmarks: { x: number; y: number; z: number }[]) => {
      processLandmarks(landmarks);
    },
    [processLandmarks],
  );

  const { canvasRef } = useMediaPipeHands({
    videoRef,
    onResults: handleMediaPipeResults,
  });

  // ── Gesture confirm layer ──
  const handleGestureAction = useCallback((action: string) => {
    switch (action) {
      case 'startCountdown': setAppStateSync(AppState.COUNTDOWN); break;
      case 'startNew': goHome(); break;
      case 'wakeUp': setAppStateSync(AppState.CAMERA_READY); break;
      case 'enterDraw':
        if (themes.length > 0) {
          setDrawKey((k) => k + 1);
          setAppStateSync(AppState.THEME_DRAW);
        }
        break;
      case 'reDraw':
        setDrawnTheme(null);
        setDrawKey((k) => k + 1);
        break;
      case 'confirmCountdown':
        if (drawnTheme) setAppStateSync(AppState.COUNTDOWN);
        break;
      case 'cancelDraw':
        setDrawnTheme(null);
        setAppStateSync(AppState.CAMERA_READY);
        break;
    }
  }, [goHome, setAppStateSync, themes.length, drawnTheme]);

  const { activeGesture, progress, label, feedGesture } = useGestureConfirm({
    appState,
    onConfirmed: handleGestureAction,
  });

  // Feed currentGesture to confirm layer + reset idle timer
  useEffect(() => {
    feedGesture(currentGesture);
    if (currentGesture !== 'none' && IDLE_STATES.has(appState)) {
      resetIdleTimer();
    }
    if (currentGesture !== 'none' && appState === AppState.THEME_DRAW) {
      if (drawIdleRef.current) clearTimeout(drawIdleRef.current);
      drawIdleRef.current = setTimeout(() => {
        setDrawnTheme(null);
        setAppStateSync(AppState.CAMERA_READY);
      }, 15_000);
    }
  }, [currentGesture, feedGesture, appState, resetIdleTimer, setAppStateSync]);

  // ── History ──
  const fetchHistory = useCallback(async () => {
    setHistoryLoading(true);
    setError(null);
    try {
      const response = await getHistory(1, 20);
      setHistoryItems(response.data.items);
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Failed to load history';
      setError(msg);
    } finally {
      setHistoryLoading(false);
    }
  }, []);

  useEffect(() => {
    if (appState === AppState.HISTORY) {
      fetchHistory();
    }
  }, [appState, fetchHistory]);

  // ── Gallery data ──
  useEffect(() => {
    if (appState === AppState.GALLERY) {
      getHistory(1, 50).then(r => setGalleryItems(r.data.items)).catch(() => {});
    }
  }, [appState]);

  // ── Render ──
  // Camera must stay mounted (not just alive in GALLERY) — CSS-hidden when unused
  // so the <video> element is never unmounted, preserving the stream + MediaPipe loop
  const showCamera = appState === AppState.CAMERA_READY
      || appState === AppState.COUNTDOWN
      || appState === AppState.THEME_DRAW
      || appState === AppState.GALLERY;
  const isHistory = appState === AppState.HISTORY;

  return (
    <div className="relative w-full h-full bg-black text-white flex flex-col">
      {/* Global glow background — only during loading states */}
      {GLOW_STATES.has(appState) && <GlowBackground />}

      {/* Theme visuals — at root level so `fixed` positioning works correctly */}
      {/* PageTransition uses CSS transform which breaks fixed positioning in descendants */}
      {appState === AppState.GENERATING && generatingPhase === 'thinking' && activeThemeId && (
        <ThemeConceptBackground themeId={activeThemeId} />
      )}
      {appState === AppState.GENERATING && generatingPhase === 'comic' && activeThemeId && (
        <ThemeSlideshow themeId={activeThemeId} themeName={themeName} />
      )}

      {/* Main Content */}
      <main className="relative z-10 flex-1 flex flex-col items-center justify-center overflow-hidden">
        {/* Camera always mounted — CSS-hidden when not needed to keep stream + MediaPipe alive */}
        <div
          className={!showCamera ? 'absolute w-0 h-0 overflow-hidden opacity-0 pointer-events-none' : undefined}
          aria-hidden={!showCamera}
        >
          <div className={`fixed inset-0 ${
            appState === AppState.GALLERY ? 'opacity-0 pointer-events-none' : ''
          }`}>
            <CameraView
              videoRef={videoRef}
              canvasRef={canvasRef}
              className={`w-full h-full ${isReady ? '' : 'invisible'}`}
            />
            {!isReady && appState !== AppState.GALLERY && (
              <div className="absolute inset-0 flex flex-col items-center justify-center gap-4">
                {cameraError ? (
                  <ErrorDisplay message={cameraError} onRetry={restartCamera} retryText="Restart Camera" />
                ) : (
                  <p className="text-[11px]" style={{ color: 'rgba(255,255,255,0.3)' }}>
                    Starting camera...
                  </p>
                )}
              </div>
            )}
          </div>
        </div>

        {/* COUNTDOWN */}
        {appState === AppState.COUNTDOWN && (
          <CountdownCapture
            videoRef={videoRef}
            onCapture={handleGenerate}
          />
        )}

        {/* THEME_DRAW */}
        {appState === AppState.THEME_DRAW && themes.length > 0 && (
          <ThemeDrawView
            key={drawKey}
            themes={themes}
            onDrawComplete={(theme) => setDrawnTheme(theme)}
          />
        )}

        {/* GENERATING — overlay content only; theme visuals at root level */}
        {appState === AppState.GENERATING && generatingPhase === 'thinking' && (
          <PageTransition>
            <div className="relative z-10 flex flex-col items-center justify-center py-16 gap-4">
              {error ? (
                <ErrorDisplay message={error} onRetry={goHome} retryText="Try Again" />
              ) : (
                <>
                  <LoadingOrb
                    label="THINKING"
                    subtext="AI 正在构思剧本 / AI is crafting your story..."
                  />
                  <ThinkingDisplay
                    text={thinkingText}
                    isActive={generatingPhase === 'thinking'}
                  />
                </>
              )}
            </div>
          </PageTransition>
        )}

        {/* COMIC_READY */}
        {appState === AppState.COMIC_READY && (
          <ComicDisplay
            comicUrl={comicUrl}
            slang={scriptData?.slang ?? ''}
            origin={scriptData?.origin}
            explanation={scriptData?.explanation}
          />
        )}

        {/* HISTORY */}
        {isHistory && (
          <PageTransition>
            <HistoryList
              items={historyItems}
              isLoading={historyLoading}
              error={error}
              onRetry={fetchHistory}
              onBack={goHome}
            />
          </PageTransition>
        )}

        {/* GALLERY */}
        {appState === AppState.GALLERY && (
          <GalleryView items={galleryItems} />
        )}
      </main>
      <GestureProgressRing gesture={activeGesture} progress={progress} label={label} />
      <GestureHint appState={appState} />
    </div>
  );
}

export default App;
