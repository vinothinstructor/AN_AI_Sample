import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { createCyclingTimer } from '../../../src/utils/time';

describe('createCyclingTimer', () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('calls onTick with index 0 immediately on start', () => {
    const ticks: number[] = [];
    const timer = createCyclingTimer(5, 1000, (i) => ticks.push(i));
    timer.start();
    expect(ticks).toEqual([0]);
  });

  it('advances through indices on each interval', () => {
    const ticks: number[] = [];
    const timer = createCyclingTimer(4, 1000, (i) => ticks.push(i));
    timer.start();
    vi.advanceTimersByTime(1000);
    vi.advanceTimersByTime(1000);
    vi.advanceTimersByTime(1000);
    expect(ticks).toEqual([0, 1, 2, 3]);
  });

  it('stops at the last index and does not loop', () => {
    const ticks: number[] = [];
    const timer = createCyclingTimer(3, 1000, (i) => ticks.push(i));
    timer.start();
    vi.advanceTimersByTime(10_000);
    expect(ticks).toEqual([0, 1, 2]);
  });

  it('stop() halts further ticks', () => {
    const ticks: number[] = [];
    const timer = createCyclingTimer(5, 1000, (i) => ticks.push(i));
    timer.start();
    vi.advanceTimersByTime(2000);
    timer.stop();
    vi.advanceTimersByTime(5000);
    expect(ticks).toEqual([0, 1, 2]);
  });

  it('getCurrentIndex returns the current index', () => {
    const timer = createCyclingTimer(5, 1000, () => {});
    timer.start();
    vi.advanceTimersByTime(2000);
    expect(timer.getCurrentIndex()).toBe(2);
  });

  it('double start() does not duplicate ticks', () => {
    const ticks: number[] = [];
    const timer = createCyclingTimer(3, 1000, (i) => ticks.push(i));
    timer.start();
    timer.start();
    vi.advanceTimersByTime(1000);
    expect(ticks).toEqual([0, 1]);
  });

  it('holds at last message when all ticks fired', () => {
    const ticks: number[] = [];
    const timer = createCyclingTimer(2, 500, (i) => ticks.push(i));
    timer.start();
    vi.advanceTimersByTime(5000);
    expect(timer.getCurrentIndex()).toBe(1);
    expect(ticks[ticks.length - 1]).toBe(1);
  });
});
