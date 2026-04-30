import { LitElement, html, css } from 'lit';
import { customElement, property } from 'lit/decorators.js';
import { Message } from '../../state/chat-state';
import { aiMessageBaseStyles } from './ai-message-base';
import { iconWarning, iconRetry } from '../../utils/icons';

type ErrorMsg = Extract<Message, { kind: 'ai-error' }>;

@customElement('ai-chat-error-message')
export class AiChatErrorMessage extends LitElement {
  @property({ type: Object }) message!: ErrorMsg;

  static styles = [
    aiMessageBaseStyles,
    css`
      .bubble {
        background: var(--ai-chat-error-bg);
        border: 1px solid var(--ai-chat-error);
        border-opacity: 0.4;
        border-radius: 12px 12px 12px 4px;
        padding: 14px 16px;
        font-size: 14px;
        line-height: 1.6;
      }

      .heading {
        display: flex;
        align-items: center;
        gap: 6px;
        font-weight: 600;
        font-size: 13px;
        color: var(--ai-chat-error);
        margin-bottom: 6px;
      }

      .message {
        color: var(--ai-chat-text);
        margin-bottom: 12px;
      }

      .actions {
        display: flex;
        justify-content: flex-end;
      }

      .retry-btn {
        display: flex;
        align-items: center;
        gap: 6px;
        padding: 6px 14px;
        background: var(--ai-chat-error);
        color: white;
        border: none;
        border-radius: 6px;
        font-size: 13px;
        font-family: var(--ai-chat-font);
        cursor: pointer;
        transition: opacity 0.15s;
      }

      .retry-btn:hover { opacity: 0.85; }

      .retry-btn:focus-visible {
        outline: 2px solid var(--ai-chat-error);
        outline-offset: 2px;
      }
    `,
  ];

  private _retry(): void {
    this.dispatchEvent(
      new CustomEvent('retry', {
        detail: { messageId: this.message.id },
        bubbles: true,
        composed: true,
      }),
    );
  }

  render() {
    return html`
      <div class="ai-row">
        <div class="label" aria-hidden="true">Analytics AI</div>
        <div class="content" role="article" aria-label="AI error response">
          <div class="bubble">
            <div class="heading">
              ${iconWarning()}
              <span>Something went wrong</span>
            </div>
            <p class="message">${this.message.error.message}</p>
            <div class="actions">
              <button class="retry-btn" @click=${this._retry} aria-label="Retry this question">
                ${iconRetry()} Try again
              </button>
            </div>
          </div>
        </div>
      </div>
    `;
  }
}

declare global {
  interface HTMLElementTagNameMap {
    'ai-chat-error-message': AiChatErrorMessage;
  }
}
