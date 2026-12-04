import { defineEnvVars } from '@sveltejs/kit/env';

// Private, build-time (static) variables: same semantics as the SvelteKit 2
// `$env/static/private` module — each must be set in `.env`, but may be empty.
export const variables = defineEnvVars({
	OPENAI_API_KEY: { static: true },
	RATE_LIMIT_MAX_REQUESTS: { static: true },
	RATE_LIMIT_WINDOW_MS: { static: true },
	LANGFUSE_SECRET_KEY: { static: true },
	LANGFUSE_PUBLIC_KEY: { static: true },
	LANGFUSE_BASE_URL: { static: true }
});
