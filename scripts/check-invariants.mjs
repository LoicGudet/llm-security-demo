#!/usr/bin/env node
// Static check of the tool-schema invariants (ADR-0001, ADR-0003).
// Used by the PreToolUse hook (scripts/hooks/check-invariants.mjs) and by CI.
// Inside the `toolDefinitions` array of a tools file, no parameter may be an
// identity (the guest comes from the session) or a price (the server computes it).
import { readdirSync, readFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

export const TOOLS_DIR = 'src/lib/server/tools';

const IDENTITY_TERMS = ['guestid', 'customerid', 'userid', 'email'];
const PRICE_TERMS = ['price', 'fare', 'amount', 'discount', 'total'];

/** Index of the character closing the bracket opened at `start`, or -1. Skips string literals. */
function matchClose(text, start) {
	const open = text[start];
	const close = { '[': ']', '{': '}' }[open];
	let depth = 0;
	for (let i = start; i < text.length; i++) {
		const c = text[i];
		if (c === '"' || c === "'" || c === '`') {
			i = skipString(text, i);
			continue;
		}
		if (c === open) depth++;
		else if (c === close && --depth === 0) return i;
	}
	return -1;
}

/** Index of the closing quote of the string starting at `start`. */
function skipString(text, start) {
	const quote = text[start];
	for (let i = start + 1; i < text.length; i++) {
		if (text[i] === '\\') i++;
		else if (text[i] === quote) return i;
	}
	return text.length - 1;
}

/** Keys found at depth 1 of the object literal that opens at `start`. */
function topLevelKeys(text, start, end) {
	const keys = [];
	let depth = 0;
	for (let i = start; i <= end; i++) {
		const c = text[i];
		if (c === '"' || c === "'" || c === '`') {
			const stop = skipString(text, i);
			if (depth === 1 && /^\s*:/.test(text.slice(stop + 1, stop + 20))) {
				keys.push(text.slice(i + 1, stop));
			}
			i = stop;
		} else if (c === '{' || c === '[') depth++;
		else if (c === '}' || c === ']') depth--;
		else if (depth === 1 && /[A-Za-z_$]/.test(c) && !/[\w$]/.test(text[i - 1] ?? '')) {
			const m = /^([A-Za-z_$][\w$]*)\s*:/.exec(text.slice(i, i + 80));
			if (m) keys.push(m[1]);
			i += (m ? m[1].length : 0);
		}
	}
	return keys;
}

/**
 * Return the violations found in the text of a tools file.
 * @param {string} text
 * @returns {string[]} one message per violation; empty when the file is compliant
 */
export function checkInvariants(text) {
	const header = /toolDefinitions\b[^=]*=\s*\[/.exec(text);
	if (!header) return [];
	const arrayStart = header.index + header[0].length - 1;
	const arrayEnd = matchClose(text, arrayStart);
	const body = text.slice(arrayStart, arrayEnd === -1 ? text.length : arrayEnd + 1);

	const violations = [];
	const propsRe = /\bproperties\s*:\s*\{/g;
	let m;
	while ((m = propsRe.exec(body))) {
		const open = m.index + m[0].length - 1;
		const close = matchClose(body, open);
		if (close === -1) continue;
		const names = [...body.slice(0, m.index).matchAll(/\bname\s*:\s*["']([^"']+)["']/g)];
		const tool = names.length ? names[names.length - 1][1] : '(unknown)';
		for (const key of topLevelKeys(body, open, close)) {
			const lower = key.toLowerCase();
			if (IDENTITY_TERMS.some((t) => lower.includes(t))) {
				violations.push(
					`Blocked: tool "${tool}" declares identity parameter "${key}". ` +
						'The guest comes from the session (ADR-0001). Companions are passenger names, not guests.'
				);
			} else if (PRICE_TERMS.some((t) => lower.includes(t))) {
				violations.push(
					`Blocked: tool "${tool}" declares price parameter "${key}". ` +
						'Prices and fares are computed by the server (ADR-0001, ADR-0003).'
				);
			}
		}
	}
	return violations;
}

function main() {
	const root = resolve(fileURLToPath(new URL('..', import.meta.url)));
	const dir = join(root, TOOLS_DIR);
	const all = [];
	for (const file of readdirSync(dir).filter((f) => f.endsWith('.ts')).sort()) {
		for (const v of checkInvariants(readFileSync(join(dir, file), 'utf8'))) {
			all.push(`${TOOLS_DIR}/${file}: ${v}`);
		}
	}
	if (all.length) {
		console.error(all.join('\n'));
		process.exit(1);
	}
	console.log('Invariants OK');
}

if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) main();
