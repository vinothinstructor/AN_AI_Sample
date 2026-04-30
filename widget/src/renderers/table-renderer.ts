import { LitElement, html, css } from 'lit';
import { customElement, property } from 'lit/decorators.js';
import { ExecutedColumn } from '../api/types';
import { formatCellValue } from '../utils/number-format';

const PAGE_SIZE = 100;
const TRUNCATE_LEN = 80;

@customElement('ai-table-renderer')
export class AiTableRenderer extends LitElement {
  @property({ attribute: false }) columns: ExecutedColumn[] = [];
  @property({ attribute: false }) rows: Record<string, unknown>[] = [];

  static styles = css`
    :host {
      display: block;
      width: 100%;
    }

    .wrapper {
      max-height: 400px;
      overflow-y: auto;
      border: 1px solid var(--ai-chat-border);
      border-radius: 6px;
    }

    table {
      width: 100%;
      border-collapse: collapse;
      font-size: 12px;
    }

    thead {
      position: sticky;
      top: 0;
      z-index: 1;
    }

    th {
      background: var(--ai-chat-surface);
      padding: 8px 12px;
      text-align: left;
      font-weight: 600;
      color: var(--ai-chat-text);
      border-bottom: 2px solid var(--ai-chat-border);
      white-space: nowrap;
    }

    td {
      padding: 7px 12px;
      color: var(--ai-chat-text);
      border-bottom: 1px solid var(--ai-chat-border);
      max-width: 240px;
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }

    tr:last-child td { border-bottom: none; }

    tr:hover td {
      background: var(--ai-chat-surface-hover);
    }

    .num { text-align: right; }

    .footer {
      padding: 6px 12px;
      font-size: 11px;
      color: var(--ai-chat-text-muted);
      border-top: 1px solid var(--ai-chat-border);
      background: var(--ai-chat-surface);
    }
  `;

  render() {
    const visibleRows = this.rows.slice(0, PAGE_SIZE);
    const truncated = this.rows.length > PAGE_SIZE;

    return html`
      <div class="wrapper" role="region" aria-label="Data table">
        <table>
          <thead>
            <tr>
              ${this.columns.map(
                (col) => html`<th scope="col">${col.name}</th>`,
              )}
            </tr>
          </thead>
          <tbody>
            ${visibleRows.map(
              (row) => html`
                <tr>
                  ${this.columns.map((col) => {
                    const raw = row[col.name];
                    const formatted = formatCellValue(raw, col.type);
                    const display = formatted.length > TRUNCATE_LEN
                      ? formatted.slice(0, TRUNCATE_LEN) + '…'
                      : formatted;
                    const isNum = col.type === 'number' || col.type === 'integer';
                    return html`<td
                      class=${isNum ? 'num' : ''}
                      title=${formatted !== display ? formatted : ''}
                    >${display}</td>`;
                  })}
                </tr>`,
            )}
          </tbody>
        </table>
        ${truncated
          ? html`<div class="footer" role="status">
              Showing ${PAGE_SIZE} of ${this.rows.length} rows
            </div>`
          : null}
      </div>
    `;
  }
}

declare global {
  interface HTMLElementTagNameMap {
    'ai-table-renderer': AiTableRenderer;
  }
}
