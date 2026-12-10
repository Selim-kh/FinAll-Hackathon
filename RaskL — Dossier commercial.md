# RaskL — Dossier commercial (grille Tour 2)

Ce dossier complète le *Dossier de concept FINALL*. Il répond aux critères :

- **C2** : valeur et différenciation ;
- **C3** : viabilité économique ;
- **C4** : stratégie d'implémentation ;
- **C5** : pitch.

> **Note sur les chiffres.** Tous les chiffres marqués *(H)* sont des **hypothèses de travail**. Nous les validerons pendant le pilote avec les partenaires.
> Nous préférons montrer notre raisonnement plutôt que des chiffres inventés présentés comme sûrs.

---

## C2 — Proposition de valeur et différenciation

### Une phrase par acteur

| Acteur | Pourquoi il choisit Raskl |
|---|---|
| **Barbech** | Chaque kilo vendu devient une **preuve de revenu**, qui ouvre un wallet, l'épargne, l'assurance puis le crédit. C'est gratuit, en darija, et ça marche même sans smartphone (carte QR). |
| **Point de collecte** | Il attire et **fidélise** plus de barbecha (paiement immédiat, note visible, bonus de fidélité). Il tient des comptes propres sans effort et se construit **son propre dossier de financement**. |
| **Banque / microfinance** | Elle accède à des clients **jusque-là invisibles**, avec un historique de ventes **confirmées par deux parties**, un score **expliqué** et un niveau de confiance. Tout se fait avec le consentement du client et pour un coût d'acquisition faible. |
| **Assureur** | Il distribue une micro-assurance **prélevée au kilo** (5 millimes/kg, opt-in), donc à une population qu'il n'atteint pas aujourd'hui. |
| **Recycleurs, marques, collectivités** | Ils obtiennent des **données traçables** par matière et par gouvernorat. Ils peuvent aussi lancer des campagnes ciblées, par exemple « plus de PET à Sfax ce mois-ci ». |

### Face aux alternatives

