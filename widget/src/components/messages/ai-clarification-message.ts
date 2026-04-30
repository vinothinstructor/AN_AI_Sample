import { LitElement, html, css } from 'lit';
import { customElement, property } from 'lit/decorators.js';
import { Message } from '../../state/chat-state';
import { aiMessageBaseStyles } from './ai-message-base';
import { iconLightbulb, iconWarning } from '../../utils/icons';

type ClarificationMsg = Extract<Message, { kind: 'ai-clarification' }>;

@customElement('ai-chat-clarification-message')
export class AiChatClarificationMessage extends LitElement {
  @property({ type: Object }) message!: ClarificationMsg;

  static styles = [
    aiMessageBaseStyles,
    css`
      .bubble {
        border-radius: 12px 12px 12px 4px;
        padding: 14px 16px;
        font-size: 14px;
        line-height: 1.6;
        color: var(--ai-chat-text);
      }

      /* clarification — needs more info */
      .bubble.clarification {
        background: var(--ai-chat-accent-bg);
        border: 1px solid var(--ai-chat-accent);
      }

      .bubble.clarification .heading {
        color: var(--ai-chat-accent);
      }

      /* out-of-scope — question not supported */
      .bubble.out-of-scope {
        background: var(--ai-chat-warning-bg);
        border: 1px solid var(--ai-chat-warning);
      }

      .bubble.out-of-scope .heading {
        color: var(--ai-chat-warning);
      }

      .heading {
        display: flex;
        align-items: center;
        gap: 6px;
        font-weight: 600;
        font-size: 13px;
        margin-bottom: 8px;
      }

      .body {
        color: var(--ai-chat-text);
        margin: 0;
      }
    `,
  ];

  render() {
    const { response } = this.message;
    const isOutOfScope = Boolean(response.summary);

    return html`
      <div class="ai-row">
        <div class="label" aria-hidden="true">Analytics AI</div>
        <div class="content" role="article" aria-label=${isOutOfScope ? 'Out of scope response' : 'AI clarification question'}>
          <div class="bubble ${isOutOfScope ? 'out-of-scope' : 'clarification'}">
            <div class="heading">
              ${isOutOfScope ? iconWarning() : iconLightbulb()}
              <span>${isOutOfScope ? response.summary : 'I need a bit more detail.'}</span>
            </div>
            <p class="body">${response.content}</p>
          </div>
        </div>
      </div>
    `;
  }
}

declare global {
  interface HTMLElementTagNameMap {
    'ai-chat-clarification-message': AiChatClarificationMessage;
  }
}
