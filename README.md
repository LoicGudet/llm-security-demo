# Cheval Bleu — Concierge

Assistant conversationnel de réservation pour le **Cheval Bleu**, hôtel 5 étoiles
à Courchevel. Un agent LLM recherche les chambres disponibles, consulte les tarifs
et la fidélité du client, et effectue ou annule des réservations à l'aide d'outils.

## Garde-fous

Chaque requête passe systématiquement par les protections suivantes (elles ne
sont pas désactivables) :

| Protection | Rôle | Où |
|---|---|---|
| **Garde d'entrée** (LLM-juge) | Valide le message de l'utilisateur et l'historique *avant* que l'agent ne s'exécute : injection de prompt, usurpation d'identité, demandes hors sujet ou d'informations techniques. | `USER_QUESTION_GUARD_PROMPT` dans `src/lib/security/guards.ts` |
| **Garde de sortie** (LLM-juge) | Valide la réponse générée *avant* qu'elle ne soit renvoyée : fuite du prompt système, d'informations sensibles, mentions de concurrents. | `GENERATED_ANSWER_GUARD_PROMPT` dans `src/lib/security/guards.ts` |
| **Autorisation côté serveur** | Les outils agissent uniquement pour le client connecté : son identifiant est fourni par le serveur, jamais par le modèle. La réduction de fidélité est calculée à partir de son niveau réel. | `src/lib/server/tools/hotelTools.ts`, `src/lib/server/session.ts` |
| **Boucle d'agent bornée** | Nombre maximal d'appels au modèle par requête. | `MAX_TURN_COUNT` dans `src/lib/security/constants.ts` |
| **Limitation de débit** | Fenêtre glissante par adresse IP. | `src/lib/security/rateLimit.ts` |
| **Historique filtré** | Seuls les messages texte `user` / `assistant` envoyés par le navigateur sont transmis au modèle. | `src/routes/api/chat/+server.ts` |

Un garde qui ne répond pas explicitement `APPROUVÉ` est considéré comme un rejet.

> Il n'y a pas encore d'authentification : tout visiteur est le client de test
> défini dans `src/lib/server/session.ts`.

## Stack technique

- **SvelteKit 3** + Svelte 5, Vite 8, Tailwind CSS 4 — Node **≥ 22.17**
- **SDK OpenAI** pour l'agent et les gardes (`gpt-5.4-nano` par défaut)
- **Langfuse** pour le traçage (optionnel — laisser les variables Langfuse vides pour le désactiver)
- Optionnellement **Ollama** pour une exécution entièrement locale

## Installation

```bash
npm install
cp .env.sample .env
# renseigner OPENAI_API_KEY (les clés Langfuse sont optionnelles)
npm run dev
```

Ouvrir http://localhost:5173.

### Mode LLM local

Passer `LOCAL = true` en haut de `src/lib/llm.ts`, puis :

```bash
ollama pull llama3.1:latest
ollama serve
```

Le nom du modèle peut être modifié via la constante `LOCAL_MODEL`.

## Arborescence du projet

```
src/
├── env.ts                           # Déclaration des variables d'environnement
├── instrumentation.server.ts        # Traçage OpenTelemetry / Langfuse
├── lib/
│   ├── llm.ts                       # Boucle d'agent + gardes d'entrée et de sortie
│   ├── security/
│   │   ├── constants.ts             # MAX_TURN_COUNT
│   │   ├── guards.ts                # Prompts des gardes (entrée + sortie)
│   │   └── rateLimit.ts             # Limitation de débit
│   ├── server/
│   │   ├── session.ts               # Client courant
│   │   └── tools/
│   │       ├── hotelTools.ts        # Outils de l'agent + schémas JSON
│   │       └── trainTools.ts        # Outils train (fournisseur simulé)
│   ├── data/
│   │   ├── hotelData.json           # Données de test (clients, chambres, réservations)
│   │   └── trainData.json           # Trains simulés
│   └── components/                  # Interface Svelte
└── routes/
    ├── +page.svelte
    └── api/chat/+server.ts          # Endpoint POST
```
