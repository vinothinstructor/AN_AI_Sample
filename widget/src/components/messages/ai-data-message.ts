import { LitElement, html, css } from 'lit';
import { customElement, property } from 'lit/decorators.js';
import { Message } from '../../state/chat-state';
import { isTableChartSpec } from '../../api/types';
import { EXPLAIN_MODE_ENABLED } from '../../config/build-config';
import { aiMessageBaseStyles } from './ai-message-base';
import { iconInfo } from '../../utils/icons';
import '../../renderers/echarts-renderer';
import '../../renderers/table-renderer';

if (EXPLAIN_MODE_ENABLED) {
  void import(/* webpackMode: "eager" */ '../explain-pane');
}

type DataMsg = Extract<Message, { kind: 'ai-data' }>;

@customElement('ai-chat-data-message')
export class AiChatDataMessage extends LitElement {
  @property({ type: Object }) message!: DataMsg;
  @property({ type: Boolean, attribute: 'explain-active' }) explainActive = false;

  static styles = [
    aiMessageBaseStyles,
    css`
      .card {
        background: var(--ai-chat-surface);
        border: 1px solid var(--ai-chat-border);
        border-radius: 10px;
        overflow: hidden;
      }

      .card-body {
        padding: 12px;
      }

      .summary {
        margin-top: 12px;
        font-size: 13px;
        color: var(--ai-chat-text);
        line-height: 1.6;
      }

      .notes {
        margin-top: 8px;
        display: flex;
        flex-direction: column;
        gap: 4px;
      }

      .note {
        display: flex;
        align-items: flex-start;
        gap: 6px;
        font-size: 12px;
        color: var(--ai-chat-text-muted);
      }

      .note-icon {
        flex-shrink: 0;
        margin-top: 1px;
      }

      .truncated-badge {
        display: inline-block;
        margin-top: 6px;
        font-size: 11px;
        background: var(--ai-chat-warning-bg);
        color: var(--ai-chat-warning);
        padding: 2px 8px;
        border-radius: 4px;
      }
    `,
  ];

  render() {
    const { response } = this.message;
    const spec = response.chart_spec;
    const isTable = spec !== null && isTableChartSpec(spec);

    return html`
      <div class="ai-row">
        <div class="label" aria-hidden="true">Analytics AI</div>
        <div class="content" role="article" aria-label="AI response with data">
          <div class="card">
            <div class="card-body">
              ${spec !== null
                ? isTable
                  ? html`<ai-table-renderer
                      .columns=${isTableChartSpec(spec) ? spec.columns : []}
                      .rows=${isTableChartSpec(spec) ? spec.rows : []}
                    ></ai-table-renderer>`
                  : html`<ai-echarts-renderer .option=${spec}></ai-echarts-renderer>`
                : null}
            </div>
          </div>

          ${response.summary
            ? html`<p class="summary">${response.summary}</p>`
            : null}

          ${response.data?.truncated
            ? html`<span class="truncated-badge">Results truncated — showing partial data</span>`
            : null}

          ${response.notes.length > 0
            ? html`<div class="notes" aria-label="Notes">
                ${response.notes.map(
                  (note) => html`
                    <div class="note">
                      <span class="note-icon">${iconInfo()}</span>
                      <span>${note}</span>
                    </div>`,
                )}
              </div>`
            : null}

          ${EXPLAIN_MODE_ENABLED
            ? html`<ai-explain-inline
                .response=${response}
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
    'ai-chat-data-message': AiChatDataMessage;
  }
}
