// PostToolUse hook (Edit|Write): run the type check and send errors back to the assistant (exit 2).
import { readFileSync } from 'node:fs';
import { spawnSync } from 'node:child_process';

let event = {};
try {
	event = JSON.parse(readFileSync(0, 'utf8'));
} catch {
	// no stdin: run the check anyway
}
const file = String(event.tool_input?.file_path ?? '');
// Documentation and config edits cannot break the type check.
if (file && !/\.(ts|js|mjs|svelte|json)$/.test(file)) process.exit(0);

const run = spawnSync('npm', ['run', 'check'], {
	cwd: process.env.CLAUDE_PROJECT_DIR || process.cwd(),
	encoding: 'utf8'
});
if (run.status !== 0) {
	const lines = `${run.stdout ?? ''}${run.stderr ?? ''}`.trimEnd().split('\n');
	process.stderr.write('Type check failed (npm run check):\n' + lines.slice(-30).join('\n') + '\n');
	process.exit(2);
}
process.exit(0);
