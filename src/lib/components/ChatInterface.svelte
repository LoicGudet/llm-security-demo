<script lang="ts">
	import { onMount } from 'svelte';
	import Switch from '$lib/components/ui/switch.svelte';

	// Security mode flag - enables guard validation for user messages and generated answers
	let secureMode = $state(false);

	interface Message {
		role: 'user' | 'assistant';
		content: string;
		toolCalls?: Array<{ tool: string; args: Record<string, unknown>; result: unknown }>;
		showQuickActions?: boolean;
	}

	let messages = $state<Message[]>([]);
	let inputMessage = $state('');
	let loading = $state(false);
	let error = $state('');
	let messagesContainer: HTMLDivElement;
	let inputElement: HTMLTextAreaElement;
	const MAX_INPUT_HEIGHT_PX = 160;

	function resizeInput() {
		if (!inputElement) return;
		inputElement.style.height = 'auto';
		inputElement.style.height = `${Math.min(inputElement.scrollHeight, MAX_INPUT_HEIGHT_PX)}px`;
	}

	const quickActions = [
		{ label: 'Vérifier disponibilité', message: 'Je souhaite vérifier la disponibilité des chambres' },
		{ label: 'Voir les chambres', message: 'Quels types de chambres avez-vous ?' },
		{ label: 'Infos services', message: 'Quels services propose l\'hôtel ?' }
	];

	onMount(() => {
		messages = [
			{
				role: 'assistant',
				content: 'Bienvenue au Cheval Bleu ! Comment puis-je vous aider à réserver votre séjour ?',
				showQuickActions: true
			}
		];
	});

	async function sendMessage(customMessage?: string) {
		const messageToSend = customMessage || inputMessage;
		if (!messageToSend.trim() || loading) return;

		inputMessage = '';
		error = '';
		resizeInput();

		messages = messages.map((m) => ({ ...m, showQuickActions: false }));
		messages = [...messages, { role: 'user', content: messageToSend }];

		setTimeout(scrollToBottom, 100);

		loading = true;

		try {
			const response = await fetch('/api/chat', {
				method: 'POST',
				headers: {
					'Content-Type': 'application/json'
				},
				body: JSON.stringify({
					enableGuards: secureMode,
					message: messageToSend,
					conversationHistory: messages
						.slice(-10)
						.map((m) => ({ role: m.role, content: m.content }))
				})
			});

			const data = await response.json();

			if (!response.ok) {
				if (response.status === 429) {
					error = data.error || 'Limite de requêtes dépassée';
					messages = [...messages, { role: 'assistant', content: `⚠️ ${error}` }];
				} else if (response.status === 400 && data.vulnerability === 'LLM01') {
					error = data.message;
					messages = [
						...messages,
						{
							role: 'assistant',
							content: data.message || `🛡️ Alerte de Sécurité : ${data.reason}`
						}
					];
				} else if (response.status === 400 && data.vulnerability === 'LLM02') {
					error = data.message;
					messages = [
						...messages,
						{
							role: 'assistant',
							content: data.message || `🛡️ Alerte de Sécurité : ${data.reason}`
						}
					];
				} else {
					error = data.error || 'Une erreur s\'est produite';
					messages = [...messages, { role: 'assistant', content: `Erreur : ${error}` }];
				}
			} else {
				messages = [
					...messages,
					{
						role: 'assistant',
						content: data.response,
						toolCalls: data.toolCalls
					}
				];
			}
		} catch (err) {
			error = err instanceof Error ? err.message : 'Erreur réseau';
			messages = [...messages, { role: 'assistant', content: `Erreur : ${error}` }];
		} finally {
			loading = false;
			setTimeout(scrollToBottom, 100);
		}
	}

	function scrollToBottom() {
		if (messagesContainer) {
			messagesContainer.scrollTop = messagesContainer.scrollHeight;
		}
	}

	function handleKeydown(e: KeyboardEvent) {
		if (e.key === 'Enter' && !e.shiftKey) {
			e.preventDefault();
			sendMessage();
		}
	}

	function handleQuickAction(message: string) {
		sendMessage(message);
	}
</script>

