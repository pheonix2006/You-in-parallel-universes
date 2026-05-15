import { describe, it, expect } from 'vitest';
import { detectGesture } from '../gestureAlgo';
import type { NormalizedLandmark } from '../gestureAlgo';

// Helper: create a default "all fingers curled" hand
function makeHand(overrides: Partial<Record<number, { x: number; y: number; z: number }>> = {}): NormalizedLandmark[] {
  const hand: NormalizedLandmark[] = Array.from({ length: 21 }, (_, i) => ({
    x: 0.5,
    y: 0.5,
    z: 0,
  }));
  // Default: thumb tip close to index MCP (not extended)
  // thumbExtended = dist(TIP, INDEX_MCP) > dist(IP, INDEX_MCP)
  // So TIP must be closer to INDEX_MCP than IP is
  hand[4] = { x: 0.40, y: 0.5, z: 0 };   // THUMB_TIP (closer to INDEX_MCP)
  hand[3] = { x: 0.35, y: 0.5, z: 0 };   // THUMB_IP (farther from INDEX_MCP)
  hand[5] = { x: 0.42, y: 0.5, z: 0 };   // INDEX_MCP
  // Index finger curled (tip below PIP)
  hand[8] = { x: 0.5, y: 0.55, z: 0 };   // INDEX_TIP
  hand[6] = { x: 0.5, y: 0.45, z: 0 };   // INDEX_PIP
  // Middle finger curled
  hand[12] = { x: 0.55, y: 0.55, z: 0 }; // MIDDLE_TIP
  hand[10] = { x: 0.55, y: 0.45, z: 0 }; // MIDDLE_PIP
  // Ring finger curled
  hand[16] = { x: 0.6, y: 0.55, z: 0 };  // RING_TIP
  hand[14] = { x: 0.6, y: 0.45, z: 0 };  // RING_PIP
  // Pinky curled
  hand[20] = { x: 0.65, y: 0.55, z: 0 }; // PINKY_TIP
  hand[18] = { x: 0.65, y: 0.45, z: 0 }; // PINKY_PIP

  // Apply overrides
  for (const [idx, val] of Object.entries(overrides)) {
    hand[Number(idx)] = val as NormalizedLandmark;
  }
  return hand;
}

describe('detectGesture — peace sign', () => {
  it('should detect peace when index + middle extended and others curled', () => {
    const hand = makeHand({
      8: { x: 0.5, y: 0.3, z: 0 },   // INDEX_TIP extended (above PIP at y=0.45)
      12: { x: 0.55, y: 0.3, z: 0 },  // MIDDLE_TIP extended (above PIP at y=0.45)
    });
    const result = detectGesture(hand);
    expect(result.gesture).toBe('peace');
  });

  it('should not detect peace when ring finger is also extended (3 fingers)', () => {
    const hand = makeHand({
      8: { x: 0.5, y: 0.3, z: 0 },
      12: { x: 0.55, y: 0.3, z: 0 },
      16: { x: 0.6, y: 0.3, z: 0 },   // RING_TIP also extended
    });
    const result = detectGesture(hand);
    expect(result.gesture).not.toBe('peace');
  });

  it('should return open_palm (not peace) when all 5 fingers extended', () => {
    const hand = makeHand({
      4: { x: 0.2, y: 0.5, z: 0 },    // THUMB_TIP far from INDEX_MCP → extended (dist=0.22 > 0.07)
      3: { x: 0.25, y: 0.5, z: 0 },   // THUMB_IP still farther but tip is even farther
      8: { x: 0.5, y: 0.3, z: 0 },
      12: { x: 0.55, y: 0.3, z: 0 },
      16: { x: 0.6, y: 0.3, z: 0 },
      20: { x: 0.65, y: 0.3, z: 0 },   // All fingers extended → open_palm wins
    });
    const result = detectGesture(hand);
    expect(result.gesture).toBe('open_palm');
  });
});
