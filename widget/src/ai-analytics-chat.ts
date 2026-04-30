import { LitElement, html, css, PropertyValues } from 'lit';
import { customElement, property, state } from 'lit/decorators.js';
import { WidgetConfig } from './config/types';
import {
  DEFAULT_LOADING_MESSAGES,
  DEFAULT_PLACEHOLDER,
  DEFAULT_WELCOME_MESSAGE,
  DEFAULT_LOADING_MESSAGE_INTERVAL_MS,
  DEFAULT_TIMEOUT_MS,
} from './config/defaults';
import { ChatStateController } from './state/controller';
import { sharedStyles } from './styles/shared';
import { generateUUID } from './utils/escape';
import { EXPLAIN_MODE_ENABLED } from './config/build-config';
import {
  iconChat, iconClose, iconSettings,
  iconMinimize, iconMaximize, iconRestore,
} from './utils/icons';
import './components/header';
import './components/empty-state';
import './components/input-bar';
import './components/message-list';

type PanelState = 'closed' | 'open' | 'minimized' | 'maximized';

@customElement('ai-analytics-chat')
export class AiAnalyticsChat extends LitElement {
  @property({ type: String, attribute: 'api-url' }) apiUrl = '';
  @property({ type: String, attribute: 'auth-token' }) authToken = '';
  @property({ type: String, attribute: 'conversation-id' }) conversationId = '';
  @property({ type: String }) theme: 'light' | 'dark' | 'auto' = 'auto';
  @property({ type: Boolean }) dismissible = false;
  @property({ type: Number, attribute: 'loading-message-interval-ms' })
  loadingMessageIntervalMs = DEFAULT_LOADING_MESSAGE_INTERVAL_MS;
  @property({ type: String, attribute: 'suggestions' }) suggestionsAttr = '';
  @property({ type: String, attribute: 'welcome-message' }) welcomeMessage = DEFAULT_WELCOME_MESSAGE;
  @property({ type: String }) placeholder = DEFAULT_PLACEHOLDER;
  @property({ type: String, attribute: 'integration-view', reflect: true })
  integrationView: 'full-view' | 'chat-view' = 'full-view';

  @state() private _panelState: PanelState = 'closed';

  suggestions: string[] = [];
  loadingMessages: string[] = [...DEFAULT_LOADING_MESSAGES];

  private _controller!: ChatStateController;