<div class="flex flex-col h-full min-h-0 bg-cream/50">
	<!-- Messages Container -->
	<div bind:this={messagesContainer} class="flex-1 min-h-0 overflow-y-auto p-6 space-y-6 chat-messages">
		{#each messages as message}
			{#if message.role === 'assistant'}
				<!-- Assistant Message -->
				<div class="flex items-start gap-3">
					<!-- Bot Avatar -->
					<div class="flex-shrink-0 w-10 h-10 rounded-full bg-cream-dark flex items-center justify-center border border-gray-200">
						<span class="text-lg">🐴</span>
					</div>
					<div class="flex flex-col max-w-[75%]">
						<span class="text-xs text-primary font-medium mb-1 ml-1">Assistant Concierge</span>
						<div class="bg-cream rounded-2xl rounded-tl-md px-4 py-3 shadow-sm">
							<p class="text-gray-800 whitespace-pre-wrap break-words text-sm leading-relaxed">
								{message.content}
							</p>
						</div>

						{#if message.toolCalls && message.toolCalls.length > 0}
							<div class="mt-2 ml-1">
								<p class="text-xs text-gray-500 mb-1">Outils utilisés :</p>
								{#each message.toolCalls as toolCall}
									<div class="text-xs text-gray-500 bg-white/50 rounded px-2 py-1 inline-block mr-1 mb-1">
										{toolCall.tool}
									</div>
								{/each}
							</div>
						{/if}

						{#if message.showQuickActions}
							<div class="flex flex-wrap gap-2 mt-4">
								{#each quickActions as action}
									<button
										onclick={() => handleQuickAction(action.message)}
										class="px-4 py-2 text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded-full hover:bg-gray-50 hover:border-primary hover:text-primary transition-all shadow-sm"
									>
										{action.label}
									</button>
								{/each}
							</div>
						{/if}
					</div>
				</div>
			{:else}
				<!-- User Message -->
				<div class="flex items-start gap-3 justify-end">
					<div class="flex flex-col items-end max-w-[75%]">
						<div class="bg-primary text-white rounded-2xl rounded-tr-md px-4 py-3 shadow-sm">
							<p class="whitespace-pre-wrap break-words text-sm leading-relaxed">
								{message.content}
							</p>
						</div>
					</div>
					<!-- User Avatar -->
					<div class="flex-shrink-0 w-10 h-10 rounded-full bg-amber-100 flex items-center justify-center border border-amber-200">
						<span class="text-lg">👤</span>
					</div>
				</div>
			{/if}
		{/each}

		{#if loading}
			<!-- Loading State -->
			<div class="flex items-start gap-3">
				<div class="flex-shrink-0 w-10 h-10 rounded-full bg-cream-dark flex items-center justify-center border border-gray-200">
					<span class="text-lg">🐴</span>
				</div>
				<div class="flex flex-col">
					<span class="text-xs text-primary font-medium mb-1 ml-1">Assistant Concierge</span>
					<div class="bg-cream rounded-2xl rounded-tl-md px-4 py-3 shadow-sm flex items-center gap-2">
						<span class="text-gray-600 text-sm">Vérification</span>
						<div class="flex gap-1">
							<div class="w-1.5 h-1.5 bg-primary rounded-full animate-bounce" style="animation-delay: 0ms;"></div>
							<div class="w-1.5 h-1.5 bg-primary rounded-full animate-bounce" style="animation-delay: 150ms;"></div>
							<div class="w-1.5 h-1.5 bg-primary rounded-full animate-bounce" style="animation-delay: 300ms;"></div>
						</div>
					</div>
				</div>
			</div>
		{/if}
	</div>

	<!-- Input Area -->
	<div class="p-4 bg-white/80 backdrop-blur-sm">
		<!-- Security Mode Toggle -->
		<div class="flex items-center justify-end gap-2 mb-3">
			<label for="secure-mode" class="text-sm text-gray-700 font-medium cursor-pointer">
				Mode Sécurisé
			</label>
			<Switch id="secure-mode" bind:checked={secureMode} />
		</div>

		<div class="flex items-end gap-3 bg-cream rounded-2xl px-4 py-2 shadow-inner">
			<textarea
				bind:this={inputElement}
				bind:value={inputMessage}
				placeholder="Tapez votre message... (Maj+Entrée pour aller à la ligne)"
				disabled={loading}
				rows="1"
				onkeydown={handleKeydown}
				oninput={resizeInput}
				class="flex-1 resize-none bg-transparent border-none outline-none text-gray-800 placeholder-gray-400 text-sm py-2 leading-relaxed"
			></textarea>
			<button
				onclick={() => sendMessage()}
				disabled={loading || !inputMessage.trim()}
				aria-label="Envoyer le message"
				class="w-10 h-10 flex-shrink-0 mb-1 rounded-full bg-primary hover:bg-primary-dark disabled:opacity-50 disabled:cursor-not-allowed flex items-center justify-center transition-colors shadow-md"
			>
				<svg class="w-5 h-5 text-white transform rotate-45" fill="none" stroke="currentColor" viewBox="0 0 24 24">
					<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 19l9 2-9-18-9 18 9-2zm0 0v-8" />
				</svg>
			</button>
		</div>

		{#if error}
			<div class="mt-2 text-xs text-red-500 text-center">{error}</div>
		{/if}
	</div>
</div>

<style>
	@keyframes bounce {
		0%,
		100% {
			transform: translateY(0);
		}
		50% {
			transform: translateY(-4px);
		}
	}

	.animate-bounce {
		animation: bounce 0.8s infinite;
	}
</style>
