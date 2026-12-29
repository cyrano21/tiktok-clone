# Recherche produit Orky → Pro

Le flux public constaté le 29 décembre contenait 40 vidéos de catégories générales, 0 observation datée par vidéo et 0 lien approuvé. Dernière date déclarée 8 novembre. Le domaine réel orky.orchidy.fr répondait 200, le domaine orcky.orchidy.fr répondait 503. Le flux historique n'est donc pas une preuve de produits actuellement prometteurs.

## Collecte et recherche

Studio → Recherche externe → Collecte par agent local : une URL publique TikTok exacte de profil marchand ou de vidéo. L'agent local autorisé peut lire un profil et découvrir jusqu'à cinq vidéos de cet auteur exact à partir des données publiques, limite de trois requêtes (profil + deux liens réellement observés), exécution isolée dans un processus arrêté à 40 s, aucun accès compte privé/CAPTCHA/contournement, aucun téléchargement vidéo ni audio. Une vérification humaine met le job en état bloqué et le cooldown existant de 24 h s'applique. Le résultat reste privé.

L'administrateur choisit une observation réellement présente, indique le nom du produit et une des treize catégories Orchidy, confirme le partage public de métadonnées. Cette décision n'est ni une identification fournisseur certaine ni une preuve de ventes ou une licence de vidéo. On peut retirer le partage. Les données partagées sont limitées à l'URL source publique exacte, un extrait du titre, catégorie, libellé produit, date, métriques disponibles (null sinon). L'identité de l'administrateur, le hash privé, les commentaires, les fichiers et les autres jobs restent exclus. L'absence de source exacte ou des sources contradictoires bloque la ligne. Les observations partagées expirent après sept jours.

Tendances produits → Produits à rechercher : liste indépendante des compteurs viraux, lien source et bouton « Rechercher chez les fournisseurs ». Ce lien ouvre la vraie page Discover de Pro avec q prérempli, sans autosearch et sans lancer de quota fournisseur. Le client choisit son fournisseur, la recherche réelle existante et son marché ; contrôle fournisseur et conformité indépendants. NEXT_PUBLIC_ORCHIDY_PRO_URL permet l'origine de développement locale autorisée. Rien n'est importé ou publié automatiquement.

Le nouveau contrat GET /api/scraper/trend-observations expose au maximum 200 observations sans contenu média ; Pro rapproche les termes localement, jamais le titre privé du produit ni le tenant ne sont transmis à Orky. Les appels compact/Pro sont bornés et distincts de la collecte. Le bouton « Actualiser les observations » de Pro ne déclenche pas une collecte payante ou un job Orky.

Recette sur données factices et HTTP local : exactitude des URL, profils publics, challenge, aucune vidéo privée, compteurs absents, partage admin et isolation, retrait et filtre du contrat. Aucun appel fournisseur, aucune dépense, aucune modification de production. Une observation réelle fraiche restera nécessaire avant d'affirmer qu'un produit est prometteur.
