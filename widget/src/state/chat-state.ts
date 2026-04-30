import { AskResponse } from '../api/types';
import { WidgetConfig } from '../config/types';

export interface ErrorInfo {
  message: string;
  isAuthError: boolean;
  originalPrompt: string;
}

export type Message =
  | { id: string; kind: 'user'; prompt: string; sentAt: Date }
  | { id: string; kind: 'loading'; for: string; startedAt: Date; messageIndex: number }
  | { id: string; kind: 'ai-data'; for: string; response: AskResponse; receivedAt: Date }
  | { id: string; kind: 'ai-text'; for: string; response: AskResponse; receivedAt: Date }
  | { id: string; kind: 'ai-clarification'; for: string; response: AskResponse; receivedAt: Date }
  | { id: string; kind: 'ai-error'; for: string; error: ErrorInfo; receivedAt: Date };

export interface ChatState {
  messages: Message[];
  isLoading: boolean;
  explainPaneOpen: boolean;
  config: WidgetConfig;
}

export function createInitialState(config: WidgetConfig): ChatState {
  return {
    messages: [],
    isLoading: false,
    explainPaneOpen: false,
    config,
  };
}
