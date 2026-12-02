export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly code = "error",
    readonly requestId?: string,
  ) {
    super(message);
    this.name = "ApiError";
  }

  get isUnauthorized(): boolean {
    return this.status === 401;
  }
}

/** Turn a failed fetch Response into an ApiError using the backend's error envelope. */
export async function toApiError(res: Response): Promise<ApiError> {
  try {
    const body = (await res.json()) as {
      error?: { code?: string; message?: string; request_id?: string };
      detail?: unknown;
    };
    if (body.error?.message) {
      return new ApiError(body.error.message, res.status, body.error.code, body.error.request_id);
    }
    if (Array.isArray(body.detail)) {
      return new ApiError("Please check the details you entered.", res.status, "validation_error");
    }
  } catch {
    // not JSON: fall through
  }
  return new ApiError(friendlyStatus(res.status), res.status);
}

export function friendlyStatus(status: number): string {
  if (status === 401) return "Please sign in to continue.";
  if (status === 404) return "We couldn't find that.";
  if (status === 429) return "You're going a bit fast. Try again in a minute.";
  if (status >= 500) return "Something went wrong on our side. Please try again.";
  return "Request failed.";
}
