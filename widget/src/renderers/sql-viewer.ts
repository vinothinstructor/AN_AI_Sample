import { LitElement, html, css } from 'lit';
import { customElement, property, state } from 'lit/decorators.js';
import { iconCopy, iconChevronRight, iconChevronDown } from '../utils/icons';
import { copyToClipboard } from '../utils/copy';

const SQL_KEYWORDS = [
  'SELECT', 'FROM', 'WHERE', 'JOIN', 'LEFT', 'RIGHT', 'INNER', 'OUTER', 'FULL',
  'ON', 'AND', 'OR', 'NOT', 'IN', 'IS', 'NULL', 'AS', 'WITH', 'GROUP', 'BY',
  'ORDER', 'HAVING', 'LIMIT', 'OFFSET', 'UNION', 'ALL', 'DISTINCT', 'INSERT',
  'UPDATE', 'DELETE', 'CREATE', 'DROP', 'ALTER', 'TABLE', 'INDEX', 'VIEW',
  'CASE', 'WHEN', 'THEN', 'ELSE', 'END', 'BETWEEN', 'LIKE', 'EXISTS', 'COUNT',
  'SUM', 'AVG', 'MIN', 'MAX', 'CAST', 'COALESCE', 'NULLIF', 'OVER', 'PARTITION',
  'CROSS', 'NATURAL', 'EXCEPT', 'INTERSECT', 'ASC', 'DESC', 'NULLS', 'FIRST', 'LAST',
];

const KW_RE = new RegExp(`\\b(${SQL_KEYWORDS.join('|')})\\b`, 'gi');

function highlightSql(sql: string): string {
  // Process token by token to avoid nested replacements
  const result: string[] = [];
  let i = 0;
  while (i < sql.length) {
    // Single-line comment
    if (sql[i] === '-' && sql[i + 1] === '-') {
      const end = sql.indexOf('\n', i);
      const chunk = end === -1 ? sql.slice(i) : sql.slice(i, end + 1);
      result.push(`<span class="sql-comment">${escHtml(chunk)}</span>`);
      i += chunk.length;
      continue;
    }
    // String literal
    if (sql[i] === "'") {
      let j = i + 1;
      while (j < sql.length && !(sql[j] === "'" && sql[j - 1] !== '\\')) j++;
      const chunk = sql.slice(i, j + 1);
      result.push(`<span class="sql-string">${escHtml(chunk)}</span>`);
      i = j + 1;
      continue;
    }
    // Number
    if (/\d/.test(sql[i]) && (i === 0 || /\W/.test(sql[i - 1]))) {
      let j = i;
      while (j < sql.length && /[\d.]/.test(sql[j])) j++;
      result.push(`<span class="sql-number">${escHtml(sql.slice(i, j))}</span>`);
      i = j;
      continue;
    }
    // Collect a word-ish token
    if (/[a-zA-Z_]/.test(sql[i])) {
      let j = i;
      while (j < sql.length && /[\w]/.test(sql[j])) j++;
      const word = sql.slice(i, j);
      if (KW_RE.test(word)) {
        result.push(`<span class="sql-keyword">${escHtml(word.toUpperCase())}</span>`);
      } else {
        result.push(escHtml(word));
      }
      KW_RE.lastIndex = 0;
      i = j;
      continue;
    }
    result.push(escHtml(sql[i]));
    i++;
  }
  return result.join('');
}

function escHtml(s: string): string {
  return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

@customElement('ai-sql-viewer')
export class AiSqlViewer extends LitElement {
  @property({ type: String }) sql = '';
  @state() private _open = false;
  @state() private _copied = false;

  static styles = css`
    :host {
      display: block;
      margin-top: 8px;
    }

    details {
      border: 1px solid var(--ai-chat-border);
      border-radius: 8px;
      overflow: hidden;
    }

    summary {
      display: flex;
      align-items: center;
      gap: 6px;
      padding: 8px 12px;
      cursor: pointer;
      user-select: none;
      list-style: none;
      font-size: 12px;
      font-weight: 500;
      color: var(--ai-chat-text-muted);
      background: var(--ai-chat-surface);
      transition: background 0.15s, color 0.15s;
    }

    summary:hover {
      background: var(--ai-chat-surface-hover);
      color: var(--ai-chat-text);
    }

    summary:focus-visible {
      outline: 2px solid var(--ai-chat-accent);
      outline-offset: -2px;
    }

    summary::-webkit-details-marker { display: none; }

    .sql-body {
      position: relative;
      background: var(--ai-chat-surface);
    }

    pre {
      margin: 0;
      padding: 12px 16px;
      overflow-x: auto;
      font-family: var(--ai-chat-font-mono);
      font-size: 12px;
      line-height: 1.6;
      color: var(--ai-chat-text);
      white-space: pre;
    }

    .copy-btn {
      position: absolute;
      top: 8px;
      right: 8px;
      display: flex;
      align-items: center;
      gap: 4px;
      padding: 4px 8px;
      background: var(--ai-chat-bg);
      border: 1px solid var(--ai-chat-border);
      border-radius: 4px;
      font-size: 11px;
      font-family: var(--ai-chat-font);
      color: var(--ai-chat-text-muted);
      cursor: pointer;
      transition: background 0.15s, color 0.15s;
    }

    .copy-btn:hover {
      background: var(--ai-chat-surface-hover);
      color: var(--ai-chat-text);
    }

    .copy-btn:focus-visible {
      outline: 2px solid var(--ai-chat-accent);
      outline-offset: 2px;
    }

    .sql-keyword { color: #7c3aed; font-weight: 600; }
    .sql-string { color: #16a34a; }
    .sql-number { color: #d97706; }
    .sql-comment { color: var(--ai-chat-text-muted); font-style: italic; }
  `;

  private async _copy(): Promise<void> {
    const ok = await copyToClipboard(this.sql);
    if (ok) {
      this._copied = true;
      setTimeout(() => { this._copied = false; }, 2000);
    }
  }

  render() {
    const highlighted = highlightSql(this.sql);

    return html`
      <details ?open=${this._open} @toggle=${(e: Event) => { this._open = (e.target as HTMLDetailsElement).open; }}>
        <summary>
          ${this._open ? iconChevronDown() : iconChevronRight()}
          View SQL
        </summary>
        <div class="sql-body">
          <pre><code class="sql" .innerHTML=${highlighted}></code></pre>
          <button class="copy-btn" @click=${this._copy} aria-label="Copy SQL to clipboard">
            ${iconCopy()} ${this._copied ? 'Copied!' : 'Copy'}
          </button>
        </div>
      </details>
    `;
  }
}

declare global {
  interface HTMLElementTagNameMap {
    'ai-sql-viewer': AiSqlViewer;
  }
}
