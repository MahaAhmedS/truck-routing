const API_ROOT = `${import.meta.env.VITE_API_BASE_URL ?? ''}/api/v1`;

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly fields: Record<string, string>;
  /** Set when the server expects a later attempt to work. */
  readonly retryAfterMs: number | null;

  constructor(
    status: number,
    code: string,
    message: string,
    fields: Record<string, string> = {},
    retryAfterMs: number | null = null,
  ) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.fields = fields;
    this.retryAfterMs = retryAfterMs;
  }
}

async function request<T>(path: string, init: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_ROOT}${path}`, init);
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error;
    throw new ApiError(0, 'offline', 'Can’t reach the server. Check your connection.');
  }
  if (response.ok) return (await response.json()) as T;

  const body = (await response.json().catch(() => null)) as {
    error?: { code: string; message: string; fields: Record<string, string> };
  } | null;
  if (body?.error) {
    const { code, message, fields } = body.error;
    const seconds = Number(response.headers.get('Retry-After'));
    throw new ApiError(
      response.status,
      code,
      message,
      fields,
      seconds > 0 ? seconds * 1000 : null,
    );
  }
  if (response.status === 404) {
    throw new ApiError(404, 'not_found', 'This page doesn’t exist.');
  }
  throw new ApiError(
    response.status,
    'error',
    'Something went wrong on the server. Try again.',
  );
}

export function getJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  return request<T>(path, { headers: { Accept: 'application/json' }, signal });
}

export function postJson<T>(path: string, body: unknown): Promise<T> {
  return request<T>(path, {
    method: 'POST',
    headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
}
