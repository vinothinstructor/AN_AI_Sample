import { LitElement, html, css } from 'lit';
import { customElement, property } from 'lit/decorators.js';
import * as echarts from 'echarts/core';
import { BarChart, LineChart, PieChart, ScatterChart } from 'echarts/charts';
import {
  TitleComponent,
  TooltipComponent,
  LegendComponent,
  GridComponent,
  DatasetComponent,
  MarkLineComponent,
} from 'echarts/components';
import { CanvasRenderer } from 'echarts/renderers';

echarts.use([
  BarChart,
  LineChart,
  PieChart,
  ScatterChart,
  TitleComponent,
  TooltipComponent,
  LegendComponent,
  GridComponent,
  DatasetComponent,
  MarkLineComponent,
  CanvasRenderer,
]);

@customElement('ai-echarts-renderer')
export class AiEchartsRenderer extends LitElement {
  @property({ type: Object }) option: Record<string, unknown> = {};
  @property({ type: String }) theme: 'light' | 'dark' = 'light';

  private _instance: echarts.ECharts | null = null;
  private _resizeObserver: ResizeObserver | null = null;
  private _reducedMotion = false;

  static styles = css`
    :host {
      display: block;
      width: 100%;
    }

    .chart-title {
      font-size: 13px;
      font-weight: 600;
      color: var(--ai-chat-text, #1a1a2e);
      padding: 0 4px;
      margin-bottom: 10px;
    }

    .chart-container {
      width: 100%;
      height: var(--ai-chart-height, 360px);
    }
  `;

  connectedCallback(): void {
    super.connectedCallback();
    this._reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  }

  firstUpdated(): void {
    const container = this.shadowRoot?.querySelector('.chart-container') as HTMLElement | null;
    if (!container) return;

    this._instance = echarts.init(container, this.theme === 'dark' ? 'dark' : undefined);
    this._applyOption();

    this._resizeObserver = new ResizeObserver(() => {
      this._instance?.resize();
    });
    this._resizeObserver.observe(container);
  }

  updated(changedProps: Map<string, unknown>): void {
    if (changedProps.has('option') && this._instance) {
      this._applyOption();
    }
    if (changedProps.has('theme') && this._instance) {
      const container = this.shadowRoot?.querySelector('.chart-container') as HTMLElement | null;
      if (!container) return;
      this._instance.dispose();
      this._instance = echarts.init(container, this.theme === 'dark' ? 'dark' : undefined);
      this._applyOption();
    }
  }

  disconnectedCallback(): void {
    super.disconnectedCallback();
    this._instance?.dispose();
    this._instance = null;
    this._resizeObserver?.disconnect();
    this._resizeObserver = null;
  }

  private _applyOption(): void {
    if (!this._instance) return;
    const raw = this.option as Record<string, unknown>;

    // Strip the ECharts title — we render it as HTML above the canvas so it
    // never overlaps the legend or the grid area.
    const { title: _title, ...optWithoutTitle } = raw;

    const hasLegend = Boolean(optWithoutTitle.legend);
    const defaultGridTop = hasLegend ? 44 : 24;

    const mergedGrid = {
      top: defaultGridTop,
      right: 16,
      bottom: 40,
      left: 60,
      ...(optWithoutTitle.grid as object | undefined),
    };

    const opt = {
      ...optWithoutTitle,
      grid: mergedGrid,
      ...(this._reducedMotion ? { animation: false } : {}),
    };
    this._instance.setOption(opt, true);
  }

  render() {
    const raw = this.option as Record<string, unknown>;
    const titleSpec = raw.title;
    const titleText: string | undefined = Array.isArray(titleSpec)
      ? (titleSpec[0] as { text?: string })?.text
      : (titleSpec as { text?: string } | undefined)?.text;

    return html`
      ${titleText ? html`<div class="chart-title">${titleText}</div>` : null}
      <div class="chart-container" role="img" aria-label=${titleText ?? 'Chart visualization'}></div>
    `;
  }
}

declare global {
  interface HTMLElementTagNameMap {
    'ai-echarts-renderer': AiEchartsRenderer;
  }
}
