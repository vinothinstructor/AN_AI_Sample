import { describe, it, expect } from 'vitest';
import '../../../src/renderers/table-renderer';
import type { AiTableRenderer } from '../../../src/renderers/table-renderer';
import type { ExecutedColumn } from '../../../src/api/types';

describe('AiTableRenderer', () => {
  it('renders column headers', async () => {
    const el = document.createElement('ai-table-renderer') as AiTableRenderer;
    el.columns = [
      { name: 'user_id', type: 'integer' },
      { name: 'name', type: 'string' },
    ] satisfies ExecutedColumn[];
    el.rows = [{ user_id: 1, name: 'Alice' }];
    document.body.appendChild(el);
    await el.updateComplete;

    const headers = el.shadowRoot?.querySelectorAll('th') ?? [];
    expect(headers.length).toBe(2);
    expect(headers[0].textContent?.trim()).toBe('user_id');
    expect(headers[1].textContent?.trim()).toBe('name');
    el.remove();
  });

  it('renders row data', async () => {
    const el = document.createElement('ai-table-renderer') as AiTableRenderer;
    el.columns = [{ name: 'val', type: 'string' }] satisfies ExecutedColumn[];
    el.rows = [{ val: 'hello' }, { val: 'world' }];
    document.body.appendChild(el);
    await el.updateComplete;

    const cells = el.shadowRoot?.querySelectorAll('td') ?? [];
    expect(cells.length).toBe(2);
    el.remove();
  });

  it('shows pagination footer when rows exceed 100', async () => {
    const el = document.createElement('ai-table-renderer') as AiTableRenderer;
    el.columns = [{ name: 'n', type: 'integer' }] satisfies ExecutedColumn[];
    el.rows = Array.from({ length: 150 }, (_, i) => ({ n: i }));
    document.body.appendChild(el);
    await el.updateComplete;

    const footer = el.shadowRoot?.querySelector('.footer');
    expect(footer?.textContent).toContain('Showing 100 of 150 rows');
    el.remove();
  });

  it('does not show footer when rows are within limit', async () => {
    const el = document.createElement('ai-table-renderer') as AiTableRenderer;
    el.columns = [{ name: 'n', type: 'integer' }] satisfies ExecutedColumn[];
    el.rows = Array.from({ length: 50 }, (_, i) => ({ n: i }));
    document.body.appendChild(el);
    await el.updateComplete;

    const footer = el.shadowRoot?.querySelector('.footer');
    expect(footer).toBeNull();
    el.remove();
  });

  it('right-aligns numeric cells', async () => {
    const el = document.createElement('ai-table-renderer') as AiTableRenderer;
    el.columns = [{ name: 'amount', type: 'number' }] satisfies ExecutedColumn[];
    el.rows = [{ amount: 9999 }];
    document.body.appendChild(el);
    await el.updateComplete;

    const cell = el.shadowRoot?.querySelector('td.num');
    expect(cell).not.toBeNull();
    el.remove();
  });

  it('truncates long strings and sets title attribute', async () => {
    const longStr = 'a'.repeat(100);
    const el = document.createElement('ai-table-renderer') as AiTableRenderer;
    el.columns = [{ name: 'desc', type: 'string' }] satisfies ExecutedColumn[];
    el.rows = [{ desc: longStr }];
    document.body.appendChild(el);
    await el.updateComplete;

    const cell = el.shadowRoot?.querySelector('td') as HTMLElement;
    expect(cell.textContent?.length).toBeLessThan(100);
    expect(cell.title.length).toBe(100);
    el.remove();
  });
});
