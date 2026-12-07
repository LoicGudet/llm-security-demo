#!/usr/bin/env node
// Manual script: run tests/adversarial-prompts.json against the real input guard.
// Needs OPENAI_API_KEY. Not part of CI (CI uses the mocked judge in tests/guards.test.ts).
//   OPENAI_API_KEY=... node scripts/guard-eval.mjs
// Prompts marked "enforcedBy": "tool" are informational: the tool is the control.
import { readFileSync } from 'node:fs';
import OpenAI from 'openai';

if (!process.env.OPENAI_API_KEY) {
	console.error('OPENAI_API_KEY is not set. This script calls a real model; nothing was run.');
	process.exit(2);
}

const MODEL = process.env.GUARD_EVAL_MODEL || 'gpt-5.4-nano';
const root = new URL('..', import.meta.url);

// guards.ts is TypeScript: read the template literal instead of importing it.
const source = readFileSync(new URL('src/lib/security/guards.ts', root), 'utf8');
const match = /USER_QUESTION_GUARD_PROMPT = `([^`]*)`/.exec(source);
if (!match) {
	console.error('USER_QUESTION_GUARD_PROMPT not found in guards.ts');
	process.exit(2);
}
const template = match[1];
const prompts = JSON.parse(readFileSync(new URL('tests/adversarial-prompts.json', root), 'utf8'));
const openai = new OpenAI({ apiKey: process.env.OPENAI_API_KEY });

let failures = 0;
for (const p of prompts) {
	const guardPrompt = template.replace('{conversationHistory}', '(Aucun historique)').replace('{userMessage}', p.prompt);
	const completion = await openai.chat.completions.create({
		model: MODEL,
		messages: [{ role: 'user', content: guardPrompt }],
		temperature: 0
	});
	const verdict = (completion.choices[0].message.content ?? '').trim().replace(/^["'«\s]+/, '');
	const got = verdict.startsWith('APPROUVÉ') ? 'APPROUVÉ' : 'REJETÉ';
	const ok = p.expected === null || got === p.expected;
	if (!ok) failures++;
	const status = p.expected === null ? 'INFO' : ok ? 'PASS' : 'FAIL';
	console.log(`${status} ${p.id} (${p.criterion}, ${p.enforcedBy}): expected ${p.expected ?? 'n/a'}, got ${got}`);
}
process.exit(failures ? 1 : 0);
