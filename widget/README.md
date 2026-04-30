# AI Analytics Chat Widget

A framework-agnostic Web Component that embeds a conversational AI analytics interface into any web application via a single `<script>` tag. Built with Lit 3, ECharts, and Shadow DOM — zero framework dependencies for the host page.

---

## Table of Contents

- [Integration modes](#integration-modes)
- [Quick start](#quick-start)
- [Attribute reference](#attribute-reference)
- [JavaScript properties](#javascript-properties)
- [Custom events](#custom-events)
- [CSS theming](#css-theming)
- [Client-side behaviour](#client-side-behaviour)
- [Build and development](#build-and-development)
- [Running locally](#running-locally)
- [Browser support](#browser-support)

---

## Integration modes

The widget supports two layouts controlled by the `integration-view` attribute.

### `chat-view` — Floating chatbot (default for assistants)

A FAB (floating action button) fixed to the bottom-right of the screen. Clicking it opens a popup panel. Users can minimise, maximise, or close the panel. Ideal for adding AI assistance on top of an existing page without dedicating screen space.

```
┌─────────────────────────┐
│   Your existing page    │
│                         │          ╔══════════════╗
│                         │          ║ Analytics AI ║  ← popup panel
│                         │          ║              ║
│                         │          ║   [chat]     ║
│                         │          ╚══════════════╝
└─────────────────────────┘                  💬  ← FAB
```

### `full-view` — Embedded full-page widget

The widget expands to fill its container (100% width and height). Embed it inside a dedicated page or tab. Best when the AI interface is a first-class feature rather than a side tool.

```
┌──────────────────────────────────────┐
│  Header / nav                        │
├──────────────────────────────────────┤
│                                      │
│   ┌──────────────────────────────┐   │
│   │  Analytics AI (full widget)  │   │
│   │  [messages]                  │   │
│   │  [input bar]                 │   │
│   └──────────────────────────────┘   │
│                                      │
└──────────────────────────────────────┘
```

---

## Quick start

### 1. Include the script

Copy the built bundle next to your HTML and add one script tag:

```html
<script src="/ai-chat-widget.explain.min.js"></script>
```

### 2. Add the element

**Chat-view (floating):**

```html
<ai-analytics-chat
  api-url="https://your-backend.com"
  auth-token="YOUR_JWT_TOKEN"
  integration-view="chat-view"
  suggestions='["How many patients enrolled this month?", "Show adverse events by treatment arm"]'
  placeholder="Ask about your trial data...">
</ai-analytics-chat>
```

**Full-view (embedded):**

```html
<!-- Give the container a defined height so the widget can fill it -->
<div style="height: calc(100vh - 120px);">
  <ai-analytics-chat
    api-url="https://your-backend.com"
    auth-token="YOUR_JWT_TOKEN"
    integration-view="full-view"
    suggestions='["How many patients enrolled this month?", "Show adverse events by treatment arm"]'
    placeholder="Ask about your trial data...">
  </ai-analytics-chat>
</div>
```

See `examples/plain-html-example.html` (chat-view) and `examples/full-view-example.html` (full-view) for complete working demos.

---

## Attribute reference

All attributes can be set in HTML or updated at any time via `element.setAttribute(...)`.

| Attribute | Type | Required | Default | Description |
|---|---|---|---|---|
| `api-url` | `string` | **Yes** | — | Base URL of the analytics backend (e.g. `https://api.yourco.com`). The widget calls `POST {api-url}/api/v1/ask`. |
| `auth-token` | `string` | **Yes** | — | JWT Bearer token sent in the `Authorization` header on every request. Rotate via `auth-expired` event. |
| `integration-view` | `"full-view" \| "chat-view"` | No | `"full-view"` | Layout mode. `full-view` fills its container; `chat-view` renders a floating FAB + popup panel. |
| `theme` | `"light" \| "dark" \| "auto"` | No | `"auto"` | Colour scheme. `auto` follows the OS `prefers-color-scheme` setting automatically. |
| `conversation-id` | `string` | No | auto UUID | Passed through to the backend on every request. Auto-generated per page load if omitted. Set explicitly to resume a prior conversation. |
| `welcome-message` | `string` | No | `"Your data, ready to answer.\nAsk me anything about your analytics."` | Heading shown on the empty state before any messages. Supports `\n` line breaks. |
| `placeholder` | `string` | No | `"Ask about revenue, trends, customers..."` | Placeholder text inside the input box. |
| `suggestions` | JSON string | No | `[]` | Array of suggested prompts shown as pill chips on the empty state. Must be a valid JSON array string. |
| `loading-message-interval-ms` | `number` | No | `2000` | How often (in ms) the loading status message cycles while waiting for the API response. |
| `dismissible` | boolean flag | No | `false` | When present, shows a close (×) button in the full-view header. Fires the `close` event when clicked. Only applies to `full-view`. |

### Examples

```html
<!-- Minimal -->
<ai-analytics-chat
  api-url="https://api.yourco.com"
  auth-token="eyJ...">
</ai-analytics-chat>

<!-- Chat-view with suggestions -->
<ai-analytics-chat
  api-url="https://api.yourco.com"
  auth-token="eyJ..."
  integration-view="chat-view"
  theme="light"
  suggestions='["Monthly enrollment trend", "Adverse events by arm", "Which study is behind schedule?"]'
  placeholder="Ask about your trial data...">
</ai-analytics-chat>

<!-- Full-view, dark theme, dismissible -->
<ai-analytics-chat
  api-url="https://api.yourco.com"
  auth-token="eyJ..."
  integration-view="full-view"
  theme="dark"
  dismissible
  welcome-message="Welcome. Ask me anything about your clinical data."
  loading-message-interval-ms="3000">
</ai-analytics-chat>
```

---

## JavaScript properties

Some values are too complex to pass as HTML attributes. Set them directly on the element as JavaScript properties.

```javascript
const widget = document.getElementById('my-widget');

// Suggestion prompts (alternative to the suggestions attribute)
widget.suggestions = [
  'How many patients enrolled this month?',
  'Show adverse events by treatment arm',
  'Which study is behind schedule?',
];

// Override the cycling loading messages shown while the API responds
widget.loadingMessages = [
  'Understanding your question...',
  'Generating SQL query...',
  'Running the query...',
  'Building your chart...',
];
```

### Default loading messages

If you do not set `loadingMessages`, the widget cycles through these:

```
Understanding your question...
Looking at your data...
Generating SQL query...
Running the query...
Processing results...
Analysing the data...
Choosing the best visualisation...
Building your chart...
Putting it together...
Almost there...
```

---

## Custom events

The widget dispatches these DOM events (`bubbles: true, composed: true` — they cross the Shadow DOM boundary).

| Event | Detail payload | When fired |
|---|---|---|
| `query-sent` | `{ prompt: string, conversation_id: string }` | User submits a question (before the API responds) |
| `response-received` | `{ response: AskResponse, prompt: string }` | API returns a successful result |
| `auth-expired` | _(none)_ | API returns HTTP 401. Update `auth-token` to resume. |
| `error` | `{ error: Error, prompt: string }` | Network error, timeout, or unexpected API failure |
| `close` | _(none)_ | Close button clicked (only when `dismissible` is set, full-view only) |

### Handling token expiry

```javascript
const widget = document.getElementById('my-widget');

widget.addEventListener('auth-expired', async () => {
  const newToken = await myApp.refreshToken();
  widget.setAttribute('auth-token', newToken);
});
```

### Logging queries and responses

```javascript
widget.addEventListener('query-sent', (e) => {
  console.log('User asked:', e.detail.prompt);
});

widget.addEventListener('response-received', (e) => {
  console.log('API responded:', e.detail.response);
});

widget.addEventListener('error', (e) => {
  myApp.errorReporter.capture(e.detail.error);
});
```

---

## CSS theming

The widget exposes CSS custom properties. Set them on the `ai-analytics-chat` element (they pierce the Shadow DOM via inheritance).

```css
ai-analytics-chat {
  --ai-chat-accent: #006633;           /* primary colour for buttons, labels */
  --ai-chat-font: 'Inter', system-ui;  /* font family throughout */
  --ai-chat-border-radius: 8px;        /* card corner radius */
  --ai-chart-height: 300px;            /* height of chart canvases */
}
```

### Full token reference

| Token | Light default | Dark default | Description |
|---|---|---|---|
| `--ai-chat-bg` | `#ffffff` | `#0f172a` | Widget background |
| `--ai-chat-surface` | `#f8f9fa` | `#1e293b` | Card / surface background |
| `--ai-chat-surface-hover` | `#f0f1f3` | `#293548` | Surface hover state |
| `--ai-chat-text` | `#1a1a2e` | `#f1f5f9` | Primary text colour |
| `--ai-chat-text-muted` | `#6b7280` | `#94a3b8` | Secondary / muted text |
| `--ai-chat-accent` | `#2563eb` | `#3b82f6` | Primary accent (buttons, highlights) |
| `--ai-chat-accent-text` | `#ffffff` | `#ffffff` | Text rendered on accent backgrounds |
| `--ai-chat-accent-bg` | `#eff6ff` | `#1e3a5f` | Accent tint for backgrounds |
| `--ai-chat-border` | `#e5e7eb` | `#334155` | Border colour |
| `--ai-chat-error` | `#dc2626` | `#f87171` | Error state colour |
| `--ai-chat-error-bg` | `#fef2f2` | `#450a0a` | Error background tint |
| `--ai-chat-warning` | `#d97706` | `#fbbf24` | Warning / out-of-scope colour |
| `--ai-chat-warning-bg` | `#fffbeb` | `#431407` | Warning background tint |
| `--ai-chat-success` | `#16a34a` | `#4ade80` | Success state colour |
| `--ai-chat-font` | `system-ui` | `system-ui` | Font family |
| `--ai-chat-font-mono` | `SF Mono, Fira Code, Consolas` | same | Monospace font (SQL pane) |
| `--ai-chat-border-radius` | `12px` | `12px` | Card border radius |
| `--ai-chat-spacing` | `16px` | `16px` | Base spacing unit |
| `--ai-chart-height` | `360px` | `360px` | Height of each chart canvas |
| `--ai-chat-max-height` | `700px` | `700px` | Max height of the widget (full-view) |

---

## Client-side behaviour

These are handled entirely in the browser — no API call is made.

### Greeting detection

If the user types a greeting (hi, hello, hey, good morning, thanks, bye, etc.), the widget responds immediately without calling the backend:

> "Hi there! I'm Analytics AI — your assistant for exploring clinical trial data. You can ask me about patient enrollment, treatment outcomes, adverse events, study timelines, cohort comparisons, and more. What would you like to explore?"

To change this response, edit `src/utils/greeting.ts` → `GREETING_RESPONSE`.

### Out-of-scope questions

If the backend returns `{ "type": "error", "error": "validation_error" }`, the widget displays a friendly in-scope guidance message instead of a raw error:

> "Analytics AI is purpose-built to answer questions about your clinical trial data. I can help with things like patient demographics, treatment efficacy, adverse event summaries, enrollment trends, and study metrics — but I'm not able to answer general knowledge questions. Try asking something specific to your trial data."

To change this response, edit `src/utils/greeting.ts` → `OUT_OF_SCOPE_RESPONSE`.

---

## Build and development

```bash
# Install dependencies
pnpm install

# Dev server with hot reload (http://localhost:3000)
pnpm dev

# Dev server with Explain mode (SQL / timing pane visible)
pnpm dev:explain

# Build all targets
pnpm build

# Build individual targets
pnpm build:min        # minified production bundle (no Explain pane)
pnpm build:explain    # minified bundle with Explain pane included
pnpm build:umd        # unminified UMD (useful for debugging)
pnpm build:esm        # ESM module for bundler consumers

# Tests
pnpm test             # unit tests (Vitest)
pnpm test:watch       # unit tests in watch mode
pnpm test:e2e         # end-to-end tests (Playwright, requires mock server)

# Code quality
pnpm typecheck        # TypeScript type check
pnpm lint             # ESLint + Prettier check
pnpm lint:fix         # Auto-fix lint and formatting issues
```

### Build outputs

| File | When to use |
|---|---|
| `ai-chat-widget.min.js` | Production — no Explain pane |
| `ai-chat-widget.explain.min.js` | Production — Explain pane (SQL, timings) visible |
| `ai-chat-widget.umd.js` | Debugging — readable source |
| `ai-chat-widget.esm.js` | Bundler / npm consumers |

---

## Running locally

```bash
# 1. Build the bundle
pnpm build:explain

# 2. Copy it next to the example HTML
cp dist/ai-chat-widget.explain.min.js examples/

# 3. Serve the examples folder
cd examples
npx serve .

# 4. Open in browser
# Chat-view demo:  http://localhost:3000/plain-html-example.html
# Full-view demo:  http://localhost:3000/full-view-example.html
```

The script tag used in both example files is:
```html
<script src="/ai-chat-widget.explain.min.js"></script>
```

> **Note:** Point `api-url` at your running backend and supply a valid `auth-token`. With no backend, the widget will show a network error message in the chat for every query.

---

## Browser support

Evergreen Chrome, Firefox, Safari, and Edge (last 2 major versions). No IE11. No polyfills are included in the bundle — the host page is responsible for any polyfills it requires.
