import { ReactiveController, ReactiveControllerHost } from 'lit';
import { AskResponse } from '../api/types';
import { askApi } from '../api/client';
import { AuthExpiredError } from '../api/errors';
import { ChatState, Message, createInitialState } from './chat-state';
import { WidgetConfig } from '../config/types';
import { createCyclingTimer, CyclingTimer } from '../utils/time';
import { generateId } from '../utils/escape';
import { log } from '../utils/log';
import { isGreeting, GREETING_RESPONSE, OUT_OF_SCOPE_RESPONSE } from '../utils/greeting';

export class ChatStateController implements ReactiveController {
  private _state: ChatState;
  private _timer: CyclingTimer | null = null;
  private _abortController: AbortController | null = null;

  constructor(
    private readonly host: ReactiveControllerHost & EventTarget,
    config: WidgetConfig,
  ) {
    this._state = createInitialState(config);
    host.addController(this);
  }

  hostConnected(): void {}
  hostDisconnected(): void {
    this._timer?.stop();
    this._abortController?.abort();
  }

  get state(): ChatState {
    return this._state;
  }

  updateConfig(config: WidgetConfig): void {
    this._state = { ...this._state, config };
    this.host.requestUpdate();
  }

  async submitPrompt(prompt: string): Promise<void> {
    if (this._state.isLoading || !prompt.trim()) return;

    const userId = generateId();
    const userMsg: Message = { id: userId, kind: 'user', prompt, sentAt: new Date() };

    if (isGreeting(prompt)) {
      this._setState({
        messages: [...this._state.messages, userMsg, this._makeSyntheticTextMsg(userId, GREETING_RESPONSE)],
      });
      return;
    }

    this._abortController?.abort();
    this._abortController = new AbortController();

    const loadingId = generateId();

    const loadingMsg: Message = {
      id: loadingId,
      kind: 'loading',
      for: userId,
      startedAt: new Date(),
      messageIndex: 0,
    };

    this._setState({
      messages: [...this._state.messages, userMsg, loadingMsg],
      isLoading: true,
    });

    this.host.dispatchEvent(
      new CustomEvent('query-sent', {
        detail: { prompt, conversation_id: this._state.config.conversationId },
        bubbles: true,
        composed: true,
      }),
    );

    const messages = this._state.config.loadingMessages;
    this._timer?.stop();
    this._timer = createCyclingTimer(messages.length, this._state.config.loadingMessageIntervalMs, (index) => {
      this._updateLoadingMessageIndex(loadingId, index);
    });
    this._timer.start();

    try {
      const response = await askApi(
        {
          prompt,
          conversation_id: this._state.config.conversationId,
        },
        {
          baseUrl: this._state.config.apiUrl,
          authToken: this._state.config.authToken,
          timeoutMs: this._state.config.timeoutMs,
        },
        this._abortController.signal,
      );

      this._timer.stop();
      this._replaceLoadingWithResponse(loadingId, userId, response);

      this.host.dispatchEvent(
        new CustomEvent('response-received', {
          detail: { response, prompt },
          bubbles: true,
          composed: true,
        }),
      );
    } catch (err) {
      this._timer?.stop();
      const isAuth = err instanceof AuthExpiredError;

      this._replaceLoadingWithError(loadingId, userId, {
        message: err instanceof Error ? err.message : 'An unexpected error occurred',
        isAuthError: isAuth,
        originalPrompt: prompt,
      });

      if (isAuth) {
        this.host.dispatchEvent(
          new CustomEvent('auth-expired', { bubbles: true, composed: true }),
        );
      } else {
        this.host.dispatchEvent(
          new CustomEvent('error', {
            detail: { error: err, prompt },
            bubbles: true,
            composed: true,
          }),
        );
      }
      log.error('API error', err);
    }
  }

  async retry(messageId: string): Promise<void> {
    const errorMsg = this._state.messages.find((m) => m.id === messageId && m.kind === 'ai-error');
    if (!errorMsg || errorMsg.kind !== 'ai-error') return;

    await this.submitPrompt(errorMsg.error.originalPrompt);
  }

  toggleExplain(): void {
    this._setState({ explainPaneOpen: !this._state.explainPaneOpen });
  }

  clearConversation(): void {
    this._timer?.stop();
    this._abortController?.abort();
    this._setState({
      messages: [],
      isLoading: false,
    });
  }

  private _setState(partial: Partial<ChatState>): void {
    this._state = { ...this._state, ...partial };
    this.host.requestUpdate();
  }

  private _updateLoadingMessageIndex(loadingId: string, index: number): void {
    const msgs = this._state.messages.map((m) => {
      if (m.id === loadingId && m.kind === 'loading') {
        return { ...m, messageIndex: index };
      }
      return m;
    });
    this._setState({ messages: msgs });
  }

  private _replaceLoadingWithResponse(
    loadingId: string,
    _userId: string,
    response: AskResponse,
  ): void {
    const now = new Date();
    let newMsg: Message;

    if (response.type === 'error' && response.error === 'validation_error') {
      newMsg = this._makeSyntheticOutOfScopeMsg(_userId, now);
    } else {
      const kind = response.type === 'data'
        ? 'ai-data'
        : response.type === 'clarification'
        ? 'ai-clarification'
        : response.type === 'error'
        ? 'ai-error'
        : 'ai-text';

      newMsg = kind === 'ai-error'
        ? {
            id: generateId(),
            kind: 'ai-error',
            for: _userId,
            error: {
              message: response.content ?? 'An error occurred',
              isAuthError: false,
              originalPrompt: this._getPromptForUser(_userId),
            },
            receivedAt: now,
          }
        : {
            id: generateId(),
            kind: kind as 'ai-data' | 'ai-text' | 'ai-clarification',
            for: _userId,
            response,
            receivedAt: now,
          };
    }

    const msgs = this._state.messages.map((m) => (m.id === loadingId ? newMsg : m));
    this._setState({ messages: msgs, isLoading: false });
  }

  private _makeSyntheticTextMsg(forUserId: string, text: string, at = new Date()): Message {
    return {
      id: generateId(),
      kind: 'ai-text',
      for: forUserId,
      response: {
        type: 'text',
        data: null,
        chart_spec: null,
        chart_type: null,
        summary: null,
        assumptions: [],
        sql: null,
        content: text,
        request_id: 'client',
        model_used: null,
        timings: null,
        notes: [],
      },
      receivedAt: at,
    };
  }

  private _makeSyntheticOutOfScopeMsg(forUserId: string, at = new Date()): Message {
    return {
      id: generateId(),
      kind: 'ai-clarification',
      for: forUserId,
      response: {
        type: 'clarification',
        data: null,
        chart_spec: null,
        chart_type: null,
        summary: 'This question is outside my scope',
        assumptions: [],
        sql: null,
        content: OUT_OF_SCOPE_RESPONSE,
        request_id: 'client',
        model_used: null,
        timings: null,
        notes: [],
      },
      receivedAt: at,
    };
  }

  private _replaceLoadingWithError(
    loadingId: string,
    userId: string,
    error: { message: string; isAuthError: boolean; originalPrompt: string },
  ): void {
    const newMsg: Message = {
      id: generateId(),
      kind: 'ai-error',
      for: userId,
      error,
      receivedAt: new Date(),
    };
    const msgs = this._state.messages.map((m) => (m.id === loadingId ? newMsg : m));
    this._setState({ messages: msgs, isLoading: false });
  }

  private _getPromptForUser(userId: string): string {
    const userMsg = this._state.messages.find((m) => m.id === userId && m.kind === 'user');
    return userMsg?.kind === 'user' ? userMsg.prompt : '';
  }
}
