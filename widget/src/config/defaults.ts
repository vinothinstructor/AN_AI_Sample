export const DEFAULT_LOADING_MESSAGES = [
  'Understanding your question...',
  'Looking at your data...',
  'Generating SQL query...',
  'Running the query...',
  'Processing results...',
  'Analyzing the data...',
  'Choosing the best visualization...',
  'Building your chart...',
  'Putting it together...',
  'Almost there...',
] as const;

export const DEFAULT_WELCOME_MESSAGE = 'Your data, ready to answer.\nAsk me anything about your analytics.';
export const DEFAULT_PLACEHOLDER = 'Ask about revenue, trends, customers...';
export const DEFAULT_LOADING_MESSAGE_INTERVAL_MS = 2000;
export const DEFAULT_TIMEOUT_MS = 60_000;
