import { useState, useEffect, useRef, useCallback } from 'react';
import type { SlideData } from '../../types';
import LoadingOrb from '../LoadingOrb';

/**
 * ThemeSlideshow — COMIC_GENERATING 阶段的沉浸式图文幻灯片
 *
 * 布局逻辑：
 * - 屏幕比例 16:9，slide 图片比例 3:2 (1536x1024)
 * - 右侧图片高度撑满屏幕（h-full），右对齐，不裁切（object-contain）
 * - 3:2 图片在 16:9 屏幕高度撑满后，左侧自然留出 ~15% 空间
 * - 左侧黑底区域放 LoadingOrb + 文案 + 进度指示 + 状态提示
 * - 零裁切，零图片内容损失
 *
 * 关键尺寸计算（1920x1080 屏幕）：
 * - 图片高度 = 1080px，宽度 = 1080 × 3/2 = 1620px
 * - 左侧空间 = 1920 - 1620 = 300px ≈ 15.6%
 */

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

  // Load all approved slides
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

  const currentSlide = slides[currentIndex] ?? null;

  // 切换 slide 时重置图片加载状态
  useEffect(() => {
    setImageLoaded(false);
    setImageError(false);
  }, [currentSlide?.index]);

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

  // 无 slides 时降级为 LoadingOrb
  if (slides.length === 0) {
    return (
      <div className="fixed inset-0 bg-black flex items-center justify-center z-0">
        <LoadingOrb
          label="CREATING"
          subtext={
            themeName
              ? `Painting in ${themeName} style...`
              : 'Bringing your comic to life...'
          }
        />
      </div>
    );
  }

  if (!currentSlide) return null;

  const imgUrl = slideImageUrl(themeId, currentSlide.index);

  return (
    <div className="fixed inset-0 bg-black z-0">
      {/* 右侧：3:2 图片，absolute 定位，高度撑满屏幕，右对齐，不裁切 */}
      {/* Cross-fade 底层：前一张 slide */}
      {slides.length > 1 && (
        <img
          src={slideImageUrl(themeId, slides[(currentIndex - 1 + slides.length) % slides.length].index)}
          alt=""
          className="absolute top-0 right-0 h-full object-contain object-right transition-opacity ease-in-out"
          style={{
            opacity: isTransitioning ? 0.3 : 0,
            transitionDuration: `${TRANSITION_MS}ms`,
          }}
        />
      )}
      {/* 当前 slide：高度 100% 撑满，不裁切，右对齐 */}
      <img
        src={imgUrl}
        alt={currentSlide.role}
        className={`absolute top-0 right-0 h-full object-contain object-right transition-opacity ease-in-out ${
          imageError ? 'hidden' : ''
        }`}
        style={{
          opacity: isTransitioning ? 0 : imageLoaded ? 1 : 0,
          transitionDuration: `${TRANSITION_MS}ms`,
        }}
        onLoad={() => setImageLoaded(true)}
        onError={() => setImageError(true)}
      />

      {/* 左侧面板：精确填充图片右侧以外的空间 */}
      <aside
        className="relative z-10 flex h-full flex-col justify-center gap-8 border-r border-white/5 bg-black px-8 py-20"
        style={{ width: 'calc(100vw - 100vh * 1.5)' }}
      >
        <LoadingOrb
          label="CREATING"
          subtext={
            themeName
              ? `Painting in ${themeName} style`
              : 'Bringing your comic to life'
          }
        />

        {/* 文案区域 */}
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
            className="text-sm leading-relaxed"
            style={{ color: 'rgba(255,255,255,0.65)' }}
          >
            {currentSlide.text}
          </p>
        </div>

        {/* 进度点 */}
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
    </div>
  );
}
