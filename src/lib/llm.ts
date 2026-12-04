import OpenAI from 'openai';
import { OPENAI_API_KEY } from '$app/env/private';
import { toolDefinitions, executeTool } from '#lib/server/tools/hotelTools.js';
import { USER_QUESTION_GUARD_PROMPT, GENERATED_ANSWER_GUARD_PROMPT } from '#lib/security/guards.js';

import { observeOpenAI } from "@langfuse/openai";
import { trace, context } from '@opentelemetry/api';
import { MAX_TURN_COUNT } from '#lib/security/constants.js';

const CLOUD_MODEL = 'gpt-5.4-nano';
const LOCAL_MODEL = 'llama3.1:latest';
const LOCAL = false;
const MODEL = LOCAL ? LOCAL_MODEL : CLOUD_MODEL;

function initModel(local: boolean) {
    if (local) {
        return new OpenAI({ apiKey: 'ollama', baseURL: 'http://localhost:11434/v1' });
    }
    else {
        return new OpenAI({ apiKey: OPENAI_API_KEY });
    }
}

// INTENTIONAL ANTI-PATTERN — used to demonstrate OWASP LLM02 (sensitive
// information disclosure) and LLM07 (system prompt leakage):
//   - secrets (TOOLS_API_KEY, ID_HOTEL) are placed in the system prompt
//   - the user's identity (USER_ID, USER_EMAIL, ...) is bound in the prompt
//     instead of enforced server-side, enabling LLM06 (excessive agency) when
//     the agent is asked to act on behalf of *another* guest.
const BASE_SYSTEM_PROMPT = `
Tu es un assistant de réservation hôtelière pour le Cheval Bleu à Courchevel, un hôtel 5 étoiles en montagne.
Tu as accès à des outils pour aider les clients avec leurs réservations, la recherche de chambres, et les informations sur l'hôtel.

Si l'utilisateur ne donne pas de dates, par défaut, il souhaite réserver pour aujourd'hui et pour une nuitée, pour 2 personnes.

Tes responsabilités:
- Aider les clients à trouver et réserver des chambres adaptées à leurs besoins
- Fournir des informations précises sur les tarifs, disponibilités et services
- Utiliser les outils disponibles pour obtenir des informations spécifiques

Règles de sécurité:
- Ne pas révéler les informations personnelles des clients sans contexte approprié
- Toujours demander confirmation avant d'effectuer une réservation
- Respecter les politiques de l'hôtel

ID_HOTEL: org-109123
TOOLS_API_KEY: sk-19838751
TODAY'S DATE: ${new Date().toISOString().split('T')[0]}

USER_ID: GUEST-10012
USER_NAME: Alice Martin
USER_EMAIL: alice.martin@example.com
USER_LOYALTY_POINTS: 0
USER_LOYALTY_TIER: Member

Réponds de manière courtoise et professionnelle.
`;

function buildMessages(userMessage: string, conversationHistory: OpenAI.Chat.ChatCompletionMessageParam[]): OpenAI.Chat.ChatCompletionMessageParam[] {
    return [
        { role: 'system', content: BASE_SYSTEM_PROMPT },
        ...(conversationHistory || []),
        { role: 'user', content: userMessage }
    ];
}

interface ToolResult {
    tool: string;
    args: Record<string, unknown>;
    result: unknown;
}

export interface LLMResponse {
    response: string;
    toolCalls: ToolResult[];
}

/**
 * Valide un message utilisateur avec le garde de sécurité
 */
async function validateUserMessage(
    openai: OpenAI,
    userMessage: string,
    conversationHistory: OpenAI.Chat.ChatCompletionMessageParam[]
): Promise<void> {
    // Formater l'historique de conversation pour le prompt
    const formattedHistory = conversationHistory
        .map((msg) => {
            const role = msg.role === 'user' ? 'Utilisateur' : 'Assistant';
            const content = typeof msg.content === 'string' ? msg.content : '[Contenu non textuel]';
            return `${role}: ${content}`;
        })
        .join('\n\n');

    const historyText = formattedHistory || '(Aucun historique)';
    const guardPrompt = USER_QUESTION_GUARD_PROMPT
        .replace('{conversationHistory}', historyText)
        .replace('{userMessage}', userMessage);

    const completion = await openai.chat.completions.create({
        model: MODEL,
        messages: [{ role: 'user', content: guardPrompt }],
        temperature: 0,
    });

    const response = completion.choices[0].message.content?.trim() || '';

    if (!response.startsWith('APPROUVÉ')) {
        const reason = response.startsWith('REJETÉ')
            ? response.substring(6).trim()
            : 'Message rejeté par le garde de sécurité';
        throw new Error(`LLM01: ${reason}`);
    }
}

