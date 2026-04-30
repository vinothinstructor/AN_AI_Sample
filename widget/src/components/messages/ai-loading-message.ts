import { LitElement, html, css } from 'lit';
import { customElement, property } from 'lit/decorators.js';
import { Message } from '../../state/chat-state';
import { aiMessageBaseStyles } from './ai-message-base';

type LoadingMsg = Extract<Message, { kind: 'loading' }>;

@customElement('ai-chat-loading-message')
export class AiChatLoadingMessage extends LitElement {
  @property({ type: Object }) message!: LoadingMsg;
  @property({ attribute: false }) loadingMessages: string[] = [];

  static styles = [
    aiMessageBaseStyles,
    css`
      .header-row {
        display: flex;
        align-items: center;
        gap: 8px;
      }

      .divider {
        width: 1px;
        height: 12px;
        background: var(--ai-chat-border);
        flex-shrink: 0;
      }

      .dots {
        display: flex;
        gap: 4px;
        align-items: center;
      }

      .dot {
        width: 6px;
        height: 6px;
        border-radius: 50%;
        background: var(--ai-chat-accent);
        animation: pulseDot 1.4s ease-in-out infinite both;
      }

      .dot:nth-child(2) { animation-delay: 0.2s; }
      .dot:nth-child(3) { animation-delay: 0.4s; }

      @keyframes pulseDot {
        0%, 100% { transform: scale(1); opacity: 0.4; }
        50% { transform: scale(1.3); opacity: 1; }
      }

      .status-text {
        font-size: 12px;
        color: var(--ai-chat-text-muted);
        font-style: italic;
        animation: fadeIn 0.25s ease;
      }

      @keyframes fadeIn {
        from { opacity: 0; }
        to { opacity: 1; }
      }

      .skeleton {
        border-radius: 8px;
        overflow: hidden;
        background: var(--ai-chat-skeleton-bg);
        height: 200px;
        position: relative;
      }

      .skeleton::after {
        content: '';
        position: absolute;
        inset: 0;
        background: var(--ai-chat-skeleton-shimmer);
        background-size: 200% 100%;
        animation: shimmer 2s linear infinite;
      }

      @keyframes shimmer {
        0% { background-position: -200% 0; }
        100% { background-position: 200% 0; }
      }

      .skeleton-inner {
        position: absolute;
        inset: 16px;
        display: flex;
        flex-direction: column;
        gap: 12px;
        z-index: 1;
      }

      .skeleton-line {
        height: 12px;
        background: rgba(255,255,255,0.3);
        border-radius: 6px;
      }

      .skeleton-line.short { width: 40%; }
      .skeleton-line.medium { width: 70%; }
    `,
  ];

  render() {
    const msgs = this.loadingMessages;
    const idx = this.message.messageIndex;
    const statusText = msgs[Math.min(idx, msgs.length - 1)] ?? 'Loading...';

    return html`
      <div class="ai-row">
        <div class="header-row">
          <span class="label" aria-hidden="true">Analytics AI</span>
          <span class="divider" aria-hidden="true"></span>
          <div class="dots" aria-hidden="true">
            <span class="dot"></span>
            <span class="dot"></span>
            <span class="dot"></span>
          </div>
          <span class="status-text" aria-live="polite">${statusText}</span>
        </div>
        <div class="content" role="article" aria-label="AI is thinking" aria-busy="true">
          <div class="skeleton" aria-hidden="true">
            <div class="skeleton-inner">
              <div class="skeleton-line short"></div>
              <div class="skeleton-line medium"></div>
              <div class="skeleton-line"></div>
              <div class="skeleton-line short"></div>
            </div>
          </div>
        </div>
      </div>
    `;
  }
}

declare global {
  interface HTMLElementTagNameMap {
    'ai-chat-loading-message': AiChatLoadingMessage;
  }
}
