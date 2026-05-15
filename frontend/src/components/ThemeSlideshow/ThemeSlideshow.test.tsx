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
    role: 'World Overview',
    text: 'Rain falls on the neon city, light and shadow never sleep',
    image_hint: 'Overlooking a futuristic metropolis',
    image_prompt: 'Overlooking a futuristic metropolis. Neon...',
    approved: true,
  },
  {
    index: 2,
    role: 'Iconic Scene',
    text: 'At the end of a deep alley, a window that never goes dark',
    image_hint: 'A narrow deep city alley',
    image_prompt: 'Narrow alley...',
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

    expect(screen.getByText('Rain falls on the neon city, light and shadow never sleep')).toBeInTheDocument();
    expect(screen.getByText('World Overview')).toBeInTheDocument();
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

    // No approved slides → fallback
    expect(screen.getByTestId('orb-ring')).toBeInTheDocument();
  });
});
