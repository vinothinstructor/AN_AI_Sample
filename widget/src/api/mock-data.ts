import { AskResponse } from './types';

const mockBar: AskResponse = {
  type: 'data',
  request_id: 'mock-bar-001',
  model_used: 'mock',
  summary: 'Patient enrollment has grown steadily over the past 6 months, with the strongest intake in March and April.',
  assumptions: ['Includes all patients who signed informed consent.', 'Screen-failures are excluded.'],
  sql: 'SELECT month, COUNT(DISTINCT patient_id) AS enrolled FROM enrollment WHERE status = \'enrolled\' GROUP BY month ORDER BY month',
  notes: ['Mock data — API not yet connected'],
  timings: { retrieval_ms: 12, llm_sql_ms: 180, sql_execution_ms: 45, llm_chart_ms: 90, chart_build_ms: 20, total_ms: 347 },
  chart_type: 'bar',
  chart_spec: {
    title: { text: 'Monthly Patient Enrollment' },
    tooltip: { trigger: 'axis' },
    xAxis: { type: 'category', data: ['Nov', 'Dec', 'Jan', 'Feb', 'Mar', 'Apr'] },
    yAxis: { type: 'value', name: 'Patients' },
    series: [{
      name: 'Enrolled',
      type: 'bar',
      data: [42, 58, 61, 53, 72, 84],
      itemStyle: { borderRadius: [4, 4, 0, 0] },
    }],
  },
  data: {
    columns: [{ name: 'month', type: 'string' }, { name: 'enrolled', type: 'integer' }],
    rows: [
      { month: 'Nov', enrolled: 42 },
      { month: 'Dec', enrolled: 58 },
      { month: 'Jan', enrolled: 61 },
      { month: 'Feb', enrolled: 53 },
      { month: 'Mar', enrolled: 72 },
      { month: 'Apr', enrolled: 84 },
    ],
    row_count: 6,
    truncated: false,
    execution_ms: 45,
  },
  content: null,
};

const mockLine: AskResponse = {
  type: 'data',
  request_id: 'mock-line-002',
  model_used: 'mock',
  summary: 'Adverse event rates remained stable across treatment arms, with a slight uptick in the high-dose cohort during February.',
  assumptions: ['Only treatment-emergent adverse events (TEAEs) are included.', 'Severity grade ≥ 2 only.'],
  sql: "SELECT month, arm, COUNT(*) AS adverse_events FROM adverse_events WHERE grade >= 2 GROUP BY month, arm ORDER BY month",
  notes: ['Mock data — API not yet connected'],
  timings: { retrieval_ms: 10, llm_sql_ms: 200, sql_execution_ms: 60, llm_chart_ms: 85, chart_build_ms: 15, total_ms: 370 },
  chart_type: 'line',
  chart_spec: {
    title: { text: 'Adverse Events by Treatment Arm' },
    tooltip: { trigger: 'axis' },
    legend: { data: ['Placebo', 'Low Dose', 'High Dose'] },
    xAxis: { type: 'category', data: ['Oct', 'Nov', 'Dec', 'Jan', 'Feb', 'Mar', 'Apr'] },
    yAxis: { type: 'value', name: 'Events (Grade ≥ 2)' },
    series: [
      { name: 'Placebo',   type: 'line', smooth: true, data: [3, 2, 4, 3, 3, 2, 4] },
      { name: 'Low Dose',  type: 'line', smooth: true, data: [4, 5, 4, 6, 5, 6, 5] },
      { name: 'High Dose', type: 'line', smooth: true, data: [5, 6, 7, 6, 10, 8, 7] },
    ],
  },
  data: {
    columns: [{ name: 'month', type: 'string' }, { name: 'arm', type: 'string' }, { name: 'adverse_events', type: 'integer' }],
    rows: [
      { month: 'Oct', arm: 'Placebo',   adverse_events: 3 },
      { month: 'Oct', arm: 'Low Dose',  adverse_events: 4 },
      { month: 'Oct', arm: 'High Dose', adverse_events: 5 },
      { month: 'Feb', arm: 'High Dose', adverse_events: 10 },
    ],
    row_count: 21,
    truncated: true,
    execution_ms: 60,
  },
  content: null,
};

const mockClarification: AskResponse = {
  type: 'clarification',
  request_id: 'mock-clarify-003',
  model_used: 'mock',
  summary: null,
  assumptions: [],
  sql: null,
  notes: [],
  timings: { retrieval_ms: 8, llm_sql_ms: 140, sql_execution_ms: null, llm_chart_ms: null, chart_build_ms: null, total_ms: 148 },
  chart_type: null,
  chart_spec: null,
  data: null,
  content: 'Could you clarify which treatment arm you\'re interested in — Placebo, Low Dose, or High Dose? I can also break it down by all three if you\'d like a comparison.',
};

const mockValidationError: AskResponse = {
  type: 'error',
  error: 'validation_error',
  request_id: 'mock-err-003',
  model_used: null,
  summary: null,
  assumptions: [],
  sql: null,
  notes: [],
  timings: null,
  chart_type: null,
  chart_spec: null,
  data: null,
  content: 'Question is outside the scope of the configured data context.',
};

const MOCK_RESPONSES: AskResponse[] = [mockBar, mockLine, mockClarification, mockValidationError];

export function getRandomMock(): AskResponse {
  return MOCK_RESPONSES[Math.floor(Math.random() * MOCK_RESPONSES.length)];
}
