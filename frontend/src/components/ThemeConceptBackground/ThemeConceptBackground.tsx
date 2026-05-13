import { useState } from 'react';

interface ThemeConceptBackgroundProps {
  themeId: string;
}

/**
 * 主题概念背景图组件
 * 在 GENERATING 状态的 comic 阶段展示主题相关的概念艺术图作为全屏背景。
 * 图片加载失败时静默降级（不显示），不影响现有体验。
 */
export default function ThemeConceptBackground({ themeId }: ThemeConceptBackgroundProps) {
  const [loaded, setLoaded] = useState(false);
  const [error, setError] = useState(false);

  if (error || !themeId) return null;

  return (
    <div className="fixed inset-0 z-0">
      <img
        src={`/assets/themes/${themeId}/concept_thumb.png`}
        alt=""
        className={`absolute inset-0 w-full h-full object-cover transition-opacity duration-700 ${
          loaded ? 'opacity-100' : 'opacity-0'
        }`}
        onLoad={() => setLoaded(true)}
        onError={() => setError(true)}
      />
      {/* 暗色渐变遮罩，保证文字可读 */}
      <div className="absolute inset-0 bg-gradient-to-b from-black/60 via-black/70 to-black/80" />
    </div>
  );
}
