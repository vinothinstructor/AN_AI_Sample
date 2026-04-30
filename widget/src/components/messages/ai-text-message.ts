import { LitElement, html, css } from 'lit';
import { customElement, property } from 'lit/decorators.js';
import { Message } from '../../state/chat-state';
import { EXPLAIN_MODE_ENABLED } from '../../config/build-config';
import { aiMessageBaseStyles } from './ai-message-base';

if (EXPLAIN_MODE_ENABLED) {
  void import(/* webpackMode: "eager" */ '../explain-pane');
}

type TextMsg = Extract<Message, { kind: 'ai-text' }>;

@customElement('ai-chat-text-message')
export class AiChatTextMessage extends LitElement {
  @property({ type: Object }) message!: TextMsg;
  @property({ type: Boolean, attribute: 'explain-active' }) explainActive = false;

  static styles = [
    aiMessageBaseStyles,
    css`
      .bubble {
        background: var(--ai-chat-surface);
        border: 1px solid var(--ai-chat-border);
        border-radius: 12px 12px 12px 4px;
        padding: 12px 14px;
        font-size: 14px;
        line-height: 1.6;
        color: var(--ai-chat-text);
      }
    `,
  ];

  render() {
    return html`
      <div class="ai-row">
        <div class="label" aria-hidden="true">Analytics AI</div>
        <div class="content" role="article" aria-label="AI text response">
          <div class="bubble">${this.message.response.content}</div>
          ${EXPLAIN_MODE_ENABLED
            ? html`<ai-explain-inline
                .response=${this.message.response}
                ?explain-active=${this.explainActive}
              ></ai-explain-inline>`
            : null}
        </div>
      </div>
    `;
  }
}

declare global {
  interface HTMLElementTagNameMap {
    'ai-chat-text-message': AiChatTextMessage;
  }
}
