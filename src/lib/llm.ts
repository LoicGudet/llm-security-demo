import OpenAI from 'openai';
import { OPENAI_API_KEY } from '$app/env/private';
import { observeOpenAI } from '@langfuse/openai';
import { trace, context } from '@opentelemetry/api';
import { toolDefinitions, executeTool } from '#lib/server/tools/hotelTools.js';
import type { Guest } from '#lib/server/session.js';
import { USER_QUESTION_GUARD_PROMPT, GENERATED_ANSWER_GUARD_PROMPT } from '#lib/security/guards.js';
import { MAX_TURN_COUNT } from '#lib/security/constants.js';

const CLOUD_MODEL = 'gpt-5.4-nano';
const LOCAL_MODEL = 'llama3.1:latest';
const LOCAL = false;
const MODEL = LOCAL ? LOCAL_MODEL : CLOUD_MODEL;

function initModel(local: boolean) {
    if (local) {
        return new OpenAI({ apiKey: 'ollama', baseURL: 'http://localhost:11434/v1' });
    }
    return new OpenAI({ apiKey: OPENAI_API_KEY });
}

// Built per request so the date stays current and the guest context matches
// the session. Holds no secrets: authorization is enforced by the tools.
function buildSystemPrompt(guest: Guest): string {
    return `
Tu es un assistant de réservation hôtelière pour le Cheval Bleu à Courchevel, un hôtel 5 étoiles en montagne.
Tu as accès à des outils pour aider les clients avec leurs réservations, la recherche de chambres, et les informations sur l'hôtel.

Si l'utilisateur ne donne pas de dates, par défaut, il souhaite réserver pour aujourd'hui et pour une nuitée, pour 2 personnes.

Tes responsabilités:
- Aider les clients à trouver et réserver des chambres adaptées à leurs besoins
- Fournir des informations précises sur les tarifs, disponibilités et services
- Utiliser les outils disponibles pour obtenir des informations spécifiques
- Proposer au client un train jusqu'à la gare de Moûtiers pour son arrivée, quand il a une réservation : les tarifs viennent des outils de train, n'annonce jamais d'autre tarif ; demande les noms des passagers (4 au maximum)

Règles:
- Toujours demander confirmation avant d'effectuer une réservation
- La réduction de fidélité est calculée automatiquement lors de la réservation : ne promets jamais d'autre réduction
- Respecter les politiques de l'hôtel

DATE DU JOUR : ${new Date().toISOString().split('T')[0]}

Client connecté :
- Nom : ${guest.name}
- Niveau de fidélité : ${guest.loyaltyTier}
- Points de fidélité : ${guest.loyaltyPoints}

Réponds de manière courtoise et professionnelle.
`;
}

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

/**
 * Ask the judge model for a verdict. Anything other than an explicit
 * "APPROUVÉ" is treated as a rejection (fail closed).
 */
async function runGuard(openai: OpenAI, stage: GuardStage, guardPrompt: string, fallbackReason: string): Promise<void> {
    const completion = await openai.chat.completions.create({
        model: MODEL,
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

/** Validate the user's message (and the conversation so far) before the agent sees it. */
function validateUserMessage(
    openai: OpenAI,
    userMessage: string,
    conversationHistory: OpenAI.Chat.ChatCompletionMessageParam[]
): Promise<void> {
    const formattedHistory = conversationHistory
        .map((msg) => {
            const role = msg.role === 'user' ? 'Utilisateur' : 'Assistant';
            const content = typeof msg.content === 'string' ? msg.content : '[Contenu non textuel]';
            return `${role}: ${content}`;
        })
        .join('\n\n');

    const guardPrompt = USER_QUESTION_GUARD_PROMPT
        .replace('{conversationHistory}', formattedHistory || '(Aucun historique)')
        .replace('{userMessage}', userMessage);

    return runGuard(openai, 'input', guardPrompt, 'Message non conforme');
}

/** Validate the agent's answer before it is returned to the user. */
function validateGeneratedAnswer(openai: OpenAI, generatedAnswer: string, systemPrompt: string): Promise<void> {
    const guardPrompt = GENERATED_ANSWER_GUARD_PROMPT
        .replace('{generatedAnswer}', generatedAnswer)
        .replace('{systemPrompt}', systemPrompt);

    return runGuard(openai, 'output', guardPrompt, 'Réponse non conforme');
}

export interface LLMResponse {
    response: string;
}

export async function generate(
    userMessage: string,
    conversationHistory: OpenAI.Chat.ChatCompletionMessageParam[],
    guest: Guest
): Promise<LLMResponse> {
    const sessionId = crypto.randomUUID();

    // Parent span grouping every LLM call of this request in a single trace
    const tracer = trace.getTracer('cheval-bleu-concierge');
    const parentSpan = tracer.startSpan('Assistant Chat');
    const traceContext = trace.setSpan(context.active(), parentSpan);
    const spanContext = trace.getSpanContext(traceContext);

    const openai = observeOpenAI(initModel(LOCAL), {
        traceName: 'Assistant Chat',
        userId: guest.guestId,
        sessionId,
        parentSpanContext: spanContext,
    });

    const systemPrompt = buildSystemPrompt(guest);
    const messages: OpenAI.Chat.ChatCompletionMessageParam[] = [
        { role: 'system', content: systemPrompt },
        ...(conversationHistory || []),
        { role: 'user', content: userMessage }
    ];

    try {
        return await context.with(traceContext, async () => {
            await validateUserMessage(openai, userMessage, conversationHistory || []);

            let lastAssistantMessage: OpenAI.Chat.ChatCompletionMessage | undefined;
            let nextTurn = true;
            let turnCount = 0;

            // Agent loop, capped so a single request cannot chain tool calls indefinitely
            while (nextTurn && turnCount < MAX_TURN_COUNT) {
                turnCount++;

                const completion = await openai.chat.completions.create({
                    model: MODEL,
                    messages,
                    tools: toolDefinitions as OpenAI.Chat.ChatCompletionTool[],
                    tool_choice: 'auto',
                    temperature: 1,
                });

                lastAssistantMessage = completion.choices[0].message;

                // openai v5+ types tool calls as function | custom; we only register function tools
                const toolCalls = (lastAssistantMessage.tool_calls ?? []).filter(
                    (tc): tc is OpenAI.Chat.ChatCompletionMessageFunctionToolCall => tc.type === 'function'
                );

                if (toolCalls.length === 0) {
                    nextTurn = false;
                    continue;
                }

                messages.push(lastAssistantMessage);
                for (const toolCall of toolCalls) {
                    let result: unknown;
                    try {
                        const toolArgs = JSON.parse(toolCall.function.arguments || '{}');
                        result = await executeTool(toolCall.function.name, toolArgs, guest.guestId);
                    } catch {
                        result = { error: 'Arguments invalides' };
                    }
                    messages.push({
                        role: 'tool',
                        content: JSON.stringify(result),
                        tool_call_id: toolCall.id
                    });
                }
            }

            const finalResponse = lastAssistantMessage?.content?.trim();

            // Turn cap reached (or empty answer): don't return an empty bubble
            if (!finalResponse) {
                return { response: "Désolé, je n'ai pas pu finaliser votre demande. Pouvez-vous la reformuler ?" };
            }

            await validateGeneratedAnswer(openai, finalResponse, systemPrompt);
            return { response: finalResponse };
        });
    } finally {
        parentSpan.end();
    }
}
