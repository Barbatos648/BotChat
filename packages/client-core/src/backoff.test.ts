import { describe, expect, it } from 'vitest';

import { computeBackoff } from './backoff';

describe('computeBackoff', () => {
  it('returns base delay for first attempt without jitter', () => {
    expect(computeBackoff(0, { baseMs: 1000, jitter: 0 })).toBe(1000);
  });

  it('grows exponentially', () => {
    const attempt0 = computeBackoff(0, { baseMs: 1000, jitter: 0 });
    const attempt1 = computeBackoff(1, { baseMs: 1000, jitter: 0 });
    const attempt2 = computeBackoff(2, { baseMs: 1000, jitter: 0 });
    expect(attempt0).toBe(1000);
    expect(attempt1).toBe(2000);
    expect(attempt2).toBe(4000);
  });

  it('caps at maxMs', () => {
    expect(computeBackoff(30, { baseMs: 1000, maxMs: 30_000, jitter: 0 })).toBe(30_000);
  });

  it('applies jitter within bounds', () => {
    expect(computeBackoff(2, { baseMs: 1000, jitter: 0.3, random: () => 0 })).toBe(2800);
    expect(computeBackoff(2, { baseMs: 1000, jitter: 0.3, random: () => 1 })).toBe(5200);
  });

  it('never returns negative value for invalid attempts', () => {
    expect(computeBackoff(-5, { baseMs: 1000, jitter: 0 })).toBe(1000);
  });
});
