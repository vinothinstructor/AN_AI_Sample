import { LitElement, html, css } from 'lit';
import { customElement, property } from 'lit/decorators.js';
import { iconSparkle } from '../utils/icons';

@customElement('ai-chat-empty-state')
export class AiChatEmptyState extends LitElement {
  @property({ type: String, attribute: 'welcome-message' }) welcomeMessage = 'Hi! Ask me about your data.';
  @property({ attribute: false }) suggestions: string[] = [];

  static styles = css`
    :host {
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      padding: 40px 24px;
      flex: 1;
      min-height: 0;
      overflow: hidden;
      gap: 20px;
    }

    .icon-wrap {
      width: 52px;
      height: 52px;
      border-radius: 16px;
      background: var(--ai-chat-accent-bg);
      color: var(--ai-chat-accent);
      display: flex;
      align-items: center;
      justify-content: center;
    }

    .welcome {
      font-size: 16px;
      font-weight: 600;
      color: var(--ai-chat-text);
      text-align: center;
      line-height: 1.5;
      max-width: 320px;
    }

    .welcome-sub {
      font-size: 13px;
      color: var(--ai-chat-text-muted);
      text-align: center;
      margin-top: -12px;
      line-height: 1.5;
    }

    .suggestions-label {
      font-size: 11px;
      font-weight: 700;
      color: var(--ai-chat-text-muted);
      text-transform: uppercase;
      letter-spacing: 0.06em;
    }

    .chips {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      justify-content: center;
      max-width: 480px;
    }

    .chip {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 8px 14px;
      background: var(--ai-chat-surface);
      border: 1px solid var(--ai-chat-border);
      border-radius: 999px;
      color: var(--ai-chat-text);
      font-size: 13px;
      font-family: var(--ai-chat-font);
      cursor: pointer;
      transition: background 0.15s, border-color 0.15s, color 0.15s, transform 0.1s;
      animation: fadeInUp 0.3s ease both;
      text-align: left;
    }

    .chip:hover {
      background: var(--ai-chat-accent-bg);
      border-color: var(--ai-chat-accent);
      color: var(--ai-chat-accent);
      transform: translateY(-1px);
    }

    .chip:active {
      transform: translateY(0);
    }

    .chip:focus-visible {
      outline: 2px solid var(--ai-chat-accent);
      outline-offset: 2px;
    }

    .chip-arrow {
      opacity: 0.5;
      font-size: 12px;
      transition: opacity 0.15s, transform 0.15s;
    }

    .chip:hover .chip-arrow {
      opacity: 1;
      transform: translateX(2px);
    }

    @keyframes fadeInUp {
      from { opacity: 0; transform: translateY(8px); }
      to   { opacity: 1; transform: translateY(0); }
    }
  `;

  private _handleSuggestion(suggestion: string): void {
    this.dispatchEvent(
      new CustomEvent('suggestion-click', {
        detail: { suggestion },
        bubbles: true,
        composed: true,
      }),
    );
  }

  render() {
    return html`
      <div class="icon-wrap" aria-hidden="true">${iconSparkle()}</div>
      <p class="welcome">${this.welcomeMessage}</p>
      ${this.suggestions.length > 0
        ? html`
          <p class="suggestions-label">Try asking</p>
          <div class="chips" role="list">
            ${this.suggestions.map(
              (s, i) => html`
                <button
                  class="chip"
                  role="listitem"
                  style="animation-delay: ${i * 60}ms"
                  @click=${() => this._handleSuggestion(s)}
                >
                  ${s}
                  <span class="chip-arrow" aria-hidden="true">→</span>
                </button>`,
            )}
          </div>`
        : null}
    `;
  }
}

declare global {
  interface HTMLElementTagNameMap {
    'ai-chat-empty-state': AiChatEmptyState;
  }
}
