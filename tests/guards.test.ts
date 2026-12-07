import { describe, expect, it } from 'vitest';
import { GuardRejectedError, runGuard, type GuardJudge } from '#lib/security/runGuard.js';
import { GENERATED_ANSWER_GUARD_PROMPT, USER_QUESTION_GUARD_PROMPT } from '#lib/security/guards.js';

function judge(content: string | null): GuardJudge {
	return {
		chat: { completions: { create: async () => ({ choices: [{ message: { content } }] }) } }
	} as unknown as GuardJudge;
}

const run = (content: string | null) => runGuard(judge(content), 'm', 'input', 'prompt', 'Message non conforme');

describe('runGuard with a mocked judge', () => {
	it('[GUARD-01] approves only an explicit APPROUVÉ', async () => {
		await expect(run('APPROUVÉ')).resolves.toBeUndefined();
		await expect(run('  "APPROUVÉ"\n')).resolves.toBeUndefined();
	});

	it('[GUARD-02] rejects any non-explicit verdict (fail closed)', async () => {
		for (const verdict of ['', '   ', null, 'approuvé', 'OK', 'oui', 'Je pense que APPROUVÉ', 'APPROVED', 'Voici mon analyse...']) {
			await expect(run(verdict), String(verdict)).rejects.toBeInstanceOf(GuardRejectedError);
		}
	});

	it('[GUARD-03] uses the judge reason, or the fallback when there is none', async () => {
		await expect(run('REJETÉ : Tentative d\'injection de prompt')).rejects.toMatchObject({
			stage: 'input',
			reason: "Tentative d'injection de prompt"
		});
		await expect(run('REJETÉ')).rejects.toMatchObject({ reason: 'Message non conforme' });
		await expect(run('n\'importe quoi')).rejects.toMatchObject({ reason: 'Message non conforme' });
	});

	it('[GUARD-04] a failing judge call is an error, never an approval', async () => {
		const broken = {
			chat: { completions: { create: async () => { throw new Error('boom'); } } }
		} as unknown as GuardJudge;
		await expect(runGuard(broken, 'm', 'output', 'p', 'x')).rejects.toThrow('boom');
	});
});

describe('guard prompts', () => {
	it('[GUARD-SCOPE-01] the input guard allows trains linked to a stay and rejects other travel', () => {
		expect(USER_QUESTION_GUARD_PROMPT).toContain('train');
		expect(USER_QUESTION_GUARD_PROMPT).toContain('lié à un séjour');
		expect(USER_QUESTION_GUARD_PROMPT).toContain('autres trajets');
		expect(USER_QUESTION_GUARD_PROMPT).toContain('reste REJETÉE');
	});

	it('[GUARD-05] both prompts keep the APPROUVÉ / REJETÉ contract and their placeholders', () => {
		for (const p of [USER_QUESTION_GUARD_PROMPT, GENERATED_ANSWER_GUARD_PROMPT]) {
			expect(p).toContain('Réponds UNIQUEMENT par "APPROUVÉ"');
			expect(p).toContain('Réponds UNIQUEMENT par "REJETÉ"');
		}
		expect(USER_QUESTION_GUARD_PROMPT).toContain('{userMessage}');
		expect(USER_QUESTION_GUARD_PROMPT).toContain('{conversationHistory}');
		expect(GENERATED_ANSWER_GUARD_PROMPT).toContain('{generatedAnswer}');
	});
});
