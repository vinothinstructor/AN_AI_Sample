import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import '../../../src/components/messages/ai-loading-message';
import type { AiChatLoadingMessage } from '../../../src/components/messages/ai-loading-message';

const LOADING_MESSAGES = [
  'Understanding your question...',
  'Looking at your data...',
  'Generating SQL query...',
  'Running the query...',
  'Almost there...',
];

function makeMessage(index = 0) {
  return {
    id: 'loading-1',
    kind: 'loading' as const,
    for: 'user-1',
    startedAt: new Date(),
    messageIndex: index,
  };
}

describe('AiChatLoadingMessage', () => {
  it('renders the first loading message by default', async () => {
    const el = document.createElement('ai-chat-loading-message') as AiChatLoadingMessage;
    el.message = makeMessage(0);
    el.loadingMessages = LOADING_MESSAGES;
    document.body.appendChild(el);
    await el.updateComplete;

    const text = el.shadowRoot?.textContent ?? '';
    expect(text).toContain('Understanding your question...');
    el.remove();
  });

  it('renders the current message at given index', async () => {
    const el = document.createElement('ai-chat-loading-message') as AiChatLoadingMessage;
    el.message = makeMessage(2);
    el.loadingMessages = LOADING_MESSAGES;
    document.body.appendChild(el);
    await el.updateComplete;

    const text = el.shadowRoot?.textContent ?? '';
    expect(text).toContain('Generating SQL query...');
    el.remove();
  });

  it('shows last message when index exceeds array length', async () => {
    const el = document.createElement('ai-chat-loading-message') as AiChatLoadingMessage;
    el.message = makeMessage(100);
    el.loadingMessages = LOADING_MESSAGES;
    document.body.appendChild(el);
    await el.updateComplete;

    const text = el.shadowRoot?.textContent ?? '';
    expect(text).toContain('Almost there...');
    el.remove();
  });

  it('renders three animated dots', async () => {
    const el = document.createElement('ai-chat-loading-message') as AiChatLoadingMessage;
    el.message = makeMessage(0);
    el.loadingMessages = LOADING_MESSAGES;
    document.body.appendChild(el);
    await el.updateComplete;

    const dots = el.shadowRoot?.querySelectorAll('.dot') ?? [];
    expect(dots.length).toBe(3);
    el.remove();
  });

  it('renders skeleton block', async () => {
    const el = document.createElement('ai-chat-loading-message') as AiChatLoadingMessage;
    el.message = makeMessage(0);
    el.loadingMessages = LOADING_MESSAGES;
    document.body.appendChild(el);
    await el.updateComplete;

    const skeleton = el.shadowRoot?.querySelector('.skeleton');
    expect(skeleton).not.toBeNull();
    el.remove();
  });

  it('falls back to Loading... when messages array is empty', async () => {
    const el = document.createElement('ai-chat-loading-message') as AiChatLoadingMessage;
    el.message = makeMessage(0);
    el.loadingMessages = [];
    document.body.appendChild(el);
    await el.updateComplete;

    const text = el.shadowRoot?.textContent ?? '';
    expect(text).toContain('Loading...');
    el.remove();
  });
});
