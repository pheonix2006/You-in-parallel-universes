import type { ReactNode } from 'react';

interface ComicShowcaseProps {
  imageUrl: string;
  imageAlt: string;
  slang: string;
  origin?: string;
  explanation?: string;
  className?: string;
  imageClassName?: string;
  labelTestId?: string;
  labelStyle?: React.CSSProperties;
  dots?: ReactNode;
  hint?: ReactNode;
}

export default function ComicShowcase({
  imageUrl,
  imageAlt,
  slang,
  origin,
  explanation,
  className = '',
  imageClassName = '',
  labelTestId,
  labelStyle,
  dots,
  hint,
}: ComicShowcaseProps) {
  return (
    <div className={`comic-showcase fixed inset-0 bg-black ${className}`}>
      <aside
        data-testid="comic-showcase-info"
        className="relative z-10 flex h-full min-w-0 flex-col justify-start gap-2 border-r border-white/10 bg-black px-9 py-20"
      >
        <div
          data-testid={labelTestId}
          className="flex min-w-0 flex-col gap-2 transition-opacity duration-[1500ms] ease-in-out"
          style={labelStyle}
        >
          <p
            className="text-[10px] tracking-[0.25em] font-display"
            style={{ color: 'rgba(255,183,77,0.3)' }}
          >
            PARALLEL UNIVERSES
          </p>
          <h2
            data-testid="comic-showcase-slang"
            className="text-2xl italic leading-tight font-accent"
            style={{ color: 'rgba(255,243,224,0.85)' }}
          >
            &ldquo;{slang}&rdquo;
          </h2>
          {origin && (
            <p
              className="text-xs tracking-wide"
              style={{ color: 'rgba(255,183,77,0.45)' }}
            >
              {origin}
            </p>
          )}
          {explanation && (
            <p
              data-testid="comic-showcase-explanation"
              className="text-base leading-relaxed"
              style={{ color: 'rgba(255,255,255,0.56)' }}
            >
              {explanation}
            </p>
          )}
          {dots}
        </div>
      </aside>

      <section
        data-testid="comic-showcase-art"
        className="relative flex h-full min-w-0 items-center justify-end overflow-hidden bg-black"
      >
        <img
          src={imageUrl}
          alt={imageAlt}
          className={`h-full max-h-full max-w-full object-contain object-right transition-opacity duration-[1500ms] ease-in-out ${imageClassName}`}
        />
      </section>

      {hint}
    </div>
  );
}
