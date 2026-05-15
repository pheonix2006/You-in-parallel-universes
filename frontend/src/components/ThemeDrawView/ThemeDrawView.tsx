import { useRef, useState, useCallback, useEffect } from 'react';
import type { ThemeMeta } from '../../types';
import './ThemeDrawView.css';

interface ThemeDrawViewProps {
  themes: ThemeMeta[];
  onDrawComplete: (theme: ThemeMeta) => void;
}

type DrawPhase = 'idle' | 'spinning' | 'revealed';

export default function ThemeDrawView({ themes, onDrawComplete }: ThemeDrawViewProps) {
  const [phase, setPhase] = useState<DrawPhase>('idle');
  const [revealedTheme, setRevealedTheme] = useState<ThemeMeta | null>(null);
  const stripRef = useRef<HTMLDivElement>(null);
  const spinningRef = useRef(false);

  const startDraw = useCallback(() => {
    if (spinningRef.current || themes.length === 0) return;
    spinningRef.current = true;
    setPhase('spinning');
    setRevealedTheme(null);

    const cardWidth = 128; // 120px card + 8px gap
    const containerWidth = stripRef.current?.parentElement?.offsetWidth ?? 600;

    const targetIndex = Math.floor(Math.random() * themes.length);
    const totalCards = themes.length * 2 + targetIndex;
    const targetOffset = totalCards * cardWidth - containerWidth / 2 + cardWidth / 2;

    const strip = stripRef.current;
    if (!strip) return;

    strip.style.transition = 'none';
    strip.style.transform = 'translateX(0)';

    requestAnimationFrame(() => {
      requestAnimationFrame(() => {
        strip.style.transition = 'transform 3.5s cubic-bezier(0.15, 0.8, 0.3, 1)';
        strip.style.transform = `translateX(-${targetOffset}px)`;
      });
    });

    setTimeout(() => {
      const winner = themes[targetIndex];
      setRevealedTheme(winner);
      setPhase('revealed');
      onDrawComplete(winner);
      spinningRef.current = false;
    }, 3700);
  }, [themes, onDrawComplete]);

  useEffect(() => {
    if (phase === 'idle') {
      startDraw();
    }
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const stripItems = [...themes, ...themes, ...themes];

  return (
    <div className="theme-draw-container">
      <div className="theme-draw-label">▼ WIN LINE ▼</div>
      <div className="theme-draw-viewport">
        <div className="theme-draw-indicator" />
        <div className="theme-draw-strip" ref={stripRef}>
          {stripItems.map((t, i) => (
            <div
              key={`${t.id}-${i}`}
              className="theme-draw-card"
              style={{
                borderColor: `${t.color}66`,
                background: `linear-gradient(135deg, ${t.color}22, ${t.color}44)`,
              }}
            >
              <span className="theme-draw-card-icon">{t.icon}</span>
              <span className="theme-draw-card-name" style={{ color: t.color }}>
                {t.name_zh}
              </span>
            </div>
          ))}
        </div>
      </div>

      {phase === 'revealed' && revealedTheme && (
        <div className="theme-draw-result">
          <span className="theme-draw-result-icon">{revealedTheme.icon}</span>
          <span
            className="theme-draw-result-name"
            style={{ color: revealedTheme.color }}
          >
            {revealedTheme.name_zh}
          </span>
          <span className="theme-draw-result-hint">
            OK Confirm / ✌️ Re-draw
          </span>
        </div>
      )}

      {phase === 'spinning' && (
        <div className="theme-draw-rolling">Drawing...</div>
      )}
    </div>
  );
}