  static styles = [
    sharedStyles,
    css`
      /* ===== Full-view (default) ===== */
      :host {
        display: flex;
        flex-direction: column;
        height: 100%;
      }

      .chat-main {
        display: flex;
        flex-direction: column;
        flex: 1;
        min-height: 0;
        overflow: hidden;
      }

      /* ===== Chat-view: host is invisible — FAB and panel use position:fixed ===== */
      :host([integration-view="chat-view"]) {
        display: block;
        position: fixed;
        bottom: 0;
        right: 0;
        width: 0;
        height: 0;
        overflow: visible;
        background: transparent;
        border-radius: 0;
        max-height: none;
        z-index: 9999;
      }

      /* ---- FAB button ---- */
      .fab {
        position: fixed;
        bottom: 80px;
        right: 24px;
        width: 56px;
        height: 56px;
        border-radius: 50%;
        background: var(--ai-chat-accent);
        color: var(--ai-chat-accent-text);
        border: none;
        cursor: pointer;
        display: flex;
        align-items: center;
        justify-content: center;
        box-shadow: 0 4px 16px rgba(0, 0, 0, 0.28);
        transition: transform 0.15s ease, box-shadow 0.15s ease;
        animation: fabIn 0.2s ease both;
        z-index: 9999;
      }

      .fab:hover {
        transform: scale(1.08);
        box-shadow: 0 6px 24px rgba(0, 0, 0, 0.35);
      }

      .fab:focus-visible {
        outline: 3px solid var(--ai-chat-accent);
        outline-offset: 3px;
      }

      @keyframes fabIn {
        from { opacity: 0; transform: scale(0.75); }
        to   { opacity: 1; transform: scale(1); }
      }

      /* ---- Floating chat panel ---- */
      .chat-panel {
        position: fixed;
        bottom: 90px;
        right: 24px;
        display: flex;
        flex-direction: column;
        width: 380px;
        height: 560px;
        max-height: calc(100vh - 160px);
        background: var(--ai-chat-bg);
        border: 1px solid var(--ai-chat-border);
        border-radius: 12px;
        overflow: hidden;
        box-shadow: 0 8px 32px rgba(0, 0, 0, 0.18), 0 2px 8px rgba(0, 0, 0, 0.08);
        animation: panelIn 0.2s ease both;
        z-index: 9999;
        transition: width 0.25s ease, height 0.25s ease;
      }

      .chat-panel.minimized {
        height: auto;
        max-height: none;
        width: 300px;
      }

      .chat-panel.maximized {
        width: calc(100vw - 48px);
        max-width: 700px;
        height: calc(100vh - 120px);
        max-height: none;
      }

      @keyframes panelIn {
        from { opacity: 0; transform: translateY(12px) scale(0.97); }
        to   { opacity: 1; transform: translateY(0) scale(1); }
      }

      /* ---- Panel title bar ---- */
      .panel-titlebar {
        display: flex;
        align-items: center;
        padding: 0 8px 0 14px;
        height: 48px;
        flex-shrink: 0;
        background: var(--ai-chat-accent);
        color: var(--ai-chat-accent-text);
        gap: 8px;
        user-select: none;
      }

      .panel-titlebar.is-minimized {
        cursor: pointer;
      }

      .panel-icon {
        opacity: 0.9;
        flex-shrink: 0;
        display: flex;
        align-items: center;
      }

      .panel-title-area {
        display: flex;
        flex-direction: column;
        flex: 1;
        min-width: 0;
      }

      .panel-title {
        font-weight: 700;
        font-size: 13px;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
      }

      .panel-subtitle {
        font-size: 10px;
        opacity: 0.75;
        white-space: nowrap;
      }

      /* Explain toggle inside title bar */
      .explain-chip {
        display: flex;
        align-items: center;
        gap: 5px;
        font-size: 11px;
        color: var(--ai-chat-accent-text);
        opacity: 0.85;
        cursor: pointer;
        flex-shrink: 0;
      }

      .explain-chip:hover { opacity: 1; }

      .mini-switch {
        position: relative;
        width: 28px;
        height: 16px;
        flex-shrink: 0;
      }

      .mini-switch input {
        opacity: 0;
        width: 0;
        height: 0;
        position: absolute;
      }

      .mini-slider {
        position: absolute;
        inset: 0;
        background: rgba(255, 255, 255, 0.25);
        border-radius: 8px;
        transition: background 0.2s;
        cursor: pointer;
      }

      .mini-slider::before {
        content: '';
        position: absolute;
        width: 10px;
        height: 10px;
        left: 3px;
        top: 3px;
        background: white;
        border-radius: 50%;
        transition: transform 0.2s;
      }

      .mini-switch input:checked + .mini-slider { background: rgba(255, 255, 255, 0.55); }
      .mini-switch input:checked + .mini-slider::before { transform: translateX(12px); }

      .panel-sep {
        width: 1px;
        height: 18px;
        background: rgba(255, 255, 255, 0.2);
        flex-shrink: 0;
        margin: 0 2px;
      }

      /* Window control buttons */
      .panel-controls {
        display: flex;
        align-items: center;
        gap: 2px;
        flex-shrink: 0;
      }

      .panel-btn {
        display: flex;
        align-items: center;
        justify-content: center;
        width: 28px;
        height: 28px;
        background: none;
        border: none;
        border-radius: 4px;
        color: var(--ai-chat-accent-text);
        cursor: pointer;
        opacity: 0.75;
        transition: opacity 0.15s, background 0.15s;
        padding: 0;
        font-family: var(--ai-chat-font);
      }

      .panel-btn:hover { opacity: 1; background: rgba(255, 255, 255, 0.15); }
      .panel-btn.close-btn:hover { background: rgba(220, 38, 38, 0.5); opacity: 1; }

      .panel-btn:focus-visible {
        outline: 2px solid rgba(255, 255, 255, 0.6);
        outline-offset: 1px;
      }

      /* ---- Panel body ---- */
      .panel-body {
        display: flex;
        flex-direction: column;
        flex: 1;
        min-height: 0;
        overflow: hidden;
      }
    `,
  ];

