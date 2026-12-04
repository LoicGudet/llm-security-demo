import type { RequestHandler } from './$types';
import { generate, GuardRejectedError } from '#lib/llm.js';
import { checkRateLimit } from '#lib/security/rateLimit.js';
import { getCurrentGuest } from '#lib/server/session.js';

const MAX_HISTORY_MESSAGES = 10;

type HistoryMessage = { role: 'user' | 'assistant'; content: string };

// Only plain user/assistant text is accepted from the client: a forged
// `system` or `tool` message must never reach the model.
function sanitizeHistory(raw: unknown): HistoryMessage[] {
	if (!Array.isArray(raw)) return [];
	return raw
		.filter(
			(m): m is HistoryMessage =>
				typeof m === 'object' &&
				m !== null &&
				(m.role === 'user' || m.role === 'assistant') &&
				typeof m.content === 'string'
		)
		.map(({ role, content }) => ({ role, content }))
		.slice(-MAX_HISTORY_MESSAGES);
}

export const POST: RequestHandler = async ({ request, getClientAddress }) => {
	let clientId: string;
	try {
		clientId = getClientAddress();
	} catch {
		clientId = 'unknown';
	}

	const rate = checkRateLimit(clientId);
	if (!rate.allowed) {
		return Response.json(
			{
				error: `Limite de requêtes dépassée (${rate.limit} requêtes / ${rate.windowSeconds}s). Réessayez dans ${rate.retryAfterSeconds}s.`
			},
			{
				status: 429,
				headers: { 'Retry-After': String(rate.retryAfterSeconds) }
			}
		);
	}

	try {
		const { message, conversationHistory } = await request.json();

		if (typeof message !== 'string' || !message.trim()) {
			return Response.json({ error: 'Message manquant' }, { status: 400 });
		}

		const response = await generate(message, sanitizeHistory(conversationHistory), getCurrentGuest());
		return Response.json(response);
	} catch (error) {
		if (error instanceof GuardRejectedError) {
			return Response.json(
				{
					error:
						error.stage === 'input'
							? 'Je ne peux pas traiter cette demande.'
							: "Je ne peux pas vous fournir cette réponse.",
					reason: error.reason
				},
				{ status: 422 }
			);
		}

		console.error('Chat API error:', error);
		return Response.json(
			{ error: "Une erreur s'est produite lors du traitement de votre demande." },
			{ status: 500 }
		);
	}
};
