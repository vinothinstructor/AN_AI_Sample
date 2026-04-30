export interface WidgetConfig {
  apiUrl: string;
  authToken: string;
  conversationId: string;
  theme: 'light' | 'dark' | 'auto';
  dismissible: boolean;
  loadingMessageIntervalMs: number;
  suggestions: string[];
  welcomeMessage: string;
  placeholder: string;
  timeoutMs: number;
  loadingMessages: string[];
}
