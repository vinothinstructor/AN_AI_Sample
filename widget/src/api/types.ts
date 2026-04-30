export type ResponseType = 'data' | 'text' | 'clarification' | 'error';

export type ChartType =
  | 'bar'
  | 'stacked_bar'
  | 'line'
  | 'area'
  | 'pie'
  | 'kpi'
  | 'table'
  | 'scatter';

export interface ExecutedColumn {
  name: string;
  type: 'string' | 'number' | 'integer' | 'boolean' | 'datetime' | 'date' | 'null' | 'other';
}

export interface ExecutionResult {
  columns: ExecutedColumn[];
  rows: Record<string, unknown>[];
  row_count: number;
  truncated: boolean;
  execution_ms: number;
}

export interface PipelineTimings {
  retrieval_ms: number;
  llm_sql_ms: number | null;
  sql_execution_ms: number | null;
  llm_chart_ms: number | null;
  chart_build_ms: number | null;
  total_ms: number;
}

export interface AskRequest {
  prompt: string;
  conversation_id?: string;
  client_metadata?: Record<string, string>;
}

export interface AskResponse {
  type: ResponseType;
  error?: string;
  data: ExecutionResult | null;
  chart_spec: Record<string, unknown> | null;
  chart_type: ChartType | null;
  summary: string | null;
  assumptions: string[];
  sql: string | null;
  content: string | null;
  request_id: string;
  model_used: string | null;
  timings: PipelineTimings | null;
  notes: string[];
}

export interface TableChartSpec {
  _aiChartType: 'table';
  columns: ExecutedColumn[];
  rows: Record<string, unknown>[];
  [key: string]: unknown;
}

export function isTableChartSpec(spec: Record<string, unknown>): spec is TableChartSpec {
  return spec['_aiChartType'] === 'table';
}
