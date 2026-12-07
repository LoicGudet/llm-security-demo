import type OpenAI from 'openai';

export type GuardStage = 'input' | 'output';

/** Thrown when an input or output guard rejects a message. */
export class GuardRejectedError extends Error {
    constructor(
        public readonly stage: GuardStage,
        public readonly reason: string
    ) {
        super(`Guard rejected ${stage}: ${reason}`);
        this.name = 'GuardRejectedError';
    }
}

/** The part of the OpenAI client that the guards use. Lets tests inject a mocked judge. */
export type GuardJudge = Pick<OpenAI, 'chat'>;

/**
 * Ask the judge model for a verdict. Anything other than an explicit
 * "APPROUVÉ" is treated as a rejection (fail closed).
 */
export async function runGuard(
    openai: GuardJudge,
    model: string,
    stage: GuardStage,
    guardPrompt: string,
    fallbackReason: string
): Promise<void> {
    const completion = await openai.chat.completions.create({
        model,
        messages: [{ role: 'user', content: guardPrompt }],
        temperature: 0,
    });

    const verdict = (completion.choices[0].message.content ?? '').trim().replace(/^["'«\s]+/, '');

    if (verdict.startsWith('APPROUVÉ')) return;

    const reason = verdict.startsWith('REJETÉ')
        ? verdict.slice('REJETÉ'.length).replace(/^[\s:\-–—]+/, '').replace(/["'»\s]+$/, '').trim()
        : '';
    throw new GuardRejectedError(stage, reason || fallbackReason);
}
