import ComicShowcase from '../ComicShowcase/ComicShowcase';

interface ComicDisplayProps {
  comicUrl: string;
  slang: string;
  origin?: string;
  explanation?: string;
}

export default function ComicDisplay({ comicUrl, slang, origin, explanation }: ComicDisplayProps) {
  return (
    <ComicShowcase
      imageUrl={comicUrl}
      imageAlt={`Comic strip for "${slang}"`}
      slang={slang}
      origin={origin}
      explanation={explanation}
      labelTestId="comic-label"
      labelStyle={{ opacity: 1 }}
    />
  );
}
