// Stop hook: the assistant cannot end its turn while the unit tests fail.
import { existsSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { spawnSync } from 'node:child_process';

let event = {};
try {
	event = JSON.parse(readFileSync(0, 'utf8'));
} catch {
	// no stdin
}
// Already continuing because of this hook: do not loop.
if (event.stop_hook_active) process.exit(0);

const root = process.env.CLAUDE_PROJECT_DIR || process.cwd();
// Vitest is not installed yet (fresh clone or early history): nothing to run.
if (!existsSync(join(root, 'node_modules', '.bin', 'vitest'))) process.exit(0);

const run = spawnSync('npx', ['--no-install', 'vitest', 'run'], { cwd: root, encoding: 'utf8' });
if (run.status !== 0) {
	const lines = `${run.stdout ?? ''}${run.stderr ?? ''}`.trimEnd().split('\n');
	process.stderr.write('Unit tests fail (npx vitest run). Fix them before finishing:\n' + lines.slice(-40).join('\n') + '\n');
	process.exit(2);
}
process.exit(0);
