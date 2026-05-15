import { useState } from 'react';

interface ThemeConceptBackgroundProps {
  themeId: string;
}

/**
 * 主题概念背景图组件
 *
 * 布局策略：
 * - concept 图比例可能是 16:9 或 3:2，屏幕为 16:9
 * - 高度对齐屏幕（h-full），不裁切（object-contain），居中显示
 * - 图片两侧允许有黑边，零内容损失
 * - 上方叠加暗色渐变遮罩，保证 LoadingOrb + ThinkingDisplay 文字可读
 */
export default function ThemeConceptBackground({ themeId }: ThemeConceptBackgroundProps) {
  const [loaded, setLoaded] = useState(false);
  const [error, setError] = useState(false);

  if (error || !themeId) return null;

  return (
    <div className="fixed inset-0 z-0 bg-black">
      <img
        src={`/assets/themes/${themeId}/concept.png`}
        alt=""
        className={`absolute inset-0 w-full h-full object-contain transition-opacity duration-700 ${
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
