import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, act } from '@testing-library/react';
import ThemeSlideshow from './ThemeSlideshow';

// Mock fetch
const mockFetch = vi.fn();
global.fetch = mockFetch;

// Mock slide data
const mockSlides = [
  {
    index: 1,
    role: '世界概览',
    text: '雨落霓虹城，光影永不眠',
    image_hint: '俯瞰未来都市',
    image_prompt: '俯瞰未来都市。霓虹...',
    approved: true,
  },
  {
    index: 2,
    role: '标志性场景',
    text: '深巷尽头，一扇永不熄灭的窗',
    image_hint: '狭窄幽深的城市巷道',
    image_prompt: '狭窄巷道...',
    approved: true,
  },
];

describe('ThemeSlideshow', () => {
  beforeEach(() => {
    mockFetch.mockReset();
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('renders fallback LoadingOrb when no slides available', async () => {
    mockFetch.mockResolvedValue({ ok: false });
    render(<ThemeSlideshow themeId="test" />);

    await act(async () => {
      await vi.runAllTimersAsync();
    });

    expect(screen.getByTestId('orb-ring')).toBeInTheDocument();
  });

  it('renders slides with text when data loads', async () => {
    mockFetch.mockImplementation((url: string) => {
      if (url.includes('slide_1.json')) {
        return Promise.resolve({
          ok: true,
          json: () => Promise.resolve(mockSlides[0]),
        });
      }
      if (url.includes('slide_2.json')) {
        return Promise.resolve({
          ok: true,
          json: () => Promise.resolve(mockSlides[1]),
        });
      }
      return Promise.resolve({ ok: false });
    });

    render(<ThemeSlideshow themeId="cyberpunk" />);

    await act(async () => {
      await vi.runAllTimersAsync();
    });

    expect(screen.getByText('雨落霓虹城，光影永不眠')).toBeInTheDocument();
    expect(screen.getByText('世界概览')).toBeInTheDocument();
  });

  it('skips unapproved slides', async () => {
    const unapproved = { ...mockSlides[0], approved: false };
    mockFetch.mockImplementation((url: string) => {
      if (url.includes('slide_1.json')) {
        return Promise.resolve({
          ok: true,
          json: () => Promise.resolve(unapproved),
        });
      }
      return Promise.resolve({ ok: false });
    });

    render(<ThemeSlideshow themeId="test" />);

    await act(async () => {
      await vi.runAllTimersAsync();
    });

    // 无 approved slides → fallback
    expect(screen.getByTestId('orb-ring')).toBeInTheDocument();
  });
});
