import { useState, useEffect, useRef, useCallback } from 'react';
import type { HistoryItem } from '../../types';
import ComicShowcase from '../ComicShowcase/ComicShowcase';

interface GalleryViewProps {
  items: HistoryItem[];
  intervalMs?: number;
}

function EmptyState() {
  return (
    <div className="fixed inset-0 flex flex-col items-center justify-center gap-4 bg-black" data-testid="gallery-empty">
      <h1
        className="text-3xl tracking-[0.3em] font-display"
        style={{ color: 'rgba(255,183,77,0.5)', animation: 'gallery-breathe 4s ease-in-out infinite' }}
      >
        PARALLEL UNIVERSES
      </h1>
      <p
        className="text-sm font-display tracking-wider"
        style={{ color: 'rgba(255,255,255,0.25)' }}
      >
        ✌️ to create your first comic
      </p>
    </div>
  );
}

export default function GalleryView({ items, intervalMs = 15000 }: GalleryViewProps) {
  const [currentIndex, setCurrentIndex] = useState(0);
  const [isTransitioning, setIsTransitioning] = useState(false);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const transitioningRef = useRef(false);

  const advance = useCallback(() => {
    if (items.length <= 1) return;
    if (transitioningRef.current) return;
    transitioningRef.current = true;
    setIsTransitioning(true);
    setTimeout(() => {
      setCurrentIndex((prev) => (prev + 1) % items.length);
      setIsTransitioning(false);
      transitioningRef.current = false;
    }, 1500);
  }, [items.length]);

  useEffect(() => {
    if (items.length <= 1) return;
    timerRef.current = setInterval(advance, intervalMs);
    return () => { if (timerRef.current) clearInterval(timerRef.current); };
  }, [advance, intervalMs, items.length]);

  const item = items[currentIndex];

  if (items.length === 0) return <EmptyState />;

  return (
    <div data-testid="gallery-view" className="fixed inset-0 bg-black">
      {/* Entrance overlay */}
      <div
        data-testid="gallery-entrance"
        className="absolute inset-0 pointer-events-none z-20"
        style={{ animation: 'gallery-entrance-fade 2000ms ease-in-out forwards' }}
      />

      <ComicShowcase
        imageUrl={item.comic_url}
        imageAlt={`Comic for "${item.slang}"`}
        slang={item.slang}
        origin={item.origin}
        explanation={item.explanation}
        imageClassName={isTransitioning ? 'opacity-0' : 'opacity-100'}
        labelStyle={{ opacity: isTransitioning ? 0 : 1 }}
        dots={(
          <div className="flex gap-2 mt-1" data-testid="gallery-dots">
            {items.map((_, idx) => (
              <span
                key={idx}
                data-testid={`gallery-dot-${idx}`}
                className="rounded-full w-1.5 h-1.5"
                style={{
                  backgroundColor:
                    idx === currentIndex ? 'rgba(255,183,77,0.6)' : 'rgba(255,255,255,0.15)',
                  transition: 'background-color 1500ms ease-in-out',
                }}
              />
            ))}
          </div>
        )}
        hint={(
          <p
            className="absolute top-4 right-6 z-10 text-[9px] tracking-[0.2em] font-display"
            style={{ color: 'rgba(255,255,255,0.12)' }}
          >
            ✌️ to interact
          </p>
        )}
      />
    </div>
  );
}
