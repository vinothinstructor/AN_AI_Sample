# Phase 5 Handoff — AI Analytics Chat Widget

## What was built

Phase 5 delivers a production-ready, framework-agnostic Web Component that embeds a conversational AI analytics UI into any host application via a single `<script>` tag. The widget connects to the Phase 4 backend (`POST /api/v1/ask`) and renders ECharts visualisations, HTML tables, KPI cards, SQL viewers, loading skeletons, and error states.

---

## Custom events emitted

All events are `bubbles: true, composed: true` and propagate out of the Shadow DOM.

| Event | Payload (`event.detail`) | When |
|---|---|---|
| `query-sent` | `{ prompt: string, conversation_id: string }` | User submits a question |
| `response-received` | `{ response: AskResponse, prompt: string }` | API returns successfully |
| `auth-expired` | `{}` | API returns HTTP 401 |
| `error` | `{ error: Error, prompt: string }` | Network, timeout, or 5xx error |
| `close` | `{}` | Close button clicked (only when `dismissible` attribute is set) |

---

## CSS custom properties with defaults

See `src/styles/shared.ts` and `README.md` for the full table. Key tokens:

| Token | Light default | Dark default |
|---|---|---|
| `--ai-chat-bg` | `#ffffff` | `#0f172a` |
| `--ai-chat-surface` | `#f8f9fa` | `#1e293b` |
| `--ai-chat-text` | `#1a1a2e` | `#f1f5f9` |
| `--ai-chat-accent` | `#2563eb` | `#3b82f6` |
| `--ai-chat-border` | `#e5e7eb` | `#334155` |
| `--ai-chat-error` | `#dc2626` | `#f87171` |
| `--ai-chat-font` | `system-ui` | `system-ui` |
| `--ai-chat-font-mono` | `'SF Mono', 'Fira Code', Consolas` | same |
| `--ai-chart-height` | `360px` | `360px` |
| `--ai-chat-max-height` | `700px` | `700px` |

---

## HTML attributes

| Attribute | Type | Required | Default |
|---|---|---|---|
| `api-url` | string | **yes** | — |
| `auth-token` | string | **yes** | — |
| `conversation-id` | string | no | auto UUID |
| `theme` | `light \| dark \| auto` | no | `auto` |
| `dismissible` | boolean | no | `false` |
| `loading-message-interval-ms` | number | no | `5000` |
| `suggestions` | JSON string | no | `[]` |
| `welcome-message` | string | no | `"Hi! Ask me about your data."` |
| `placeholder` | string | no | `"Type your question..."` |

---

## Build commands and outputs

```bash
pnpm install          # install deps
pnpm build            # all four targets
pnpm build:min        # CDN production build (no explain)
pnpm build:explain    # CDN explain build
pnpm test             # unit tests (Vitest)
pnpm test:e2e         # E2E tests (Playwright)
pnpm typecheck        # tsc --noEmit
pnpm lint             # ESLint + Prettier
```

### Outputs

| File | Description |
|---|---|
| `dist/ai-chat-widget.umd.js` | Unminified UMD — for debugging |
| `dist/ai-chat-widget.esm.js` | ESM — for bundler consumers |
| `dist/ai-chat-widget.min.js` | Minified UMD, no explain mode |
| `dist/ai-chat-widget.explain.min.js` | Minified UMD, explain mode included |

---

## Bundle size report (targets)

| Target | Budget |
|---|---|
| `ai-chat-widget.min.js` gzipped | < 320 KB |
| `ai-chat-widget.explain.min.js` gzipped | < 330 KB |

---

## Known limitations

1. **Single-turn only** — no conversation history is sent to the backend. Multi-turn context is out of scope for Phase 5.
2. **No streaming** — the widget waits for the full response before rendering. Streaming requires backend support.
3. **In-memory only** — conversation state is lost on page refresh. LocalStorage persistence is out of scope.
4. **ECharts canvas sizing in Shadow DOM** — ResizeObserver triggers a re-render, but initial sizing may stutter slightly on some browsers when the widget is inside a flex container that hasn't reached its final size. Workaround: set an explicit `width` and `height` on the host element.
5. **Explain mode is build-time only** — there is no runtime flag. Production bundles produced with `build:min` contain zero explain mode code (verified by grep).

---

## Smoke-test checklist for deployed widget

Paste this into a verification doc when deploying against a real backend:

- [ ] Widget renders without console errors in Chrome, Firefox, Safari
- [ ] Empty state visible with configured suggestions
- [ ] Clicking suggestion auto-submits and shows loading state
- [ ] Loading messages cycle correctly (verify interval config)
- [ ] Chart renders for a data query (bar, line, or KPI)
- [ ] Table renders for a table query
- [ ] SQL viewer expands and Copy button copies to clipboard
- [ ] Summary text is visible below chart
- [ ] Notes appear with info icon when backend returns them
- [ ] Truncated badge appears when `data.truncated === true`
- [ ] Clarification message renders with lightbulb icon
- [ ] Error message renders with retry button; retry re-submits
- [ ] Auth-expired event fires when backend returns 401; host can update `auth-token` attribute
- [ ] Dark theme: widget switches with OS preference or explicit attribute
- [ ] Reduced motion OS setting: animations are instant
- [ ] Keyboard: Tab navigates input → send button → suggestions → header controls
- [ ] Send button aria-label present; close button aria-label present
- [ ] Production bundle does NOT contain "Explain mode" string:
      `grep "Explain mode" dist/ai-chat-widget.min.js` → 0 matches
- [ ] Explain bundle DOES contain it:
      `grep "Explain mode" dist/ai-chat-widget.explain.min.js` → 1+ matches
- [ ] Bundle size: `gzip -c dist/ai-chat-widget.min.js | wc -c` < 327680

---

## Phase 6 seams

- **Streaming** — when the backend adds streaming, the widget's `ChatStateController.submitPrompt` method is the single integration point. Replace `askApi` with a streaming client; update the loading message to transition into live content as tokens arrive.
- **Multi-turn history** — `AskRequest` already has a `conversation_id` field. Sending prior messages requires extending `AskRequest` with a `messages` array and updating `controller.ts` to accumulate them from `ChatState.messages`.
- **Chart correction** — users clicking "wrong chart" type can dispatch a `chart-correction` custom event. A new endpoint (Phase 6 backend seam) would take the correction and re-call the chart planner with the override appended.
- **Export** — the ECharts instance is accessible via `this._instance` on `AiEchartsRenderer`. A future `download-chart` button can call `instance.getDataURL({ type: 'png' })`.
- **Persistence** — `ChatState` is a plain object. Persisting it to `sessionStorage` requires adding a `serialize(state)` / `deserialize(raw)` pair in `chat-state.ts` and calling them in `controller.ts` on connect/disconnect.
