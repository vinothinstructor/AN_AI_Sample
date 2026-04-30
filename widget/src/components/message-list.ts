import { LitElement, html, css } from 'lit';
import { customElement, property, state } from 'lit/decorators.js';
import { Message } from '../state/chat-state';
import { WidgetConfig } from '../config/types';
import './messages/user-message';
import './messages/ai-loading-message';
import './messages/ai-data-message';
import './messages/ai-text-message';
import './messages/ai-clarification-message';
import './messages/ai-error-message';

@customElement('ai-chat-message-list')
export class AiChatMessageList extends LitElement {
  @property({ attribute: false }) messages: Message[] = [];
  @property({ type: Boolean, attribute: 'explain-active' }) explainActive = false;
  @property({ type: Object }) config!: WidgetConfig;
  @state() private _atBottom = true;

  static styles = css`
    :host {
      display: flex;
      flex-direction: column;
      flex: 1;
      overflow: hidden;
    }

    .scroll-container {
      flex: 1;
      overflow-y: auto;
      padding: 16px;
      display: flex;
      flex-direction: column;
      gap: 16px;
      scroll-behavior: smooth;
    }

    .scroll-container::-webkit-scrollbar { width: 6px; }
    .scroll-container::-webkit-scrollbar-track { background: transparent; }
    .scroll-container::-webkit-scrollbar-thumb {
      background: var(--ai-chat-border);
      border-radius: 3px;
    }
  `;

  private get _container(): HTMLElement | null {
    return this.shadowRoot?.querySelector('.scroll-container') ?? null;
  }

  updated(changedProps: Map<string, unknown>): void {
    if (changedProps.has('messages') && this._atBottom) {
      this._scrollToBottom();
    }
  }

  private _scrollToBottom(): void {
    requestAnimationFrame(() => {
      const el = this._container;
      if (el) el.scrollTop = el.scrollHeight;
    });
  }

  private _onScroll(e: Event): void {
    const el = e.target as HTMLElement;
    const threshold = 40;
    this._atBottom = el.scrollHeight - el.scrollTop - el.clientHeight < threshold;
  }

  render() {
    const loadingMessages = this.config?.loadingMessages ?? [];

    return html`
      <div
        class="scroll-container"
        role="log"
        aria-label="Conversation"
        aria-live="polite"
        aria-relevant="additions"
        @scroll=${this._onScroll}
      >
        ${this.messages.map((msg) => this._renderMessage(msg, loadingMessages))}
      </div>
    `;
  }

  private _renderMessage(msg: Message, loadingMessages: string[]) {
    switch (msg.kind) {
      case 'user':
        return html`<ai-chat-user-message .message=${msg}></ai-chat-user-message>`;

      case 'loading':
        return html`<ai-chat-loading-message
          .message=${msg}
          .loadingMessages=${loadingMessages}
        ></ai-chat-loading-message>`;

      case 'ai-data':
        return html`<ai-chat-data-message
          .message=${msg}
          ?explain-active=${this.explainActive}
        ></ai-chat-data-message>`;

      case 'ai-text':
        return html`<ai-chat-text-message
          .message=${msg}
          ?explain-active=${this.explainActive}
        ></ai-chat-text-message>`;

      case 'ai-clarification':
        return html`<ai-chat-clarification-message .message=${msg}></ai-chat-clarification-message>`;

      case 'ai-error':
        return html`<ai-chat-error-message .message=${msg}></ai-chat-error-message>`;
    }
  }
}

declare global {
  interface HTMLElementTagNameMap {
    'ai-chat-message-list': AiChatMessageList;
  }
}