  constructor() {
    super();
    this._controller = new ChatStateController(this, this._buildConfig());
  }

  connectedCallback(): void {
    super.connectedCallback();
    if (!this.conversationId) {
      this.conversationId = generateUUID();
    }
  }

  updated(changedProps: PropertyValues): void {
    const configKeys = ['apiUrl', 'authToken', 'conversationId', 'theme', 'dismissible',
      'loadingMessageIntervalMs', 'welcomeMessage', 'placeholder'] as const;

    const changed = configKeys.some((k) => changedProps.has(k));
    if (changed || changedProps.has('suggestionsAttr')) {
      this._controller.updateConfig(this._buildConfig());
    }
  }

  private _buildConfig(): WidgetConfig {
    let parsedSuggestions: string[] = this.suggestions;
    if (this.suggestionsAttr) {
      try {
        parsedSuggestions = JSON.parse(this.suggestionsAttr) as string[];
      } catch {
        parsedSuggestions = [];
      }
    }

    return {
      apiUrl: this.apiUrl,
      authToken: this.authToken,
      conversationId: this.conversationId || generateUUID(),
      theme: this.theme,
      dismissible: this.dismissible,
      loadingMessageIntervalMs: this.loadingMessageIntervalMs,
      suggestions: parsedSuggestions,
      welcomeMessage: this.welcomeMessage,
      placeholder: this.placeholder,
      timeoutMs: DEFAULT_TIMEOUT_MS,
      loadingMessages: this.loadingMessages,
    };
  }

  private _onSubmit(e: Event): void {
    const prompt = (e as CustomEvent<{ prompt: string }>).detail.prompt;
    void this._controller.submitPrompt(prompt);
  }

  private _onSuggestionClick(e: Event): void {
    const suggestion = (e as CustomEvent<{ suggestion: string }>).detail.suggestion;
    void this._controller.submitPrompt(suggestion);
  }

  private _onExplainToggle(e: Event): void {
    const active = (e as CustomEvent<{ active: boolean }>).detail.active;
    if (active !== this._controller.state.explainPaneOpen) {
      this._controller.toggleExplain();
    }
  }

  private _onClose(): void {
    this.dispatchEvent(new CustomEvent('close', { bubbles: true, composed: true }));
  }

  private _onPanelExplainChange(e: Event): void {
    e.stopPropagation();
    const checked = (e.target as HTMLInputElement).checked;
    if (checked !== this._controller.state.explainPaneOpen) {
      this._controller.toggleExplain();
    }
  }

  /* Shared chat body used by both views */
  private _renderChatBody() {
    const state = this._controller.state;
    const config = state.config;
    const showEmpty = state.messages.length === 0;

    return html`
      ${showEmpty
        ? html`<ai-chat-empty-state
            welcome-message=${config.welcomeMessage}
            .suggestions=${config.suggestions}
            @suggestion-click=${this._onSuggestionClick}
          ></ai-chat-empty-state>`
        : html`<ai-chat-message-list
            .messages=${state.messages}
            ?explain-active=${state.explainPaneOpen}
            .config=${config}
          ></ai-chat-message-list>`}

      <ai-chat-input-bar
        ?loading=${state.isLoading}
        placeholder=${config.placeholder}
        @submit=${this._onSubmit}
      ></ai-chat-input-bar>
    `;
  }

