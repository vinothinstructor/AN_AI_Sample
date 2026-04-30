import { LitElement, html, css } from 'lit';
import { customElement, property, state, query } from 'lit/decorators.js';
import { iconSend, iconSpinner } from '../utils/icons';

const MAX_CHARS = 2000;
const CHAR_WARN_THRESHOLD = 1800;

@customElement('ai-chat-input-bar')
export class AiChatInputBar extends LitElement {
  @property({ type: Boolean }) loading = false;
  @property({ type: String }) placeholder = 'Type your question...';
  @state() private _value = '';
  @query('textarea') private _textarea!: HTMLTextAreaElement;

  static styles = css`
    :host {
      display: flex;
      flex-direction: column;
      flex-shrink: 0;
      padding: 12px 16px;
      background: var(--ai-chat-bg);
      border-top: 1px solid var(--ai-chat-border);
      gap: 8px;
    }

    .row {
      display: flex;
      align-items: flex-end;
      gap: 8px;
    }

    .textarea-wrap {
      flex: 1;
      position: relative;
    }

    textarea {
      display: block;
      width: 100%;
      min-height: 40px;
      max-height: 100px;
      padding: 10px 14px;
      background: var(--ai-chat-surface);
      border: 1px solid var(--ai-chat-border);
      border-radius: 8px;
      color: var(--ai-chat-text);
      font-family: var(--ai-chat-font);
      font-size: 14px;
      line-height: 1.5;
      resize: none;
      overflow-y: auto;
      box-sizing: border-box;
      transition: border-color 0.15s;
    }

    textarea:focus {
      outline: none;
      border-color: var(--ai-chat-accent);
    }

    textarea::placeholder {
      color: var(--ai-chat-text-muted);
    }

    .send-btn {
      display: flex;
      align-items: center;
      justify-content: center;
      width: 40px;
      height: 40px;
      background: var(--ai-chat-accent);
      color: var(--ai-chat-accent-text);
      border: none;
      border-radius: 8px;
      cursor: pointer;
      transition: opacity 0.15s, background 0.15s;
      flex-shrink: 0;
      padding: 0;
    }

    .send-btn:disabled {
      opacity: 0.4;
      cursor: not-allowed;
    }

    .send-btn:hover:not(:disabled) {
      opacity: 0.9;
    }

    .send-btn:focus-visible {
      outline: 2px solid var(--ai-chat-accent);
      outline-offset: 2px;
    }

    .char-count {
      font-size: 11px;
      color: var(--ai-chat-text-muted);
      text-align: right;
    }

    .char-count.warn {
      color: var(--ai-chat-warning);
    }

    .char-count.error {
      color: var(--ai-chat-error);
    }

    .sr-only {
      position: absolute;
      width: 1px;
      height: 1px;
      padding: 0;
      margin: -1px;
      overflow: hidden;
      clip: rect(0, 0, 0, 0);
      white-space: nowrap;
      border: 0;
    }
  `;

  private _onInput(e: Event): void {
    const ta = e.target as HTMLTextAreaElement;
    this._value = ta.value;
    ta.style.height = 'auto';
    ta.style.height = Math.min(ta.scrollHeight, 100) + 'px';
  }

  private _onKeydown(e: KeyboardEvent): void {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      this._submit();
    }
  }

  private _submit(): void {
    const trimmed = this._value.trim();
    if (!trimmed || this.loading || trimmed.length > MAX_CHARS) return;
    this.dispatchEvent(
      new CustomEvent('submit', { detail: { prompt: trimmed }, bubbles: true, composed: true }),
    );
    this._value = '';
    if (this._textarea) {
      this._textarea.value = '';
      this._textarea.style.height = 'auto';
    }
  }

  render() {
    const len = this._value.length;
    const showCount = len >= CHAR_WARN_THRESHOLD;
    const countClass = len > MAX_CHARS ? 'error' : len >= CHAR_WARN_THRESHOLD ? 'warn' : '';
    const canSend = !this.loading && this._value.trim().length > 0 && len <= MAX_CHARS;

    return html`
      <label class="sr-only" for="ai-chat-input">Ask a question about your data</label>
      <div class="row">
        <div class="textarea-wrap">
          <textarea
            id="ai-chat-input"
            rows="1"
            .value=${this._value}
            placeholder=${this.placeholder}
            ?disabled=${this.loading}
            maxlength=${MAX_CHARS + 100}
            aria-label="Type your question"
            @input=${this._onInput}
            @keydown=${this._onKeydown}
          ></textarea>
        </div>
        <button
          class="send-btn"
          aria-label="Send message"
          ?disabled=${!canSend}
          @click=${this._submit}
        >
          ${this.loading ? iconSpinner() : iconSend()}
        </button>
      </div>
      ${showCount
        ? html`<div class="char-count ${countClass}" aria-live="polite">
            ${len}/${MAX_CHARS}
          </div>`
        : null}
    `;
  }
}

declare global {
  interface HTMLElementTagNameMap {
    'ai-chat-input-bar': AiChatInputBar;
  }
}
