// PreToolUse hook (Edit|Write): a change under src/lib/security/ is not blocked,
// but the developer is asked to confirm and reminded of the review rules.
import { readFileSync } from 'node:fs';

let event = {};
try {
	event = JSON.parse(readFileSync(0, 'utf8'));
} catch {
	process.exit(0);
}
const file = String(event.tool_input?.file_path ?? '').replaceAll('\\', '/');
if (file.includes('/src/lib/security/') || file.startsWith('src/lib/security/')) {
	process.stdout.write(
		JSON.stringify({
			hookSpecificOutput: {
				hookEventName: 'PreToolUse',
				permissionDecision: 'ask',
				permissionDecisionReason:
					'Guard change: update docs/security/threat-model.md and request a security code-owner review.'
			}
		})
	);
}
process.exit(0);
