import { describe, it, expect, vi } from 'vitest';

// Mock ECharts before importing the renderer (vi.mock calls are hoisted)
vi.mock('echarts/core', () => ({
  default: { init: vi.fn(), use: vi.fn() },
  use: vi.fn(),
  init: vi.fn(() => ({
    setOption: vi.fn(),
    resize: vi.fn(),
    dispose: vi.fn(),
  })),
}));
vi.mock('echarts/charts', () => ({
  BarChart: {},
  LineChart: {},
  PieChart: {},
  ScatterChart: {},
}));
vi.mock('echarts/components', () => ({
  TitleComponent: {},
  TooltipComponent: {},
  LegendComponent: {},
  GridComponent: {},
  DatasetComponent: {},
  MarkLineComponent: {},
}));
vi.mock('echarts/renderers', () => ({
  CanvasRenderer: {},
}));

import type { AiEchartsRenderer } from '../../../src/renderers/echarts-renderer';
import '../../../src/renderers/echarts-renderer';

describe('AiEchartsRenderer', () => {
  it('renders a chart container div', async () => {
    const el = document.createElement('ai-echarts-renderer') as AiEchartsRenderer;
    el.option = { xAxis: {}, yAxis: {}, series: [] };
    document.body.appendChild(el);
    await el.updateComplete;

    const container = el.shadowRoot?.querySelector('.chart-container');
    expect(container).not.toBeNull();
    el.remove();
  });

  it('has correct aria role on container', async () => {
    const el = document.createElement('ai-echarts-renderer') as AiEchartsRenderer;
    document.body.appendChild(el);
    await el.updateComplete;

    const container = el.shadowRoot?.querySelector('[role="img"]');
    expect(container).not.toBeNull();
    el.remove();
  });
});
