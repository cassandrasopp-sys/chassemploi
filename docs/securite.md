# Sécurité et protection des données

## Mesures en place

| Sujet | Mise en œuvre |
|---|---|
| Mots de passe | Hachage Argon2id ; 10 caractères minimum |
| Sessions | JWT signé dans un cookie `httpOnly`, `SameSite=Lax`, `Secure` en HTTPS ; invalidation globale au changement de mot de passe |
| CSRF | En-tête `X-Requested-With` exigé sur toute requête modifiante ; CORS limité aux origines déclarées |
| Cloisonnement | Chaque ressource est chargée avec vérification du propriétaire ; réponse 404 sinon |
| Entrées | Validation Pydantic côté API, Zod côté formulaires ; requêtes SQL paramétrées (ORM) |
| Fichiers importés | Type vérifié par signature binaire, taille plafonnée, nom de stockage aléatoire, téléchargement réservé au propriétaire |
| Secrets | Variables d'environnement uniquement ; la clé Claude ne quitte jamais le serveur ; `.env` ignoré par git |
| Limitation de débit | Connexion, inscription, lancement de l'agent, recherches IA, coach |
| Journaux | Adresses email et jetons masqués ; URL des sources jamais journalisées en entier |
| En-têtes | `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Cache-Control: no-store` sur l'API |
| Documentation de l'API | Désactivée en production |
| Injection par contenu | Les prompts indiquent que le texte des annonces, CV et pages web est une donnée ; les outils du coach sont en lecture seule |

## Données personnelles (RGPD)

- **Minimisation** : seules les données saisies ou importées par l'utilisatrice sont conservées. Les contacts recruteurs se limitent à des informations professionnelles publiées, chacune avec sa source.
- **Accès et portabilité** : Paramètres > Compte > « Exporter mes données » (JSON complet).
- **Effacement** : Paramètres > Compte > « Supprimer mon compte » efface profil, candidatures, documents, conversations et fichiers, après confirmation par mot de passe.
- **Sous-traitants** : si une clé Anthropic est configurée, le profil, le texte des annonces et les CV soumis à une analyse sont transmis à l'API Claude. Sans clé, aucune donnée ne quitte l'instance, hormis les requêtes de recherche envoyées aux sources d'offres.
- **Aucune candidature automatique** : l'application n'envoie rien à un employeur. Le statut « Envoyée » n'est posé qu'après confirmation explicite, et distingue une déclaration d'un accusé de réception technique.

## À faire avant une mise en ligne

- Servir en HTTPS et passer `COOKIE_SECURE=true`.
- Générer une `SECRET_KEY` longue et unique.
- Fermer les inscriptions (`ALLOW_REGISTRATION=false`) une fois le compte créé.
- Derrière plusieurs instances d'API, remplacer la limitation de débit en mémoire par un stockage partagé (interface dans `core/rate_limit.py`).
