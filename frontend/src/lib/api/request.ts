import { notFound } from "next/navigation";

const API_BASE =
    process.env.INTERNAL_API_BASE ?? process.env.NEXT_PUBLIC_API_BASE;

if (!API_BASE) {
    console.log("process.env", process.env);
    throw new Error("No API_BASE set");
}

const CROMPER_BASE =
    process.env.INTERNAL_CROMPER_BASE ?? process.env.NEXT_PUBLIC_API_BASE;

type Json = any;

export const RATE_LIMIT_EVENT = "api:rate-limit";

const commonOpts: RequestInit = {
    credentials: "include",
    cache: "reload",
    headers: {
        Accept: "application/json",
    },
};

export class ResponseError extends Error {
    status: number;
    json: Json;
    code: string;

    constructor(response: Response, json: Json) {
        super(`Server responded with HTTP status code ${response.status}`);

        this.status = response.status;
        this.json = json;
        this.code = json.code;
        this.message = json?.detail;
        this.name = "ResponseError";
    }
}

/** A background read can keep its current data when the 429 toast is shown. */
export function ignoreRateLimit(error: unknown): undefined {
    if (!(error instanceof ResponseError && error.status === 429)) throw error;
}

export class RequestFailedError extends Error {
    constructor(message: string, url: string) {
        super(`${message} (occurred when fetching ${url})`);
        this.name = "RequestFailedError";
    }
}

export class CompilerServiceUnavailableError extends RequestFailedError {
    constructor(message: string, url: string) {
        super(message, url);
        this.name = "CompilerServiceUnavailableError";
    }
}

function isCromperUrl(url: string) {
    if (url.startsWith("/platform")) return true;
    if (url.startsWith("/compiler")) return true;
    if (url.startsWith("/library")) return true;
    return false;
}

export function normalizeUrl(url: string) {
    if (url.startsWith("/")) {
        url = (isCromperUrl(url) ? CROMPER_BASE : API_BASE) + url;
    }
    return url;
}

export async function errorHandledFetchJson(url: string, init?: RequestInit) {
    let response: Response;

    const cromperRequest = isCromperUrl(url);
    url = normalizeUrl(url);

    try {
        response = await fetch(url, init);
    } catch (error) {
        if (error instanceof TypeError) {
            const ErrorType = cromperRequest
                ? CompilerServiceUnavailableError
                : RequestFailedError;
            throw new ErrorType(error.message, url);
        }

        throw error;
    }

    if (response.status === 429) {
        if (typeof window !== "undefined") {
            window.dispatchEvent(new Event(RATE_LIMIT_EVENT));
        }
        throw new ResponseError(response, { detail: "Too many requests" });
    }

    try {
        if (response.status === 502) {
            // We've received a "Gateway Unavailable" message from nginx.
            // The backend's down.
            throw new RequestFailedError("Backend gateway unavailable", url);
        }
        if (response.headers.get("X-Backend-Down") === "true") {
            // In order to prevent Cloudflare returning HTML when the backend
            // is unavailable, we return 200 with a custom header.
            throw new RequestFailedError("Backend is currently down", url);
        }

        if (!response.ok) {
            throw new ResponseError(response, await response.json());
        }

        if (response.status === 204) {
            return null;
        }

        return await response.json();
    } catch (error) {
        if (error instanceof SyntaxError) {
            // Cloudflare will return HTML page if the backend is completely
            // unreachable, so handle this gracefully.
            throw new RequestFailedError("Failed to parse JSON response", url);
        }

        throw error;
    }
}

export async function get(url: string) {
    console.info("GET", normalizeUrl(url));
    return await errorHandledFetchJson(url, {
        ...commonOpts,
        cache: "no-cache",
    });
}

export async function getPublic(url: string) {
    console.info("GET public", normalizeUrl(url));
    return await errorHandledFetchJson(url, {
        ...commonOpts,
        credentials: "omit",
        cache: "default",
    });
}

export async function post(
    url: string,
    data: Json | FormData,
    method = "POST",
) {
    console.info(method, normalizeUrl(url), data);

    let body: string | FormData;
    if (data instanceof FormData) {
        body = data;
    } else {
        body = JSON.stringify(data);
    }

    return await errorHandledFetchJson(url, {
        ...commonOpts,
        method,
        body,
        headers:
            body instanceof FormData
                ? {}
                : {
                      "Content-Type": "application/json",
                  },
    });
}

export async function patch(url: string, data: Json | FormData) {
    return await post(url, data, "PATCH");
}

export async function delete_(url: string, json: Json) {
    return await post(url, json, "DELETE");
}

export async function put(url: string, json: Json) {
    return await post(url, json, "PUT");
}

/** Pass to Promise.catch to bubble 404 errors to the router */
export async function bubbleNotFound(error: any) {
    if (error instanceof ResponseError && error.status === 404) {
        notFound();
    }

    return Promise.reject(error);
}
