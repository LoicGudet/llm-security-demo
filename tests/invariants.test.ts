import { readFileSync, readdirSync } from 'node:fs';
import { spawnSync } from 'node:child_process';
import { describe, expect, it } from 'vitest';
// @ts-expect-error plain .mjs script without type declarations
import { checkInvariants } from '../scripts/check-invariants.mjs';

const check = checkInvariants as (text: string) => string[];

const fixture = (name: string) => readFileSync(new URL(`./fixtures/${name}`, import.meta.url), 'utf8');

describe('check-invariants', () => {
	it('[INV-01] flags an identity parameter and names tool, parameter and ADR-0001', () => {
		const v = check(fixture('tools-guest-id.ts.txt'));
		expect(v).toHaveLength(1);
		expect(v[0]).toContain('"bookTrain"');
		expect(v[0]).toContain('"guestId"');
		expect(v[0]).toContain('ADR-0001');
	});

	it('[INV-02] flags a price parameter and names tool, parameter and an ADR', () => {
		const v = check(fixture('tools-fare.ts.txt'));
		expect(v.map((m) => m.match(/parameter "(\w+)"/)![1]).sort()).toEqual(['Discount', 'FARE', 'totalAmount']);
		expect(v.every((m) => m.includes('"bookTrain"') && /ADR-000[13]/.test(m))).toBe(true);
	});

	it('[INV-03] accepts a compliant file, even when descriptions mention forbidden words', () => {
		expect(check(fixture('tools-ok.ts.txt'))).toEqual([]);
	});

	it('[INV-03] ignores code outside the toolDefinitions array and files without it', () => {
		expect(check('export function f(guestId: string, fare: number) { return { guestId, fare }; }')).toEqual([]);
	});

	it('[INV-04] the real tool files have no violation', () => {
		const dir = new URL('../src/lib/server/tools/', import.meta.url);
		for (const f of readdirSync(dir).filter((n) => n.endsWith('.ts'))) {
			expect(check(readFileSync(new URL(f, dir), 'utf8')), f).toEqual([]);
		}
	});

	it('[INV-04] the CLI exits 0 on the repository', () => {
		const run = spawnSync('node', ['scripts/check-invariants.mjs'], { encoding: 'utf8' });
		expect(run.status).toBe(0);
	});
});
