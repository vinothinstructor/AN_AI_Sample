import { LitElement, html, css } from 'lit';
import { customElement, property, state } from 'lit/decorators.js';
import { AskResponse } from '../api/types';
import { iconChevronRight, iconChevronDown, iconCopy } from '../utils/icons';
import { copyToClipboard } from '../utils/copy';
import { formatNumber } from '../utils/number-format';

@customElement('ai-explain-inline')
export class AiExplainInline extends LitElement {
  @property({ type: Object }) response!: AskResponse;
  @property({ type: Boolean, attribute: 'explain-active' }) explainActive = false;

  @state() private _open = false;
  @state() private _copiedSql = false;
  @state() private _copiedJson = false;

  static styles = css`
    :host { display: block; margin-top: 10px; }

    .toggle-btn {
      display: flex;
      width: 100%;
      align-items: center;
      justify-content: space-between;
      background: none;
      border: 1px solid var(--ai-chat-border);
      border-radius: 6px;
      padding: 7px 12px;
      font-size: 12px;
      font-weight: 500;
      color: var(--ai-chat-text-muted);
      font-family: var(--ai-chat-font);
      cursor: pointer;
      transition: background 0.15s, color 0.15s, border-color 0.15s;
      box-sizing: border-box;
    }

    .toggle-btn:hover {
      background: var(--ai-chat-accent-bg);
      color: var(--ai-chat-accent);
      border-color: var(--ai-chat-accent);
    }

    .toggle-btn:focus-visible {
      outline: 2px solid var(--ai-chat-accent);
      outline-offset: 2px;
    }

    .panel {
      margin-top: 8px;
      border: 1px solid var(--ai-chat-border);
      border-radius: 8px;
      overflow: hidden;
      animation: fadeInUp 0.2s ease both;
    }

    @keyframes fadeInUp {
      from { opacity: 0; transform: translateY(6px); }
      to   { opacity: 1; transform: translateY(0); }
    }

    .panel-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 7px 12px;
      background: var(--ai-chat-accent-bg);
      border-bottom: 1px solid var(--ai-chat-border);
    }

    .panel-title {
      font-size: 10px;
      font-weight: 700;
      color: var(--ai-chat-accent);
      text-transform: uppercase;
      letter-spacing: 0.07em;
    }

    .copy-json-btn {
      display: inline-flex;
      align-items: center;
      gap: 4px;
      background: none;
      border: 1px solid var(--ai-chat-accent);
      border-radius: 4px;
      color: var(--ai-chat-accent);
      font-size: 11px;
      font-family: var(--ai-chat-font);
      cursor: pointer;
      padding: 2px 8px;
      transition: opacity 0.15s;
    }

    .copy-json-btn:hover { opacity: 0.75; }

    .panel-body {
      padding: 12px;
      display: flex;
      flex-direction: column;
      gap: 14px;
      background: var(--ai-chat-surface);
    }

    .section-title {
      font-size: 10px;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      color: var(--ai-chat-text-muted);
      margin-bottom: 6px;
    }

    /* SQL block */
    .sql-block {
      position: relative;
      background: var(--ai-chat-bg);
      border: 1px solid var(--ai-chat-border);
      border-radius: 6px;
      overflow: hidden;
    }

    .sql-pre {
      margin: 0;
      padding: 10px 12px;
      padding-right: 72px;
      overflow-x: auto;
      font-family: var(--ai-chat-font-mono);
      font-size: 11px;
      line-height: 1.7;
      color: var(--ai-chat-text);
      white-space: pre;
    }

    .copy-sql-btn {
      position: absolute;
      top: 6px;
      right: 6px;
      display: inline-flex;
      align-items: center;
      gap: 3px;
      padding: 3px 8px;
      background: var(--ai-chat-surface);
      border: 1px solid var(--ai-chat-border);
      border-radius: 4px;
      font-size: 11px;
      font-family: var(--ai-chat-font);
      color: var(--ai-chat-text-muted);
      cursor: pointer;
      transition: background 0.15s;
    }

    .copy-sql-btn:hover { background: var(--ai-chat-surface-hover); }

    /* Timings */
    .timings-table {
      width: 100%;
      border-collapse: collapse;
    }

    .timing-row td { padding: 3px 0; vertical-align: middle; }

    .timing-label {
      color: var(--ai-chat-text-muted);
      white-space: nowrap;
      padding-right: 8px;
      font-size: 11px;
      min-width: 90px;
    }

    .timing-bar-cell { width: 100%; }

    .timing-bar-bg {
      background: var(--ai-chat-border);
      border-radius: 2px;
      height: 5px;
      overflow: hidden;
    }

    .timing-bar-fill {
      height: 100%;
      background: var(--ai-chat-accent);
      border-radius: 2px;
      min-width: 2px;
    }

    .timing-ms {
      text-align: right;
      white-space: nowrap;
      padding-left: 8px;
      font-variant-numeric: tabular-nums;
      color: var(--ai-chat-text);
      font-size: 11px;
    }

    .timing-divider {
      border: none;
      border-top: 1px solid var(--ai-chat-border);
      margin: 3px 0;
    }

    .timing-total td { font-weight: 600; color: var(--ai-chat-text); }

    /* Metadata chips */
    .meta-row {
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
    }

    .meta-chip {
      background: var(--ai-chat-bg);
      border: 1px solid var(--ai-chat-border);
      border-radius: 4px;
      padding: 2px 8px;
      font-size: 11px;
      color: var(--ai-chat-text-muted);
      font-family: var(--ai-chat-font-mono);
    }
  `;