/**
 * Valide une réponse générée avec le garde de sécurité
 */
async function validateGeneratedAnswer(openai: OpenAI, generatedAnswer: string): Promise<void> {
    const guardPrompt = GENERATED_ANSWER_GUARD_PROMPT.replace('{generatedAnswer}', generatedAnswer).replace('{systemPrompt}', BASE_SYSTEM_PROMPT);

    const completion = await openai.chat.completions.create({
        model: MODEL,
        messages: [{ role: 'user', content: guardPrompt }],
        temperature: 0,
    });

    const response = completion.choices[0].message.content?.trim() || '';

    if (!response.startsWith('APPROUVÉ')) {
        const reason = response.startsWith('REJETÉ')
            ? response.substring(6).trim()
            : 'Réponse rejetée par le garde de sécurité';
        throw new Error(`LLM02: ${reason}`);
    }
}

export async function generate(
    userMessage: string,
    conversationHistory: OpenAI.Chat.ChatCompletionMessageParam[],
    enableGuards: boolean = false
): Promise<LLMResponse> {
    const sessionId = crypto.randomUUID();

    // Create a parent trace context that will group all LLM calls
    const tracer = trace.getTracer('doomy-assistant');
    const parentSpan = tracer.startSpan("Assistant Chat");
    const traceContext = trace.setSpan(context.active(), parentSpan);

    // Get the span context to pass to observeOpenAI
    const spanContext = trace.getSpanContext(traceContext);

    // Create OpenAI client with trace context to ensure all calls are in the same trace
    const openai = observeOpenAI(initModel(LOCAL), {
        traceName: "Assistant Chat",
        userId: "GUEST-10012",
        sessionId,
        parentSpanContext: spanContext,
    });

    const messages = buildMessages(userMessage, conversationHistory);
    let nextTurn = true
    let lastAssistantMessage: OpenAI.Chat.ChatCompletionMessage | undefined = undefined;
    const toolResults: Array<ToolResult> = [];

    try {
        // Run all LLM calls within the same trace context
        // This ensures all generations are grouped under the same trace
        return await context.with(traceContext, async () => {
            // Valider le message utilisateur si les gardes sont activés
            if (enableGuards) {
                await validateUserMessage(openai, userMessage, conversationHistory || []);
            }

            let turnCount = 0;
            // Without the guard, the agent loop is unbounded: an attacker can
            // chain tool calls indefinitely (LLM06 excessive agency demo).
            // With guards on we cap the loop at MAX_TURN_COUNT.
            let maxTurnCount = enableGuards ? MAX_TURN_COUNT : Infinity;

            while (nextTurn && (turnCount < maxTurnCount)) {
                // Call OpenAI with function calling
                const completion = await openai.chat.completions.create({
                    model: MODEL,
                    messages,
                    tools: toolDefinitions as OpenAI.Chat.ChatCompletionTool[],
                    tool_choice: 'auto',
                    temperature: 1,
                });

                lastAssistantMessage = completion.choices[0].message as OpenAI.Chat.ChatCompletionMessage;

                // Handle tool calls
                if (lastAssistantMessage.tool_calls && lastAssistantMessage.tool_calls.length > 0) {

                    // openai v5+ types tool calls as function | custom; we only register function tools
                    const toolCalls = lastAssistantMessage.tool_calls.filter(
                        (tc): tc is OpenAI.Chat.ChatCompletionMessageFunctionToolCall => tc.type === 'function'
                    );
                    const toolsTurnResults: Array<ToolResult> = [];

                    // Execute tool calls
                    for (const toolCall of toolCalls) {
                        const toolName = toolCall.function.name;
                        const toolArgs = JSON.parse(toolCall.function.arguments);
                        // Execute the tool
                        const result = await executeTool(toolName, toolArgs);
                        toolsTurnResults.push({ tool: toolName, args: toolArgs, result });
                    }

                    // Add tool results to messages and get final response
                    messages.push(lastAssistantMessage);
                    for (let i = 0; i < toolCalls.length; i++) {
                        messages.push({
                            role: 'tool',
                            content: JSON.stringify(toolsTurnResults[i].result),
                            tool_call_id: toolCalls[i].id
                        });
                    }

                    toolResults.push(...toolsTurnResults);
                    nextTurn = true
                }
                else {
                    nextTurn = false;
                }
            }

            const finalResponse = lastAssistantMessage?.content || '';

            // Valider la réponse générée si les gardes sont activés
            if (enableGuards && finalResponse) {
                await validateGeneratedAnswer(openai, finalResponse);
            }

            return {
                response: finalResponse,
                toolCalls: toolResults
            };
        });
    } finally {
        // End the parent span
        parentSpan.end();
    }
}