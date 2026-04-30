import { AskRequest, AskResponse } from './types';
import { ApiError, AuthExpiredError, NetworkError, TimeoutError } from './errors';
import { getRandomMock } from './mock-data';
import { log } from '../utils/log';

export interface ApiClientOptions {
  baseUrl: string;
  authToken: string;
  timeoutMs?: number;
}

export async function askApi(
  request: AskRequest,
  options: ApiClientOptions,
  abortSignal?: AbortSignal,
): Promise<AskResponse> {
  const { baseUrl, authToken, timeoutMs = 60_000 } = options;

  const timeoutController = new AbortController();
  const timeoutId = setTimeout(() => timeoutController.abort(), timeoutMs);

  const combinedSignal = abortSignal
    ? mergeSignals(abortSignal, timeoutController.signal)
    : timeoutController.signal;

  try {
    const response = await fetch(`${baseUrl}/api/v1/ask`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${authToken}`,
        Accept: 'application/json',
      },
      body: JSON.stringify(request),
      signal: combinedSignal,
    });

    clearTimeout(timeoutId);

    const requestId = response.headers.get('X-Request-ID') ?? undefined;

    if (response.status === 401) {
      throw new AuthExpiredError(requestId);
    }

    if (!response.ok) {
      let message = `HTTP ${response.status}`;
      try {
        const body = (await response.json()) as { detail?: string };
        if (typeof body.detail === 'string') {
          message = body.detail;
        }
      } catch {
        // ignore parse errors, keep default message
      }
      throw new ApiError(message, response.status, requestId);
    }

    const data = (await response.json()) as AskResponse;
    log.debug('API response', data);
    return data;
  } catch (err) {
    clearTimeout(timeoutId);

    if (err instanceof ApiError) {
      throw err;
    }

    if (err instanceof DOMException && err.name === 'AbortError') {
      if (timeoutController.signal.aborted) {
        throw new TimeoutError(timeoutMs);
      }
      throw new NetworkError('Request was aborted');
    }

    if (err instanceof TypeError) {
      throw new NetworkError(err.message);
    }

    throw err;
  }
}

export async function askApiWithMockFallback(
  request: AskRequest,
  options: ApiClientOptions,
  abortSignal?: AbortSignal,
): Promise<AskResponse> {
  try {
    return await askApi(request, options, abortSignal);
  } catch (err) {
    // Don't mock auth errors — surface them so the token-refresh flow still works
    if (err instanceof AuthExpiredError) throw err;

    log.warn('API unavailable — using mock response', err);
    await new Promise((r) => setTimeout(r, 600)); // simulate network delay
    return getRandomMock();
  }
}

function mergeSignals(...signals: AbortSignal[]): AbortSignal {
  const controller = new AbortController();
  for (const signal of signals) {
    if (signal.aborted) {
      controller.abort();
      return controller.signal;
    }
    signal.addEventListener('abort', () => controller.abort(), { once: true });
  }
  return controller.signal;
}
