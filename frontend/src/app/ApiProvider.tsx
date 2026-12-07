"use client";

import { useEffect, useState } from "react";
import { type Middleware, SWRConfig } from "swr";
import { RATE_LIMIT_EVENT, ResponseError } from "../lib/api/request";

const handleRateLimit: Middleware = (useSWRNext) => (key, fetcher, config) => {
    const result = useSWRNext(key, fetcher, config);
    if (result.error instanceof ResponseError && result.error.status === 429) {
        // Keep showing cached or fallback data while SWR retries.
        return { ...result, error: undefined };
    }
    return result;
};

export default function ApiProvider({
    children,
}: {
    children: React.ReactNode;
}) {
    const [visible, setVisible] = useState(false);

    useEffect(() => {
        let timeout: number;
        const showNotice = () => {
            setVisible(true);
            window.clearTimeout(timeout);
            timeout = window.setTimeout(() => setVisible(false), 5000);
        };
        window.addEventListener(RATE_LIMIT_EVENT, showNotice);
        return () => {
            window.removeEventListener(RATE_LIMIT_EVENT, showNotice);
            window.clearTimeout(timeout);
        };
    }, []);

    return (
        <>
            <SWRConfig value={{ use: [handleRateLimit] }}>{children}</SWRConfig>
            <div
                role="status"
                className="pointer-events-none fixed inset-x-4 bottom-4 z-50 flex justify-center"
            >
                {visible && (
                    <span className="rounded-md border border-amber-8 bg-amber-3 px-4 py-2 text-amber-12 text-sm shadow-lg">
                        You are being rate limited. Try again in a moment...
                    </span>
                )}
            </div>
        </>
    );
}
