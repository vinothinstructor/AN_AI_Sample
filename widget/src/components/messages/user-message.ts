import { LitElement, html, css } from 'lit';
import { customElement, property } from 'lit/decorators.js';
import { Message } from '../../state/chat-state';

type UserMsg = Extract<Message, { kind: 'user' }>;

@customElement('ai-chat-user-message')
export class AiChatUserMessage extends LitElement {
  @property({ type: Object }) message!: UserMsg;

  static styles = css`
    /*
     * The host IS the bubble container. Setting align-self: flex-end makes
     * the custom element shrink to its content width instead of stretching
     * to fill the parent flex column. This is the key to dynamic width.
     */
    :host {
      display: flex;
      flex-direction: column;
      align-items: flex-end;
      align-self: flex-end;
      max-width: 72%;
      padding-right: 10px; /* space so the tail isn't clipped */
      animation: fadeInUp 0.25s ease both;
    }

    @keyframes fadeInUp {
      from { opacity: 0; transform: translateY(10px); }
      to   { opacity: 1; transform: translateY(0); }
    }

    /* article is invisible to layout — keeps semantic role for a11y */
    article {
      display: contents;
    }

    .label {
      font-size: 11px;
      font-weight: 600;
      color: var(--ai-chat-text-muted);
      margin-bottom: 4px;
      text-transform: uppercase;
      letter-spacing: 0.04em;
    }

    .bubble {
      background: var(--ai-chat-user-bubble-bg);
      color: var(--ai-chat-user-bubble-text);
      padding: 10px 14px;
      border-radius: 16px 16px 0 16px;
      font-size: 14px;
      line-height: 1.5;
      word-break: break-word;
      white-space: pre-wrap;
      position: relative;
    }

    /* Speech bubble tail at bottom-right */
    .bubble::after {
      content: '';
      position: absolute;
      right: -8px;
      bottom: 0;
      width: 8px;
      height: 12px;
      background: var(--ai-chat-user-bubble-bg);
      clip-path: polygon(0 0, 0 100%, 100% 100%);
    }

    .timestamp {
      display: block;
      margin-top: 4px;
      font-size: 10px;
      color: var(--ai-chat-text-muted);
      text-align: right;
      opacity: 0.7;
    }
  `;

  render() {
    const time = this.message.sentAt.toLocaleTimeString(undefined, {
      hour: '2-digit',
      minute: '2-digit',
    });
    return html`
      <article role="article" aria-label="Your message">
        <div class="label">You</div>
        <div class="bubble">${this.message.prompt}</div>
        <span class="timestamp" aria-hidden="true">${time}</span>
      </article>
    `;
  }
}

declare global {
  interface HTMLElementTagNameMap {
    'ai-chat-user-message': AiChatUserMessage;
  }
}