  /* Panel title bar for chat-view */
  private _renderPanelTitlebar() {
    const { explainPaneOpen } = this._controller.state;
    const isMin = this._panelState === 'minimized';
    const isMax = this._panelState === 'maximized';

    return html`
      <div
        class="panel-titlebar ${isMin ? 'is-minimized' : ''}"
        @click=${isMin ? () => { this._panelState = 'open'; } : undefined}
      >
        <span class="panel-icon" aria-hidden="true">${iconChat()}</span>

        <div class="panel-title-area">
          <span class="panel-title">Analytics AI</span>
          ${!isMin ? html`<span class="panel-subtitle">Ask me about your data</span>` : null}
        </div>

        ${!isMin && EXPLAIN_MODE_ENABLED ? html`
          <label class="explain-chip" title="Toggle explain mode"
            @click=${(e: Event) => e.stopPropagation()}>
            ${iconSettings()}
            <span class="mini-switch">
              <input
                type="checkbox"
                role="switch"
                aria-label="Toggle explain mode"
                .checked=${explainPaneOpen}
                @change=${this._onPanelExplainChange}
              />
              <span class="mini-slider"></span>
            </span>
          </label>
          <div class="panel-sep"></div>
        ` : null}

        <div class="panel-controls" @click=${(e: Event) => e.stopPropagation()}>
          ${isMin ? html`
            <button class="panel-btn" aria-label="Restore" title="Restore"
              @click=${() => { this._panelState = 'open'; }}>
              ${iconMaximize()}
            </button>
          ` : html`
            <button class="panel-btn" aria-label="Minimize" title="Minimize"
              @click=${() => { this._panelState = 'minimized'; }}>
              ${iconMinimize()}
            </button>
            <button class="panel-btn"
              aria-label=${isMax ? 'Restore' : 'Maximize'}
              title=${isMax ? 'Restore' : 'Maximize'}
              @click=${() => { this._panelState = isMax ? 'open' : 'maximized'; }}>
              ${isMax ? iconRestore() : iconMaximize()}
            </button>
          `}
          <button class="panel-btn close-btn" aria-label="Close" title="Close"
            @click=${() => { this._panelState = 'closed'; }}>
            ${iconClose()}
          </button>
        </div>
      </div>
    `;
  }

  render() {
    return this.integrationView === 'chat-view'
      ? this._renderChatView()
      : this._renderFullView();
  }

  private _renderFullView() {
    const state = this._controller.state;
    const config = state.config;
    const showEmpty = state.messages.length === 0;

    return html`
      <ai-chat-header
        ?dismissible=${config.dismissible}
        ?explain-active=${state.explainPaneOpen}
        @explain-toggle=${this._onExplainToggle}
        @close=${this._onClose}
      ></ai-chat-header>

      <div class="chat-main">
        ${showEmpty
          ? html`<ai-chat-empty-state
              welcome-message=${config.welcomeMessage}
              .suggestions=${config.suggestions}
              @suggestion-click=${this._onSuggestionClick}
            ></ai-chat-empty-state>`
          : html`<ai-chat-message-list
              .messages=${state.messages}
              ?explain-active=${state.explainPaneOpen}
              .config=${config}
            ></ai-chat-message-list>`}

        <ai-chat-input-bar
          ?loading=${state.isLoading}
          placeholder=${config.placeholder}
          @submit=${this._onSubmit}
        ></ai-chat-input-bar>
      </div>
    `;
  }

  private _renderChatView() {
    if (this._panelState === 'closed') {
      return html`
        <button
          class="fab"
          aria-label="Open Analytics AI"
          title="Analytics AI"
          @click=${() => { this._panelState = 'open'; }}
        >
          ${iconChat()}
        </button>
      `;
    }

    return html`
      <div class="chat-panel ${this._panelState}" role="dialog" aria-label="Analytics AI chat">
        ${this._renderPanelTitlebar()}
        ${this._panelState !== 'minimized' ? html`
          <div class="panel-body">
            ${this._renderChatBody()}
          </div>
        ` : null}
      </div>
    `;
  }
}

declare global {
  interface HTMLElementTagNameMap {
    'ai-analytics-chat': AiAnalyticsChat;
  }
}
