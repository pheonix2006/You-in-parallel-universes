import { useState, useEffect, useRef, useCallback } from 'react';
import type { SlideData } from '../../types';
import LoadingOrb from '../LoadingOrb';

interface ThemeSlideshowProps {
  themeId: string;
  themeName?: string;
}

const SLIDE_INTERVAL_MS = 20_000;
const TRANSITION_MS = 1500;
const SLIDE_COUNT = 5;

async function loadSlide(themeId: string, index: number): Promise<SlideData | null> {
  try {
    const resp = await fetch(`/assets/themes/${themeId}/slides/slide_${index}.json`);
    if (!resp.ok) return null;
    const data: SlideData = await resp.json();
    return data.approved ? data : null;
  } catch {
    return null;
  }
}

function slideImageUrl(themeId: string, index: number): string {
  return `/assets/themes/${themeId}/slides/slide_${index}.png`;
}

export default function ThemeSlideshow({ themeId, themeName }: ThemeSlideshowProps) {
  const [slides, setSlides] = useState<SlideData[]>([]);
  const [currentIndex, setCurrentIndex] = useState(0);
  const [isTransitioning, setIsTransitioning] = useState(false);
  const [imageLoaded, setImageLoaded] = useState(false);
  const [imageError, setImageError] = useState(false);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const transitioningRef = useRef(false);

  // Load all slides
  useEffect(() => {
    if (!themeId) return;

    let cancelled = false;
    (async () => {
      const loaded: SlideData[] = [];
      for (let i = 1; i <= SLIDE_COUNT; i++) {
        const data = await loadSlide(themeId, i);
        if (data) loaded.push(data);
      }
      if (!cancelled && loaded.length > 0) {
        setSlides(loaded);
      }
    })();

    return () => { cancelled = true; };
  }, [themeId]);

  // Auto-advance
  const advance = useCallback(() => {
    if (slides.length <= 1) return;
    if (transitioningRef.current) return;
    transitioningRef.current = true;
    setIsTransitioning(true);
    setTimeout(() => {
      setCurrentIndex((prev) => (prev + 1) % slides.length);
      setIsTransitioning(false);
      transitioningRef.current = false;
    }, TRANSITION_MS);
  }, [slides.length]);

  useEffect(() => {
    if (slides.length <= 1) return;
    timerRef.current = setTimeout(advance, SLIDE_INTERVAL_MS);
    return () => { if (timerRef.current) clearTimeout(timerRef.current); };
  }, [advance, currentIndex, slides.length]);

  // Fallback to LoadingOrb when no slides available
  if (slides.length === 0) {
    return (
      <div className="fixed inset-0 bg-black flex items-center justify-center z-0">
        <LoadingOrb
          label="CREATING"
          subtext={
            themeName
              ? `正在以 ${themeName} 风格创作 / Painting in ${themeName} style...`
              : '正在生成漫画 / Bringing your comic to life...'
          }
        />
      </div>
    );
  }

  const currentSlide = slides[currentIndex];
  const imgUrl = slideImageUrl(themeId, currentSlide.index);

  return (
    <div className="fixed inset-0 bg-black flex z-0">
      {/* Left panel: LoadingOrb + text + status */}
      <aside
        className="relative z-10 flex h-full flex-col justify-center gap-8 px-8 py-20"
        style={{
          width: 'calc(100vw - min(100vw, 100vh * 1.5))',
          minWidth: '200px',
          borderRight: '1px solid rgba(255,255,255,0.06)',
        }}
      >
        <LoadingOrb
          label="CREATING"
          subtext={
            themeName
              ? `正在以 ${themeName} 风格创作`
              : '正在生成漫画'
          }
        />

        {/* Slide text */}
        <div
          className="flex flex-col gap-3 transition-opacity ease-in-out"
          style={{
            opacity: isTransitioning ? 0 : 1,
            transitionDuration: `${TRANSITION_MS}ms`,
          }}
        >
          <p
            className="text-[10px] tracking-[0.25em] font-display"
            style={{ color: 'rgba(255,183,77,0.3)' }}
          >
            {currentSlide.role}
          </p>
          <p
            className="text-base leading-relaxed"
            style={{ color: 'rgba(255,255,255,0.65)' }}
          >
            {currentSlide.text}
          </p>
        </div>

        {/* Progress dots */}
        {slides.length > 1 && (
          <div className="flex gap-2">
            {slides.map((_, idx) => (
              <span
                key={idx}
                className="rounded-full w-1.5 h-1.5 transition-all duration-1000"
                style={{
                  backgroundColor:
                    idx === currentIndex
                      ? 'rgba(255,183,77,0.6)'
                      : 'rgba(255,255,255,0.15)',
                  transform: idx === currentIndex ? 'scale(1.3)' : 'scale(1)',
                }}
              />
            ))}
          </div>
        )}
      </aside>

      {/* Right side: 3:2 image, height-aligned, right-aligned */}
      <section className="relative flex h-full flex-1 items-center justify-end overflow-hidden bg-black">
        {/* Previous slide (cross-fade base layer) */}
        {slides.length > 1 && (
          <img
            src={slideImageUrl(themeId, slides[(currentIndex - 1 + slides.length) % slides.length].index)}
            alt=""
            className="absolute top-0 right-0 h-full w-auto object-contain object-right transition-opacity ease-in-out"
            style={{
              opacity: isTransitioning ? 0.3 : 0,
              transitionDuration: `${TRANSITION_MS}ms`,
            }}
          />
        )}
        {/* Current image */}
        <img
          src={imgUrl}
          alt={currentSlide.role}
          className={`relative h-full w-auto object-contain object-right transition-opacity ease-in-out ${
            imageLoaded ? 'opacity-100' : 'opacity-0'
          } ${imageError ? 'hidden' : ''}`}
          style={{
            transitionDuration: `${TRANSITION_MS}ms`,
            opacity: isTransitioning ? 0 : imageLoaded ? 1 : 0,
          }}
          onLoad={() => setImageLoaded(true)}
          onError={() => setImageError(true)}
        />
      </section>
    </div>
  );
}
