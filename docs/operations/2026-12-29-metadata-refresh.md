# ORKY : collecte publique bornée et preuves datées

## Réglage
- `SCRAPER_REFRESH_SOURCE=profiles` (par défaut) : données HTML publiques des profils prédéfinis, 24 lectures / 120 s par exécution, une demande par URL, pas de compte/proxy/cookies/challenge ni téléchargement média. L'extracteur ne lit que les structures publiques exactes et les métadonnées OpenGraph d'une URL canonique. Les pages dynamiques peuvent ne fournir aucune donnée.
- `SCRAPER_REFRESH_SOURCE=apify` : activation explicite de l'API Apify existante, potentiellement payante, 6 lancements d'acteur maximum par exécution incluant commentaires. Un HTTP 401/403/429 coupe les appels suivants. Aucun test payant exécuté pour cette correction.
- `SCRAPER_REFRESH_SOURCE=apify-fallback` : même activation explicite, puis profils publics si accès/quotas bloqués ou budget de lancements épuisé. Un 401/403/429 sur la source publique ou une redirection/challenge arrête les lectures publiques ; aucun contournement.

Le paramètre `SCRAPER_AUTO_REFRESH` existant reste indépendant. Le renouvellement quotidien passe le nombre de commentaires à zéro en mode gratuit. Aucun changement de serveur ou de cron réel n'est requis pour les tests locaux ; le déploiement de cette nouvelle version est une étape séparée.

## Provenance
Les requêtes publiques renvoient uniquement un contenu de fiche réellement observé, un PID vidéo exact, une source et une date UTC de lecture. Les métrques non fournies restent nulles/absentes ; zéro strictement renvoyé est une valeur. Une ligne synthétique de présentation n'est plus comptée comme un commentaire. Les commentaires collectés sont séparés du nombre total déclaré par la plateforme.

La nouvelle observation n'hérite jamais des métriques d'un ancien commentaire. Le catalogue est fusionné par identifiants source, puis écrit atomiquement, en conservant les lignes historiques. Une collecte vide ou une archive illisible ne remplace jamais le catalogue. Le champ `lastScraped` reflète désormais uniquement un horodatage d'observation prouvé, pas la date de publication d'une vidéo ou d'un commentaire.

Le radar peut transmettre au sourcing uniquement une observation datée de moins de 7 jours avec les trois compteurs requis par le contrat (vues, likes, commentaires réellement déclarés). Les références anciennes restent consultables, mais leur date n'est jamais renouvelée artificiellement par un appel API de lecture.

## Essai public réel unique
Le 29/12 à partir du poste de développement : lecture publique du profil officiel `https://www.tiktok.com/@tiktok`, limite 1 requête et 12 secondes. Le contenu reçu n'a fourni **aucune référence vidéo exploitable**, ni métrique. Aucun téléchargement vidéo/audio, aucune solution de CAPTCHA et aucun appel Apify. Ce résultat ne certifie pas la disponibilité de données nouvelles en production : si une collecte publique produit zéro ligne, la version précédente reste servie avec son horodatage d'observation éventuel.

## Tests
Banc Python local (réchauffage réseau automatique désactivé pour isoler les fixtures) : 39 tests scraper/API/HTML, dont arrêt Apify 401/403/429, sélection explicite, archive inchangée, fusion historique, zéro vs inconnu, séparation commentaire/fiche. Banc TS pur exécuté via Vitest local : 2 tests de qualification vrai timestamp/compteurs, refus des données anciennes/manquantes. Aucune construction complète ou déploiement.
