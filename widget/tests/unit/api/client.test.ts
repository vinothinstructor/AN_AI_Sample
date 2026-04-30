import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { askApi } from '../../../src/api/client';
import { AuthExpiredError, ApiError, NetworkError, TimeoutError } from '../../../src/api/errors';

const BASE_OPTIONS = {
  baseUrl: 'http://localhost:8001',
  authToken: 'test-token',
  timeoutMs: 5000,
};

const VALID_RESPONSE = {
  type: 'data',
  data: null,
  chart_spec: null,
  chart_type: null,
  summary: null,
  assumptions: [],
  sql: null,
  content: null,
  request_id: 'req-001',
  model_used: null,
  timings: null,
  notes: [],
};

describe('askApi', () => {
  let fetchMock: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    fetchMock = vi.fn();
    global.fetch = fetchMock;
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('sends correct request headers and body', async () => {
    fetchMock.mockResolvedValueOnce({
      ok: true,
      status: 200,
      headers: { get: () => null },
      json: async () => VALID_RESPONSE,
    });

    await askApi({ prompt: 'test', conversation_id: 'conv-1' }, BASE_OPTIONS);

    expect(fetchMock).toHaveBeenCalledOnce();
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe('http://localhost:8001/api/v1/ask');
    expect(init.method).toBe('POST');
    const headers = init.headers as Record<string, string>;
    expect(headers['Authorization']).toBe('Bearer test-token');
    expect(headers['Content-Type']).toBe('application/json');
    const body = JSON.parse(init.body as string) as { prompt: string; conversation_id: string };
    expect(body.prompt).toBe('test');
    expect(body.conversation_id).toBe('conv-1');
  });

  it('returns parsed response on 200', async () => {
    fetchMock.mockResolvedValueOnce({
      ok: true,
      status: 200,
      headers: { get: () => null },
      json: async () => VALID_RESPONSE,
    });

    const result = await askApi({ prompt: 'test' }, BASE_OPTIONS);
    expect(result.type).toBe('data');
    expect(result.request_id).toBe('req-001');
  });

  it('throws AuthExpiredError on 401', async () => {
    fetchMock.mockResolvedValueOnce({
      ok: false,
      status: 401,
      headers: { get: () => 'req-401' },
      json: async () => ({ detail: 'Unauthorized' }),
    });

    await expect(askApi({ prompt: 'test' }, BASE_OPTIONS)).rejects.toThrow(AuthExpiredError);
  });

  it('throws ApiError on 500 with detail message', async () => {
    fetchMock.mockResolvedValueOnce({
      ok: false,
      status: 500,
      headers: { get: () => null },
      json: async () => ({ detail: 'Internal server error' }),
    });

    await expect(askApi({ prompt: 'test' }, BASE_OPTIONS)).rejects.toMatchObject({
      name: 'ApiError',
      status: 500,
      message: 'Internal server error',
    });
  });

  it('throws ApiError with generic message when body has no detail', async () => {
    fetchMock.mockResolvedValueOnce({
      ok: false,
      status: 503,
      headers: { get: () => null },
      json: async () => ({}),
    });

    await expect(askApi({ prompt: 'test' }, BASE_OPTIONS)).rejects.toMatchObject({
      name: 'ApiError',
      status: 503,
    });
  });

  it('throws NetworkError on fetch TypeError (network failure)', async () => {
    fetchMock.mockRejectedValueOnce(new TypeError('Failed to fetch'));

    await expect(askApi({ prompt: 'test' }, BASE_OPTIONS)).rejects.toThrow(NetworkError);
  });

  it('throws TimeoutError when AbortController aborts due to timeout', async () => {
    fetchMock.mockImplementationOnce(
      (_url: string, init: RequestInit) =>
        new Promise((_, reject) => {
          if (init.signal) {
            init.signal.addEventListener('abort', () => {
              const err = new DOMException('Aborted', 'AbortError');
              reject(err);
            });
          }
        }),
    );

    await expect(
      askApi({ prompt: 'test' }, { ...BASE_OPTIONS, timeoutMs: 10 }),
    ).rejects.toThrow(TimeoutError);
  }, 2000);

  it('throws NetworkError when user-supplied signal aborts', async () => {
    const controller = new AbortController();
    fetchMock.mockImplementationOnce(
      (_url: string, init: RequestInit) =>
        new Promise((_, reject) => {
          if (init.signal) {
            init.signal.addEventListener('abort', () => {
              reject(new DOMException('Aborted', 'AbortError'));
            });
          }
          controller.abort();
        }),
    );

    await expect(
      askApi({ prompt: 'test' }, BASE_OPTIONS, controller.signal),
    ).rejects.toThrow(NetworkError);
  });
});