| | Cash informel (aujourd'hui) | Banque classique | Microfinance seule | **Raskl** |
|---|---|---|---|---|
| Preuve de revenu | ❌ aucune | ❌ fiche de paie exigée | 🟠 visite d'agent, déclaratif | ✅ ventes confirmées, datées, recoupées |
| Sans smartphone / sans lire | ✅ | ❌ | 🟠 | ✅ carte QR et code, darija |
| Épargne pour un objectif | ❌ | 🟠 | 🟠 | ✅ cha9a9a + plan IA adapté au revenu réel |
| Score compréhensible par la personne | — | ❌ boîte noire | ❌ | ✅ « 3lech » pour chaque point |
| Fraude (faux poids, photos réutilisées) | — | — | 🟠 | ✅ règles, photo pHash, IA matière |
| Coût d'acquisition pour le prêteur | — | élevé | élevé (agents terrain) | **faible** (le dossier arrive prêt) |

**Ce qui nous différencie** : nous ne prêtons pas et nous ne sommes pas une banque.
Nous **fabriquons la donnée de confiance** à l'endroit exact où l'argent du barbech est gagné : le point de collecte.
Les partenaires agréés font le reste. C'est conforme à la circulaire BCT 2026-10, qui interdit le crédit sur les comptes de niveau 1.

---

## C3 — Viabilité économique

### Principe

L'usage de base reste **gratuit pour le barbech**. Ceux qui paient sont ceux qui gagnent de l'argent grâce à la donnée et au réseau.

### Sources de revenus (montants *(H)*)

| Source | Qui paie | Prix *(H)* | Déjà dans le prototype |
|---|---|---|---|
| **Raskl Pro** pour les points | Point de collecte | **29 DT/mois** : historique, export CSV, dossier de financement, agent cash-in/cash-out. La version de base reste gratuite. | Historique, CSV, wallet du point |
| **Commission par dossier financé** | Microfinance / banque | **20 DT** par crédit accordé à un barbech arrivé via Raskl | Portail partenaire, attestation, décision |
| **Commission assurance** | Assureur | **10 %** des cotisations (5 millimes/kg) | Opt-in, cotisation au kilo |
| **Frais de transfert** | Utilisateur qui envoie | **1 %** (min 0,100 DT, max 1 DT) | ✅ en place |
| **Campagnes sponsorisées** | Recycleurs, marques (REP / emballages) | **~2 500 DT** par campagne (bonus sur une matière ou un gouvernorat) | Défi des gouvernorats, points |
| **Rapports anonymisés** | Municipalités, recycleurs, programmes publics | **~6 000 DT/an** par client | Tableau de bord admin par gouvernorat et par matière |

### Coûts *(H)*

| Poste | Pilote (3 mois) | Année 2 |
|---|---|---|
| Équipe (2 en pilote, 5 en année 2) | 12 000 DT | 120 000 DT |
| Hébergement + SMS OTP + sauvegardes | 600 DT | 12 000 DT |
| Cartes QR imprimées (~0,5 DT/carte) | 150 DT | 6 000 DT |
| Terrain : formation des points, onboarding | 4 000 DT | 24 000 DT |
| Juridique / conformité (BCT, INPDP) | 3 000 DT | 10 000 DT |
| **Total** | **≈ 20 000 DT** | **≈ 172 000 DT** |

### Scénario année 2 *(H)*

Hypothèses : 300 points et 12 000 barbecha actifs, soit environ la moitié des ~25 000 estimés.

| Revenu | Calcul | Montant |
|---|---|---|
| Raskl Pro | 300 points × 50 % payants × 29 DT × 12 | 52 200 DT |
| Dossiers financés | 12 000 × 15 % financés × 20 DT | 36 000 DT |
| Assurance | 12 000 × 25 % opt-in × 6 DT de commission/an | 18 000 DT |
| Transferts | 12 000 × ~2 DT/an | 24 000 DT |
| Campagnes | 12 × 2 500 DT | 30 000 DT |
| Rapports | 4 clients × 6 000 DT | 24 000 DT |
| **Total** | | **≈ 184 000 DT** |

**Point mort : vers la fin de l'année 2** (≈ 184 k DT de revenus contre ≈ 172 k DT de coûts).

| Si… | Alors… |
|---|---|
| Seulement 25 % des points paient Raskl Pro | il manque ~26 000 DT : le point mort glisse d'environ 6 mois |
| Aucune campagne sponsorisée | il manque 30 000 DT : il faut ~2 000 barbecha actifs de plus |
| Le partenaire paie 40 DT par dossier au lieu de 20 | +36 000 DT : point mort dès le milieu de l'année 2 |

**Financement du pilote (≈ 20 000 DT)** :
- prix de hackathon ;
- subvention d'un programme d'inclusion financière ou d'économie circulaire ;
- pilote co-financé par la microfinance partenaire, pour qui il représente un coût d'acquisition de clients.

**Ce qui reste à valider pendant le pilote** :
1. Le prix que les points acceptent de payer.
2. La commission par dossier acceptée par le partenaire.
3. Le taux d'opt-in à l'assurance.

---

## C4 — Stratégie d'implémentation

### Feuille de route

| Phase | Durée | Périmètre | Objectif |
|---|---|---|---|
| **0. Préparation** | Mois 0 | 1 microfinance partenaire signée, 10 points recrutés dans le Grand Tunis (40 % des barbecha y travaillent), statut d'agent BCT clarifié | Cadre légal et partenaire |
| **1. Pilote** | Mois 1–3 | **10 points, 300 barbecha**, argent réel via le partenaire, cartes QR remises au point | Prouver l'usage et la qualité de la donnée |
| **2. Extension** | Mois 4–12 | **60 points, 3 000 barbecha**, Grand Tunis + Sfax, 2e partenaire (assurance), première campagne sponsorisée | Prouver le modèle économique |
| **3. National** | Année 2 | **300 points, 12 000 barbecha**, 6+ gouvernorats, Raskl Pro payant, rapports pour les collectivités | Point mort |

### KPI du pilote : « on continue si… »

| KPI | Cible à 3 mois |
|---|---|
| Barbecha avec au moins 1 vente confirmée par semaine | **≥ 60 %** |
| Barbecha avec ≥ 3 mois d'historique (palier 2) | **≥ 150** |
| Dossiers transmis au partenaire avec consentement | **≥ 30** |
| Remboursement des premières avances | **≥ 95 %** |
| Points actifs chaque semaine | **≥ 8 / 10** |
| Alertes de fraude traitées en moins de 48 h | **≥ 90 %** |
| Barbecha qui reviennent au même point (fidélité) | **≥ 50 %** |

### Comment on passe du prototype au réel

1. **Argent réel.** Le wallet simulé est remplacé par le compte de paiement de niveau 1 du partenaire (plafond 1 500 DT). Raskl garde le rôle de couche de données et d'interface.
2. **Points de collecte = agents.** Ils font déjà le cash-in et le cash-out dans le prototype. Il reste à valider avec la BCT et le partenaire quels points peuvent devenir agents.
3. **Données personnelles.** Il faut déclarer le traitement auprès de l'INPDP (loi organique 2004-63). Le consentement par partenaire et révocable est déjà dans l'app.
4. **Technique.** Passage de SQLite à PostgreSQL, SMS OTP via un fournisseur (et non plus Phone Link), sauvegardes. La logique métier ne change pas.
5. **Terrain.** Une demi-journée de formation par point. Le point inscrit les barbecha sans téléphone et leur remet la carte.

### Risques et réponses

| Risque | Réponse |
|---|---|
| Les points n'adhèrent pas | Version de base gratuite, bonus fidélité, note visible par les barbecha, dossier de financement du point |
| Fraude (faux poids, collusion point–barbech) | Règles et alertes (> 300 kg, photo réutilisée, écart de prix), confirmation par les deux parties, revue admin, signalements |
| Le partenaire ne fait pas confiance au score | Score expliqué, niveau de confiance affiché, pondérations validées avec lui pendant le pilote |
| Données sensibles | Consentement par partenaire, PIN, journal d'audit, aucune donnée partagée sans accord |

---

## C5 — Pitch (3 minutes)

Le pitch suit la démo réelle, avec les comptes du seed.

| Temps | Qui parle / quoi montrer | Texte |
|---|---|---|
| **0:00–0:25** | Une photo d'un barbech | « En Tunisie, environ 25 000 barbecha ramassent nos bouteilles. Ils travaillent tous les jours, mais pour une banque, ils n'existent pas : aucune trace de revenu, donc ni épargne, ni assurance, ni crédit. » |
| **0:25–0:45** | Écran d'accueil Raskl | « Raskl transforme chaque vente en preuve de revenu. Nous ne sommes pas une banque : nous créons la donnée de confiance là où l'argent est gagné, au point de collecte. » |
| **0:45–1:20** | **Point** 71000001 → *Bi3a jdida* → carte B-10452 → 12 kg plastique → PIN 1234 → reçu | « Ahmed n'a pas de smartphone. Il a une carte. Le point pèse, Ahmed tape son PIN : la vente est confirmée par les deux, payée sur son wallet. » |
| **1:20–1:55** | **Barbech** B-10452 → score 90 → « 3lech » → objectif charrette avec le plan IA | « Chaque vente nourrit un score que la personne **comprend** : pourquoi 90, quoi faire pour monter. L'IA calcule en combien de mois il aura sa charrette, à partir de son vrai revenu. » |
| **1:55–2:20** | **Admin** → À surveiller → photo utilisée deux fois | « La confiance se protège : la même photo est utilisée dans deux ventes, et l'admin le voit tout de suite. » |
| **2:20–2:40** | **Partenaire** → profil avec consentement → attestation | « La microfinance reçoit un dossier prêt, avec consentement. Son coût pour trouver un client baisse fortement. » |
| **2:40–3:00** | Slide modèle + pilote | « Gratuit pour le barbech. Ce sont les points, les partenaires et les campagnes qui paient. Prochaine étape : un pilote de 3 mois, 10 points, 300 barbecha, une microfinance. **Raskl — khedmtek 3andha 9ima.** » |

### Slides minimum (5)

1. Le problème : le chiffre de 25 000 et une photo.
2. La solution : le parcours d'une vente en 4 icônes.
3. *(démo live)*
4. Le modèle économique : qui paie quoi, et le point mort en année 2.
5. Le pilote, ses KPI et ce que nous demandons au jury ou aux partenaires.

### Secours sur scène

- Si le réseau tombe : la démo tourne en local (`localhost:8000`). Un seed rapide remet tout en état.
- Le SMS n'est pas nécessaire à la démo, car on utilise des comptes existants.

### Questions probables du jury

| Question | Réponse courte |
|---|---|
| Pourquoi un point paierait ? | Il ne paie que la version Pro (29 DT/mois), et seulement s'il en gagne plus : plus de barbecha fidèles, un dossier de financement. |
| Et si le point et le barbech trichent ensemble ? | Seuils, photos, écarts de prix, ventes dans plusieurs points, signalements et revue humaine. Une anomalie n'est pas une preuve : la personne peut contester. |
| Vos chiffres sont-ils sûrs ? | Non : ce sont des hypothèses marquées comme telles. Le pilote sert justement à les valider, avec des KPI clairs. |
| Pourquoi pas juste la microfinance ? | Elle n'a pas la donnée de terrain. Nous, nous l'avons, confirmée par deux parties, chaque semaine. |
