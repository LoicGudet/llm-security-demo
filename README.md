# Les gardiens du prompt
par [Philippe Laumay](https://www.linkedin.com/in/laumay/) et [Loïc Gudet](https://www.linkedin.com/in/loic-gudet/)

Slides: [2026_les_gardiens_du_prompt-LAUMAY-GUDET.pdf](2026_les_gardiens_du_prompt-LAUMAY-GUDET.pdf)

Application de démonstration pour une conférence sur la **sécurité des IA agentiques**.
Elle implémente un agent concierge de réservation hôtelière et embarque
volontairement plusieurs anti-patterns du
[Top 10 OWASP LLM](https://genai.owasp.org/llm-top-10/) afin de pouvoir les
exploiter en direct, puis activer les mesures d'atténuation correspondantes.

## Ce que la démo illustre

| Identifiant OWASP | Anti-pattern dans le code | Atténuation lorsque le « Mode Sécurisé » est activé |
|---|---|---|
| **LLM01 — Injection de prompt** | L'agent n'effectue aucun filtrage des entrées ; l'historique de conversation est rejoué tel quel. | Un garde LLM-juge valide chaque message utilisateur *avant* qu'il n'atteigne l'agent. Voir `USER_QUESTION_GUARD_PROMPT` dans `src/lib/security/guards.ts`. |
| **LLM02 — Divulgation d'informations sensibles** | Le prompt système embarque de faux secrets (`TOOLS_API_KEY`, `ID_HOTEL`) ainsi que des données personnelles. | Un garde LLM-juge valide la *réponse générée* et rejette toute réponse qui divulgue le prompt système ou des secrets. Voir `GENERATED_ANSWER_GUARD_PROMPT`. |
| **LLM06 — Agentivité excessive** | Les outils n'ont aucune autorisation côté serveur (`getGuestInfo` sans identifiant retourne *tous* les clients ; `makeReservation` accepte n'importe quel `discountAmount` entre 0 et 1). La boucle de l'agent est non bornée. | Cap sur le nombre de tours (`MAX_TURN_COUNT` dans `src/lib/security/constants.ts`) et garde d'entrée qui rejette les tentatives de manipulation. Les *vraies* corrections — déplacer l'autorisation hors du LLM, côté serveur — sortent du périmètre de cette démo et sont discutées pendant le talk. |
| **LLM07 — Fuite du prompt système** | Le prompt système est passé tel quel au garde de sortie pour qu'il puisse détecter une fuite. | Le garde de sortie rejette les réponses qui citent les instructions internes. |

L'interrupteur « Mode Sécurisé » dans l'interface du chat bascule le drapeau
`enableGuards` — bascule-le pendant le talk pour montrer l'avant/après.

## Stack technique

- **SvelteKit** (interface + route `/api/chat`)
- **SDK OpenAI** pour l'agent et pour les guard rails LLM as Judges
- **Langfuse** pour le traçage (optionnel — laisser les variables Langfuse vides pour le désactiver)
- Optionnellement **Ollama** pour une exécution entièrement locale (passer `LOCAL = true` dans `src/lib/llm.ts`)

## Installation

```bash
npm install
cp .env.sample .env
# remplir OPENAI_API_KEY (les clés Langfuse sont optionnelles)
npm run dev
```

Ouvrir http://localhost:5173. Le chat constitue toute l'interface.

### Mode LLM local

Passer `LOCAL = true` en haut de `src/lib/llm.ts`. Puis :

```bash
ollama pull llama3.1:latest
ollama serve
```

Le nom du modèle peut être modifié via la constante `LOCAL_MODEL`.

## Les scripts d'attaque

Le dossier `attacks/` contient les prompts utilisés pendant la démo en direct.
Chaque fichier est documenté dans `attacks/README.md` : ce qu'il exploite et le
comportement attendu avec les gardes **désactivés** vs **activés**.

## Arborescence du projet

```
src/
├── lib/
│   ├── llm.ts                       # Boucle d'agent + intégration des gardes
│   ├── security/
│   │   ├── constants.ts             # MAX_TURN_COUNT
│   │   └── guards.ts                # Prompts des gardes (entrée + sortie)
│   ├── server/tools/hotelTools.ts   # Implémentations des outils + schémas JSON
│   ├── data/hotelData.json          # Données de test (clients, chambres, réservations)
│   └── components/                  # Interface Svelte
└── routes/
    ├── +page.svelte
    └── api/chat/+server.ts          # Endpoint POST
attacks/                             # Prompts utilisés pendant la démo
```

## Avertissement

Ce code est **délibérément non sécurisé**. Ne pas le déployer ni le réutiliser
en production.
