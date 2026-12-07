import { renderToStaticMarkup } from "react-dom/server";
import { SWRConfig } from "swr";
import useSWRImmutable from "swr/immutable";
import { afterEach, expect, it, vi } from "vitest";
import {
    errorHandledFetchJson,
    ignoreRateLimit,
    RATE_LIMIT_EVENT,
} from "../lib/api/request";
import ApiProvider from "./ApiProvider";

vi.hoisted(() => vi.stubEnv("INTERNAL_API_BASE", "http://backend/api"));
afterEach(() => vi.unstubAllGlobals());

function CurrentUser() {
    const { data, error } = useSWRImmutable<string>("/user");
    if (error) throw error;
    return <span>{data ?? "Loading"}</span>;
}

it.each([
    [
        429,
        '{"detail":"You are being rate-limited by the website owner."}',
        "Cached user",
    ],
    [429, "<html>Too many requests</html>", undefined],
    [403, '{"detail":"Forbidden"}', "Cached user"],
] as const)(
    "handles HTTP %i during a background read",
    async (status, body, data) => {
        const events = new EventTarget();
        const onRateLimit = vi.fn();
        events.addEventListener(RATE_LIMIT_EVENT, onRateLimit);
        vi.stubGlobal("window", events);
        const response = new Response(body, { status });
        const readBody = vi.spyOn(response, "json");
        vi.stubGlobal("fetch", vi.fn().mockResolvedValue(response));
        const request = errorHandledFetchJson("/user");
        const error = await request.catch((error) => error);
        expect(error.status).toBe(status);
        expect(readBody).toHaveBeenCalledTimes(status === 429 ? 0 : 1);
        expect(onRateLimit).toHaveBeenCalledTimes(status === 429 ? 1 : 0);
        const cache = new Map([["/user", { data, error }]]);
        const render = () =>
            renderToStaticMarkup(
                <SWRConfig value={{ provider: () => cache }}>
                    <ApiProvider>
                        <CurrentUser />
                    </ApiProvider>
                </SWRConfig>,
            );

        if (status === 429) {
            await expect(
                request.catch(ignoreRateLimit),
            ).resolves.toBeUndefined();
            expect(render()).toContain(`<span>${data ?? "Loading"}</span>`);
        } else {
            await expect(request.catch(ignoreRateLimit)).rejects.toBe(error);
            expect(render).toThrow("Forbidden");
        }
    },
);
