// PreToolUse hook (Edit|Write): block an edit that would put an identity or
// price parameter in a tool schema. Exit 2 blocks the edit; the reason goes to stderr.
import { existsSync, readFileSync } from 'node:fs';
import { checkInvariants } from '../check-invariants.mjs';

/** File content after the edit, or null if it cannot be computed. */
export function contentAfterEdit(toolName, input) {
	if (toolName === 'Write') return typeof input.content === 'string' ? input.content : null;
	if (toolName === 'Edit') {
		if (!existsSync(input.file_path)) return null;
		const current = readFileSync(input.file_path, 'utf8');
		const { old_string: from, new_string: to } = input;
		if (typeof from !== 'string' || typeof to !== 'string' || !current.includes(from)) return null;
		return input.replace_all ? current.split(from).join(to) : current.replace(from, () => to);
	}
	return null;
}

function main() {
	let event;
	try {
		event = JSON.parse(readFileSync(0, 'utf8'));
	} catch {
		process.exit(0);
	}
	const input = event.tool_input ?? {};
	const file = String(input.file_path ?? '').replaceAll('\\', '/');
	if (!file.includes('/src/lib/server/tools/') && !file.startsWith('src/lib/server/tools/')) process.exit(0);

	const after = contentAfterEdit(event.tool_name, input);
	if (after === null) process.exit(0);
	const violations = checkInvariants(after);
	if (violations.length) {
		process.stderr.write(violations.join('\n') + '\n');
		process.exit(2);
	}
	process.exit(0);
}

main();
