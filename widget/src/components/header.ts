import { LitElement, html, css } from 'lit';
import { customElement, property } from 'lit/decorators.js';
import { EXPLAIN_MODE_ENABLED } from '../config/build-config';
import { iconChat, iconClose, iconSettings } from '../utils/icons';

@customElement('ai-chat-header')
export class AiChatHeader extends LitElement {
  @property({ type: Boolean }) dismissible = false;
  @property({ type: Boolean, attribute: 'explain-active' }) explainActive = false;

  static styles = css`
    :host {
      display: flex;
      align-items: center;
      padding: 12px 16px;
      background: var(--ai-chat-surface);
      border-bottom: 1px solid var(--ai-chat-border);
      gap: 8px;
      min-height: 52px;
      transition: background 0.2s ease;
    }

    :host([explain-active]) {
      background: var(--ai-chat-accent-bg);
    }

    .title-area {
      display: flex;
      align-items: center;
      gap: 8px;
      flex: 1;
      min-width: 0;
      color: var(--ai-chat-text);
    }

    .title-icon {
      color: var(--ai-chat-accent);
      flex-shrink: 0;
      display: flex;
      align-items: center;
    }

    .title-text {
      display: flex;
      flex-direction: column;
      min-width: 0;
    }

    .title {
      font-weight: 700;
      font-size: 14px;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
      color: var(--ai-chat-text);
    }

    .subtitle {
      font-size: 11px;
      color: var(--ai-chat-text-muted);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }

    .actions {
      display: flex;
      align-items: center;
      gap: 8px;
      flex-shrink: 0;
    }

    .explain-toggle {
      display: flex;
      align-items: center;
      gap: 6px;
      font-size: 12px;
      color: var(--ai-chat-text-muted);
    }

    .explain-toggle-label {
      display: flex;
      align-items: center;
      gap: 6px;
      cursor: pointer;
      user-select: none;
    }

    .explain-toggle-label:hover {
      color: var(--ai-chat-accent);
    }

    .switch {
      position: relative;
      width: 32px;
      height: 18px;
    }

    .switch input {
      opacity: 0;
      width: 0;
      height: 0;
      position: absolute;
    }

    .slider {
      position: absolute;
      inset: 0;
      background: var(--ai-chat-border);
      border-radius: 9px;
      transition: background 0.2s;
      cursor: pointer;
    }

    .slider::before {
      content: '';
      position: absolute;
      width: 12px;
      height: 12px;
      left: 3px;
      top: 3px;
      background: white;
      border-radius: 50%;
      transition: transform 0.2s;
    }

    input:checked + .slider {
      background: var(--ai-chat-accent);
    }

    input:checked + .slider::before {
      transform: translateX(14px);
    }

    input:focus-visible + .slider {
      outline: 2px solid var(--ai-chat-accent);
      outline-offset: 2px;
    }

    .icon-btn {
      display: flex;
      align-items: center;
      justify-content: center;
      width: 28px;
      height: 28px;
      background: none;
      border: none;
      border-radius: 6px;
      color: var(--ai-chat-text-muted);
      cursor: pointer;
      transition: background 0.15s, color 0.15s;
      padding: 0;
    }

    .icon-btn:hover {
      background: var(--ai-chat-surface-hover);
      color: var(--ai-chat-text);
    }

    .icon-btn:focus-visible {
      outline: 2px solid var(--ai-chat-accent);
      outline-offset: 2px;
    }
  `;

  private _onExplainToggle(e: Event): void {
    const checked = (e.target as HTMLInputElement).checked;
    this.dispatchEvent(
      new CustomEvent('explain-toggle', { detail: { active: checked }, bubbles: true, composed: true }),
    );
  }

  private _onClose(): void {
    this.dispatchEvent(new CustomEvent('close', { bubbles: true, composed: true }));
  }

  render() {
    return html`
      <div class="title-area">
        <span class="title-icon" aria-hidden="true">${iconChat()}</span>
        <div class="title-text">
          <span class="title">Analytics AI</span>
          <span class="subtitle">Ask me anything about your data</span>
        </div>
      </div>
      <div class="actions">
        ${EXPLAIN_MODE_ENABLED
          ? html`
            <div class="explain-toggle">
              <label class="explain-toggle-label">
                ${iconSettings()}
                <span>Explain</span>
                <span class="switch">
                  <input
                    type="checkbox"
                    role="switch"
                    aria-label="Toggle explain mode"
                    .checked=${this.explainActive}
                    @change=${this._onExplainToggle}
                  />
                  <span class="slider"></span>
                </span>
              </label>
            </div>`
          : null}
        ${this.dismissible
          ? html`
            <button class="icon-btn" aria-label="Close widget" @click=${this._onClose}>
              ${iconClose()}
            </button>`
          : null}
      </div>
    `;
  }
}

declare global {
  interface HTMLElementTagNameMap {
    'ai-chat-header': AiChatHeader;
  }
}
