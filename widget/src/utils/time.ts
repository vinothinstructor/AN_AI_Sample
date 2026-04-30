export interface CyclingTimer {
  start(): void;
  stop(): void;
  getCurrentIndex(): number;
}

export function createCyclingTimer(
  count: number,
  intervalMs: number,
  onTick: (index: number) => void,
): CyclingTimer {
  let index = 0;
  let timerId: ReturnType<typeof setInterval> | null = null;

  return {
    start() {
      if (timerId !== null) return;
      onTick(index);
      timerId = setInterval(() => {
        if (index < count - 1) {
          index += 1;
          onTick(index);
        }
      }, intervalMs);
    },
    stop() {
      if (timerId !== null) {
        clearInterval(timerId);
        timerId = null;
      }
    },
    getCurrentIndex() {
      return index;
    },
  };
}
