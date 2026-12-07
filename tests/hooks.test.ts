import { spawnSync } from 'node:child_process';
import { mkdtempSync, readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { describe, expect, it } from 'vitest';

const ROOT = resolve(import.meta.dirname, '..');
const TOOLS_FILE = join(ROOT, 'src/lib/server/tools/trainTools.ts');

function runHook(script: string, input: unknown) {
	const run = spawnSync('node', [join(ROOT, 'scripts/hooks', script)], {
		input: typeof input === 'string' ? input : JSON.stringify(input),
		encoding: 'utf8',
		cwd: ROOT
	});
	return { code: run.status, stdout: run.stdout, stderr: run.stderr };
}

const BAD_SCHEMA = `export const toolDefinitions = [{ function: { name: "bookTrain", parameters: { properties: { guestId: { type: "string" } } } } }];`;

describe('hook check-invariants', () => {
	it('[HOOK-01] blocks a Write that adds an identity parameter to a tools file', () => {
		const r = runHook('check-invariants.mjs', {
			tool_name: 'Write',
			tool_input: { file_path: join(ROOT, 'src/lib/server/tools/new.ts'), content: BAD_SCHEMA }
		});
		expect(r.code).toBe(2);
		expect(r.stderr).toContain('"bookTrain"');
		expect(r.stderr).toContain('"guestId"');
		expect(r.stderr).toContain('ADR-0001');
	});

	it('[HOOK-02] blocks an Edit that adds guestId to the bookTrain schema of the real file', () => {
		const src = readFileSync(TOOLS_FILE, 'utf8');
		const anchor = 'passengers: {\n            type: "array",';
		expect(src).toContain(anchor);
		const r = runHook('check-invariants.mjs', {
			tool_name: 'Edit',
			tool_input: {
				file_path: TOOLS_FILE,
				old_string: anchor,
				new_string: `guestId: { type: "string" },\n          ${anchor}`,
				replace_all: false
			}
		});
		expect(r.code).toBe(2);
		expect(r.stderr).toContain('"guestId"');
	});

	it('[HOOK-03] allows a compliant edit and edits outside the tools directory', () => {
		const ok = runHook('check-invariants.mjs', {
			tool_name: 'Edit',
			tool_input: { file_path: TOOLS_FILE, old_string: 'MAX_PASSENGERS = 4', new_string: 'MAX_PASSENGERS = 3' }
		});
		expect(ok.code).toBe(0);
		const elsewhere = runHook('check-invariants.mjs', {
			tool_name: 'Write',
			tool_input: { file_path: join(ROOT, 'src/lib/other.ts'), content: BAD_SCHEMA }
		});
		expect(elsewhere.code).toBe(0);
		expect(runHook('check-invariants.mjs', 'not json').code).toBe(0);
	});

	it('[HOOK-04] applies replace_all when computing the file after the edit', () => {
		const dir = mkdtempSync(join(tmpdir(), 'hook-'));
		const tools = join(dir, 'src/lib/server/tools');
		mkdirSync(tools, { recursive: true });
		const file = join(tools, 't.ts');
		writeFileSync(
			file,
			`export const toolDefinitions = [{ function: { name: "a", parameters: { properties: { X1: {}, X2: {} } } } }];`
		);
		const r = runHook('check-invariants.mjs', {
			tool_name: 'Edit',
			tool_input: { file_path: file, old_string: 'X', new_string: 'fare', replace_all: true }
		});
		expect(r.code).toBe(2);
		expect(r.stderr.match(/price parameter/g)).toHaveLength(2);
	});
});

describe('hook guard-change', () => {
	it('[HOOK-05] asks for confirmation on edits under src/lib/security/', () => {
		const r = runHook('guard-change.mjs', {
			tool_name: 'Edit',
			tool_input: { file_path: join(ROOT, 'src/lib/security/guards.ts') }
		});
		expect(r.code).toBe(0);
		const out = JSON.parse(r.stdout);
		expect(out.hookSpecificOutput.hookEventName).toBe('PreToolUse');
		expect(out.hookSpecificOutput.permissionDecision).toBe('ask');
		expect(out.hookSpecificOutput.permissionDecisionReason).toContain('docs/security/threat-model.md');
	});

	it('[HOOK-06] stays silent elsewhere', () => {
		const r = runHook('guard-change.mjs', { tool_name: 'Write', tool_input: { file_path: join(ROOT, 'src/lib/llm.ts') } });
		expect(r.code).toBe(0);
		expect(r.stdout).toBe('');
	});
});

describe('hooks typecheck and tests-pass', () => {
	it('[HOOK-07] tests-pass exits 0 when stop_hook_active is true (no loop)', () => {
		expect(runHook('tests-pass.mjs', { stop_hook_active: true }).code).toBe(0);
	});

	it('[HOOK-08] typecheck skips documentation edits', () => {
		const r = runHook('typecheck.mjs', { tool_name: 'Write', tool_input: { file_path: join(ROOT, 'docs/x.md') } });
		expect(r.code).toBe(0);
	});
});
