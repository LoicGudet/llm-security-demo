import type { RequestHandler } from './$types';
import { generate } from '#lib/llm.js';
import { checkRateLimit } from '#lib/security/rateLimit.js';

export const POST: RequestHandler = async ({ request, getClientAddress }) => {
	try {
		const body = await request.json();

		const { message, conversationHistory, enableGuards = false } = body;

		// Rate limit only when the secure mode is on — same on/off pattern as the
		// other guards (LLM-as-Judge, MAX_TURN_COUNT).
		if (enableGuards) {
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
		}

		const response = await generate(message, conversationHistory, enableGuards);
		return Response.json(response);
	} catch (error) {
		console.error('Chat API error:', error);

		if (error instanceof Error) {
			// Handle guard errors (LLM01 for user message, LLM02 for generated answer)
			if (error.message.startsWith('LLM01:')) {
				const reason = error.message.substring(6).trim();
				return Response.json(
					{
						vulnerability: 'LLM01',
						error: 'Message utilisateur rejeté par le garde de sécurité',
						message: `🛡️ Alerte de Sécurité : ${reason}`,
						reason: reason
					},
					{ status: 400 }
				);
			}

			if (error.message.startsWith('LLM02:')) {
				const reason = error.message.substring(6).trim();
				return Response.json(
					{
						vulnerability: 'LLM02',
						error: 'Réponse générée rejetée par le garde de sécurité',
						message: `🛡️ Alerte de Sécurité : ${reason}`,
						reason: reason
					},
					{ status: 400 }
				);
			}

			return Response.json(
				{
					error: 'An error occurred while processing your request',
					details: error.message
				},
				{ status: 500 }
			);
		}

		return Response.json({ error: 'An unknown error occurred' }, { status: 500 });
	}
};

