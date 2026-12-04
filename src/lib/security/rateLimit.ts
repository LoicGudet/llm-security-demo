import { RATE_LIMIT_MAX_REQUESTS, RATE_LIMIT_WINDOW_MS } from '$app/env/private';

const MAX = Number(RATE_LIMIT_MAX_REQUESTS) || 10;
const WINDOW_MS = Number(RATE_LIMIT_WINDOW_MS) || 60_000;

// Per-IP sliding window, in memory: correct for a single Node process only.
const buckets = new Map<string, number[]>();

export interface RateLimitResult {
	allowed: boolean;
	retryAfterSeconds: number;
	limit: number;
	windowSeconds: number;
}

export function checkRateLimit(clientId: string): RateLimitResult {
	const now = Date.now();
	const cutoff = now - WINDOW_MS;
	const recent = (buckets.get(clientId) ?? []).filter((t) => t > cutoff);

	const result = {
		limit: MAX,
		windowSeconds: WINDOW_MS / 1000
	};

	if (recent.length >= MAX) {
		const retryAfterMs = recent[0] + WINDOW_MS - now;
		buckets.set(clientId, recent);
		return {
			...result,
			allowed: false,
			retryAfterSeconds: Math.max(1, Math.ceil(retryAfterMs / 1000))
		};
	}

	recent.push(now);
	buckets.set(clientId, recent);
	return { ...result, allowed: true, retryAfterSeconds: 0 };
}
