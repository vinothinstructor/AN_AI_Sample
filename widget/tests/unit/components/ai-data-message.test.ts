import { describe, it, expect } from 'vitest';
import '../../../src/components/messages/ai-data-message';
import type { AiChatDataMessage } from '../../../src/components/messages/ai-data-message';
import type { AskResponse } from '../../../src/api/types';

function makeResponse(overrides: Partial<AskResponse> = {}): AskResponse {
  return {
    type: 'data',
    data: null,
    chart_spec: null,
    chart_type: null,
    summary: null,
    assumptions: [],
    sql: null,
    content: null,
    request_id: 'req-test',
    model_used: null,
    timings: null,
    notes: [],
    ...overrides,
  };
}

function makeMessage(response: AskResponse) {
  return {
    id: 'msg-1',
    kind: 'ai-data' as const,
    for: 'user-1',
    response,
    receivedAt: new Date(),
  };
}

describe('AiChatDataMessage', () => {
  it('renders summary text', async () => {
    const el = document.createElement('ai-chat-data-message') as AiChatDataMessage;
    el.message = makeMessage(makeResponse({ summary: 'There are 42,153 users.' }));
    document.body.appendChild(el);
    await el.updateComplete;

    expect(el.shadowRoot?.textContent).toContain('There are 42,153 users.');
    el.remove();
  });

  it('renders notes when present', async () => {
    const el = document.createElement('ai-chat-data-message') as AiChatDataMessage;
    el.message = makeMessage(makeResponse({ notes: ['Data is aggregated monthly'] }));
    document.body.appendChild(el);
    await el.updateComplete;

    expect(el.shadowRoot?.textContent).toContain('Data is aggregated monthly');
    el.remove();
  });

  it('renders SQL viewer when sql is present', async () => {
    const el = document.createElement('ai-chat-data-message') as AiChatDataMessage;
    el.message = makeMessage(makeResponse({ sql: 'SELECT * FROM users' }));
    document.body.appendChild(el);
    await el.updateComplete;

    const sqlViewer = el.shadowRoot?.querySelector('ai-sql-viewer');
    expect(sqlViewer).not.toBeNull();
    el.remove();
  });

  it('does not render SQL viewer when sql is null', async () => {
    const el = document.createElement('ai-chat-data-message') as AiChatDataMessage;
    el.message = makeMessage(makeResponse({ sql: null }));
    document.body.appendChild(el);
    await el.updateComplete;

    const sqlViewer = el.shadowRoot?.querySelector('ai-sql-viewer');
    expect(sqlViewer).toBeNull();
    el.remove();
  });

  it('renders table renderer for table chart type', async () => {
    const el = document.createElement('ai-chat-data-message') as AiChatDataMessage;
    el.message = makeMessage(makeResponse({
      chart_type: 'table',
      chart_spec: {
        _aiChartType: 'table',
        columns: [{ name: 'id', type: 'integer' }],
        rows: [{ id: 1 }],
      },
    }));
    document.body.appendChild(el);
    await el.updateComplete;

    const tableRenderer = el.shadowRoot?.querySelector('ai-table-renderer');
    expect(tableRenderer).not.toBeNull();
    el.remove();
  });

  it('renders echarts renderer for bar chart type', async () => {
    const el = document.createElement('ai-chat-data-message') as AiChatDataMessage;
    el.message = makeMessage(makeResponse({
      chart_type: 'bar',
      chart_spec: {
        xAxis: { type: 'category', data: ['A', 'B'] },
        yAxis: { type: 'value' },
        series: [{ type: 'bar', data: [1, 2] }],
      },
    }));
    document.body.appendChild(el);
    await el.updateComplete;

    const echartsRenderer = el.shadowRoot?.querySelector('ai-echarts-renderer');
    expect(echartsRenderer).not.toBeNull();
    el.remove();
  });

  it('shows truncated badge when data is truncated', async () => {
    const el = document.createElement('ai-chat-data-message') as AiChatDataMessage;
    el.message = makeMessage(makeResponse({
      data: {
        columns: [],
        rows: [],
        row_count: 5000,
        truncated: true,
        execution_ms: 100,
      },
    }));
    document.body.appendChild(el);
    await el.updateComplete;

    expect(el.shadowRoot?.textContent).toContain('Results truncated');
    el.remove();
  });
});
