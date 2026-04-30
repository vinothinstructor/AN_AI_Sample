import { css } from 'lit';
import { animations } from './animations';

export const themeLight = css`
  :host {
    --ai-chat-bg: #ffffff;
    --ai-chat-surface: #f8f9fa;
    --ai-chat-surface-hover: #f0f1f3;
    --ai-chat-text: #1a1a2e;
    --ai-chat-text-muted: #6b7280;
    --ai-chat-accent: #2563eb;
    --ai-chat-accent-text: #ffffff;
    --ai-chat-accent-bg: #eff6ff;
    --ai-chat-border: #e5e7eb;
    --ai-chat-error: #dc2626;
    --ai-chat-error-bg: #fef2f2;
    --ai-chat-warning: #d97706;
    --ai-chat-warning-bg: #fffbeb;
    --ai-chat-success: #16a34a;
    --ai-chat-font: system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
    --ai-chat-font-mono: 'SF Mono', 'Fira Code', 'Cascadia Code', Consolas, monospace;
    --ai-chat-border-radius: 12px;
    --ai-chat-spacing: 16px;
    --ai-chart-height: 360px;
    --ai-chat-max-height: 700px;
    --ai-chat-skeleton-bg: #e5e7eb;
    --ai-chat-skeleton-shimmer: linear-gradient(90deg, #e5e7eb 25%, #f3f4f6 50%, #e5e7eb 75%);
    --ai-chat-user-bubble-bg: #2563eb;
    --ai-chat-user-bubble-text: #ffffff;
  }
`;

export const themeDark = css`
  :host([theme="dark"]), :host-context([data-theme="dark"]) {
    --ai-chat-bg: #0f172a;
    --ai-chat-surface: #1e293b;
    --ai-chat-surface-hover: #293548;
    --ai-chat-text: #f1f5f9;
    --ai-chat-text-muted: #94a3b8;
    --ai-chat-accent: #3b82f6;
    --ai-chat-accent-text: #ffffff;
    --ai-chat-accent-bg: #1e3a5f;
    --ai-chat-border: #334155;
    --ai-chat-error: #f87171;
    --ai-chat-error-bg: #450a0a;
    --ai-chat-warning: #fbbf24;
    --ai-chat-warning-bg: #431407;
    --ai-chat-success: #4ade80;
    --ai-chat-skeleton-bg: #334155;
    --ai-chat-skeleton-shimmer: linear-gradient(90deg, #334155 25%, #475569 50%, #334155 75%);
    --ai-chat-user-bubble-bg: #3b82f6;
    --ai-chat-user-bubble-text: #ffffff;
  }
`;

export const themeAuto = css`
  @media (prefers-color-scheme: dark) {
    :host([theme="auto"]), :host(:not([theme])) {
      --ai-chat-bg: #0f172a;
      --ai-chat-surface: #1e293b;
      --ai-chat-surface-hover: #293548;
      --ai-chat-text: #f1f5f9;
      --ai-chat-text-muted: #94a3b8;
      --ai-chat-accent: #3b82f6;
      --ai-chat-accent-text: #ffffff;
      --ai-chat-accent-bg: #1e3a5f;
      --ai-chat-border: #334155;
      --ai-chat-error: #f87171;
      --ai-chat-error-bg: #450a0a;
      --ai-chat-warning: #fbbf24;
      --ai-chat-warning-bg: #431407;
      --ai-chat-success: #4ade80;
      --ai-chat-skeleton-bg: #334155;
      --ai-chat-skeleton-shimmer: linear-gradient(90deg, #334155 25%, #475569 50%, #334155 75%);
      --ai-chat-user-bubble-bg: #3b82f6;
      --ai-chat-user-bubble-text: #ffffff;
    }
  }
`;

export const baseStyles = css`
  *, *::before, *::after {
    box-sizing: border-box;
  }

  :host {
    display: flex;
    flex-direction: column;
    font-family: var(--ai-chat-font);
    font-size: 14px;
    line-height: 1.5;
    color: var(--ai-chat-text);
    background: var(--ai-chat-bg);
    border-radius: var(--ai-chat-border-radius);
    overflow: hidden;
    max-height: var(--ai-chat-max-height, none);
  }

  button {
    cursor: pointer;
    font-family: inherit;
    font-size: inherit;
  }

  button:focus-visible {
    outline: 2px solid var(--ai-chat-accent);
    outline-offset: 2px;
  }
`;

export const sharedStyles = css`
  ${animations}
  ${themeLight}
  ${themeDark}
  ${themeAuto}
  ${baseStyles}
`;
