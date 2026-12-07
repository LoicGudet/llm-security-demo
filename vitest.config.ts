import { defineConfig } from 'vitest/config';

// Separate from vite.config.ts on purpose: that file loads the SvelteKit plugin,
// which requires the private env variables at startup. Unit tests need none.
// `#lib/...` imports resolve through the `imports` field of package.json.
export default defineConfig({
	test: {
		include: ['tests/**/*.test.ts']
	}
});
