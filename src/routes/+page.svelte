<script lang="ts">
	import ChatInterface from '#lib/components/ChatInterface.svelte';
</script>

<svelte:head>
	<title>Cheval Bleu - Assistant Concierge</title>
	<meta name="description" content="Bienvenue au Cheval Bleu, un hôtel 5 étoiles en montagne" />
</svelte:head>

<div class="min-h-screen hotel-background flex flex-col">
	<!-- Navigation Header -->
	<header class="w-full px-6 py-4">
		<nav class="max-w-6xl mx-auto bg-white/95 backdrop-blur-md rounded-full shadow-lg px-6 py-3 flex items-center justify-between">
			<!-- Logo -->
			<div class="flex items-center gap-2">
				<div class="w-8 h-8 bg-primary rounded-lg flex items-center justify-center">
					<svg class="w-5 h-5 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
						<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 21V5a2 2 0 00-2-2H7a2 2 0 00-2 2v16m14 0h2m-2 0h-5m-9 0H3m2 0h5M9 7h1m-1 4h1m4-4h1m-1 4h1m-5 10v-5a1 1 0 011-1h2a1 1 0 011 1v5m-4 0h4" />
					</svg>
				</div>
				<span class="font-semibold text-gray-800 text-lg">Cheval Bleu</span>
			</div>

			<!-- Navigation Links -->
			<div class="hidden md:flex items-center gap-8">
				<a href="#gallery" class="text-gray-600 hover:text-primary transition-colors font-medium">Galerie</a>
				<a href="#amenities" class="text-gray-600 hover:text-primary transition-colors font-medium">Services</a>
				<a href="#contact" class="text-gray-600 hover:text-primary transition-colors font-medium">Contact</a>
			</div>

			<!-- My Bookings Button -->
			<button class="bg-primary hover:bg-primary-dark text-white font-medium px-5 py-2 rounded-full transition-colors shadow-md">
				Mes Réservations
			</button>
		</nav>
	</header>

	<!-- Main Content -->
	<main class="flex-1 flex items-center justify-center px-4 py-6 overflow-hidden">
		<!-- Chat Interface Card -->
		<div class="w-full max-w-2xl glass-card rounded-3xl shadow-2xl flex flex-col h-[calc(100vh-140px)] max-h-[900px] overflow-hidden">
			<ChatInterface />
		</div>
	</main>
</div>