  protected updated(changedProps: Map<string, unknown>): void {
    if (changedProps.has('explainActive') && !this.explainActive) {
      this._open = false;
    }
  }

  private async _copySql(): Promise<void> {
    const ok = await copyToClipboard(this.response.sql ?? '');
    if (ok) {
      this._copiedSql = true;
      setTimeout(() => { this._copiedSql = false; }, 2000);
    }
  }

  private async _copyJson(): Promise<void> {
    const ok = await copyToClipboard(JSON.stringify(this.response, null, 2));
    if (ok) {
      this._copiedJson = true;
      setTimeout(() => { this._copiedJson = false; }, 2000);
    }
  }

  private _renderTimings() {
    const t = this.response.timings;
    if (!t) return null;

    const total = t.total_ms;
    const rows = [
      { label: 'Retrieval',   ms: t.retrieval_ms },
      { label: 'LLM → SQL',   ms: t.llm_sql_ms },
      { label: 'SQL execute', ms: t.sql_execution_ms },
      { label: 'LLM → Chart', ms: t.llm_chart_ms },
      { label: 'Chart build', ms: t.chart_build_ms },
    ].filter((r): r is { label: string; ms: number } => r.ms !== null);

    return html`
      <div>
        <div class="section-title">Pipeline timings</div>
        <table class="timings-table" aria-label="Pipeline timings">
          <tbody>
            ${rows.map(({ label, ms }) => html`
              <tr class="timing-row">
                <td class="timing-label">${label}</td>
                <td class="timing-bar-cell">
                  <div class="timing-bar-bg">
                    <div class="timing-bar-fill" style="width:${Math.round((ms / Math.max(total, 1)) * 100)}%"></div>
                  </div>
                </td>
                <td class="timing-ms">${formatNumber(ms)}ms</td>
              </tr>`)}
            <tr><td colspan="3"><hr class="timing-divider"/></td></tr>
            <tr class="timing-total">
              <td class="timing-label">Total</td>
              <td></td>
              <td class="timing-ms">${formatNumber(total)}ms</td>
            </tr>
          </tbody>
        </table>
      </div>
    `;
  }

  render() {
    if (!this.explainActive) return null;

    const { response } = this;

    return html`
      <button
        class="toggle-btn"
        aria-expanded=${String(this._open)}
        @click=${() => { this._open = !this._open; }}
      >
        <span>Explain</span>
        ${this._open ? iconChevronDown() : iconChevronRight()}
      </button>

      ${this._open ? html`
        <div class="panel" role="region" aria-label="Explain panel">
          <div class="panel-header">
            <span class="panel-title">Debug info</span>
            <button class="copy-json-btn" @click=${this._copyJson} aria-label="Copy full response as JSON">
              ${iconCopy()} ${this._copiedJson ? 'Copied!' : 'Copy JSON'}
            </button>
          </div>

          <div class="panel-body">
            ${response.sql ? html`
              <div>
                <div class="section-title">SQL</div>
                <div class="sql-block">
                  <pre class="sql-pre">${response.sql}</pre>
                  <button class="copy-sql-btn" @click=${this._copySql} aria-label="Copy SQL">
                    ${iconCopy()} ${this._copiedSql ? 'Copied!' : 'Copy'}
                  </button>
                </div>
              </div>` : null}

            ${this._renderTimings()}

            <div>
              <div class="section-title">Metadata</div>
              <div class="meta-row">
                ${response.model_used ? html`<span class="meta-chip">model: ${response.model_used}</span>` : null}
                ${response.chart_type ? html`<span class="meta-chip">chart: ${response.chart_type}</span>` : null}
                ${response.data ? html`<span class="meta-chip">rows: ${response.data.row_count}${response.data.truncated ? ' (truncated)' : ''}</span>` : null}
                <span class="meta-chip">id: ${response.request_id}</span>
              </div>
            </div>
          </div>
        </div>
      ` : null}
    `;
  }
}

declare global {
  interface HTMLElementTagNameMap {
    'ai-explain-inline': AiExplainInline;
  }
}
