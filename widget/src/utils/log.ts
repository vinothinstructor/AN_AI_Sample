const isProd = process.env.NODE_ENV === 'production' && process.env.WIDGET_EXPLAIN_MODE !== 'true';

export const log = {
  debug: isProd ? () => undefined : (...args: unknown[]) => console.debug('[ai-chat]', ...args),
  warn: isProd ? () => undefined : (...args: unknown[]) => console.warn('[ai-chat]', ...args),
  error: (...args: unknown[]) => {
    if (!isProd) {
      console.error('[ai-chat]', ...args);
    }
  },
};
