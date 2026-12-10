# RaskL — Dossier de concept FINALL

Dec 5, 2026 · @ines

## L'idée en une phrase

**Raskl**** transforme chaque vente d'un barbécha en preuve de revenu, pour lui ouvrir un wallet, l'épargne, l'assurance et, quand c'est adapté, le crédit — avec ou sans smartphone.**

**Problème.** Il n'existe pas de chiffre officiel, mais la chambre nationale des collecteurs (Utica) estime les barbéchas à [environ 25 000, dont 40 % dans la capitale](https://malaymail.com/news/world/2025/07/28/plastic-picking-spreads-as-lifeline-for-poor-and-migrants-to-survive-in-tunisia/185484) (AFP, juillet 2025). Le kilo de bouteilles plastiques se vend 0,5 à 0,7 DT. Ils travaillent, mais leur revenu ne laisse pas de trace : difficile de prouver un revenu, de s'assurer ou d'obtenir un crédit. Les petits points de collecte ont le même problème avec leur chiffre d'affaires.

**Le nom.** Raskl vient de « raskala », le recyclage en darija.

## Les objectifs

Raskl vise à la fois l'inclusion financière et une Tunisie plus écologique.

| Objectif | Ce que fait Raskl |
| --- | --- |
| Identité financière | Un profil qui peut mener à un compte, via un partenaire agréé |
| Traçabilité et organisation | Chaque vente, paiement et point est enregistré |
| Parrainage | Faire entrer ceux qui sont encore en dehors |
| Services | Factures, épargne, assurance, financement |
| Accessibilité | Darija, voix ou clavier, carte sans smartphone |
| Sécurité | PIN, consentement, détection de fraude |
| Écologie | Mesurer la collecte par matière et récompenser les gouvernorats les plus engagés |

## La solution

Un seul compte par personne, quatre espaces selon le rôle.

| Acteur | Ce qu'il fait | Ce qu'il gagne |
| --- | --- | --- |
| Collecteur (barbécha) | Vend, épargne, paie, parraine | Revenu prouvé, points, accès aux services |
| Point de collecte | Inscrit, pèse, enregistre, paie | Plus de fournisseurs, points, profil d'entreprise |
| Partenaires financiers (banque, microfinance, assurance, paiement) | Consultent les profils avec consentement | Des clients enfin évaluables |
| Admin Raskl | Vérifie les points, traite les alertes | Un réseau fiable |

**Deux accès, les mêmes droits**

- **Avec smartphone :** inscription par téléphone et OTP/PIN, QR personnel, tout se fait à la voix.
- **Sans smartphone :** le point de collecte crée le compte et remet une carte avec QR et code (ex. B-10452). La carte perdue se remplace, l'historique reste.

**Parcours d'une vente**

1. Identification : scan du QR, saisie du code ou téléphone vérifié.
2. Saisie : le collecteur le dit en darija, ou l'employé le saisit (matière, poids, prix, photo).
3. Confirmation : validation par l'autre partie, ou reçu et PIN sans smartphone.
4. Paiement : en espèces ou sur le wallet ; la vente, le paiement et le dépôt sont tracés séparément.
5. Mise à jour : historique, points et profil financier. Une vente saisie par les deux parties compte une seule fois.

## Wallet, voix et scoring

**Wallet :** recevoir, envoyer, retirer, payer les factures (STEG, SONEDE, téléphone), recharger, épargner pour un objectif, voir revenus et dépenses.

**Voix en darija (aussi en arabe et français) :** « bi3t 3achra kilo plastique », « 9addech 3andi fel compte », « n7eb nkhalles factourat el STEG », « n7eb nlem 300 dinar ». L'assistant comprend, répète, demande confirmation, puis répond à la voix. Tout paiement ou retrait exige en plus le PIN.

**Quatre briques IA :** voix vers transaction, score explicable, coach financier, détection d'anomalies.

**Score collecteur sur 100** (pondérations de prototype, à valider avec un partenaire) :

| Dimension | Ce qu'on mesure | Poids |
| --- | --- | --- |
| Activité économique | Régularité des ventes, revenu vérifié, mois actifs | 35 |
| Gestion du wallet | Rythme des retraits, argent disponible jusqu'au revenu suivant, factures, épargne | 25 |
| Fiabilité | Ventes confirmées, litiges, anomalies vérifiées | 25 |
| Engagements | Remboursements et crédits en cours | 15 |

- Retirer tout d'un coup ou payer en espèces n'est pas pénalisé en soi. Le score observe la trésorerie sur la durée ; factures et épargne ajoutent de la preuve.
- Une donnée absente est « inconnue », pas négative : son poids est réparti sur les autres, avec un niveau de confiance affiché.
- Les points, le poids collecté et les parrainages n'entrent jamais dans le score.
- Le score explique et recommande. La décision de crédit reste humaine, chez le partenaire.

**Score point de collecte :** chiffre d'affaires, collecteurs actifs, régularité, paiements honorés, ancienneté, documents. Il ouvre la voie au compte professionnel, au fonds de roulement, au financement d'une balance ou d'un local et à l'assurance.

**Parcours d'inclusion** (seuils illustratifs)

| Palier | Condition | Ouvre |
| --- | --- | --- |
| 1. Identité | Compte créé, 1re vente confirmée | Wallet, points |
| 2. Revenu documenté | 3 mois actifs | Attestation d'activité, micro-épargne, micro-assurance |
| 3. Prêt à être évalué | 6 mois, trésorerie suivie | Dossier microcrédit individuel ou de groupe (crédit partagé) |
| 4. Formalisation | Activité stable et documents réunis | Statut auto-entrepreneur si éligible, compte bancaire, financement plus grand |

**Exemple de coach.** Ahmed gagne environ 400 DT par mois et veut une charrette à 400 DT. En épargnant 50 DT par mois, il l'a en 8 mois. S'il vise un crédit, le coach estime d'abord la mensualité supportable après ses dépenses essentielles.

## Trois innovations : protéger, avancer, guider

Raskl protège le collecteur, l'aide à passer une semaine difficile et lui montre où mieux gagner.

| Idée | Comment ça marche | Garde-fous |
| --- | --- | --- |
| **Micro-assurance au kilo** | Quelques millimes par kilo vendu paient une assurance accident. Exemple fictif : 5 millimes × 600 kg = 3 DT par mois, sans grosse prime à avancer. | Assureur agréé, accord du collecteur, montant visible sur le ticket. Prix, couverture et mois sans vente à définir avec l'assureur. |
| **Avance sur collecte** | L'IA prévoit le revenu de la semaine prochaine et propose une petite avance, remboursée sur les ventes suivantes. Exemple : 100 DT prévus, avance de 25 DT au maximum, 20 % retenus sur chaque vente. | Accordée par une institution de microfinance, pas par Raskl ni à découvert sur le wallet. 3 mois d'historique, une seule avance à la fois, coût annoncé avant l'accord. |
| **Carte des meilleurs coins** | L'IA indique les zones et les heures riches en carton ou en plastique (marchés, cafés, fins de fête) et conseille un itinéraire. | Données regroupées par zone, sans suivi public des personnes. Collecteurs répartis entre les zones, lieux dangereux exclus. |

**L'avance comme premier crédit.** Elle vise un premier accès au crédit, avec un dossier léger construit à partir de l'historique Raskl. L'identité et le consentement restent nécessaires, et une mauvaise semaine doit permettre de rembourser plus lentement.

**Dans le prototype :** les trois fonctions utilisent des données simulées. En darija : « Assurance mte3i », « Tasbi9a » et « Win nal9a akther? ».

## Parrainage, confiance et continuité

**Parrainage gagnant-gagnant**

| Type de parrainage | Comment ça marche | Points (illustratifs) |
| --- | --- | --- |
| Individuel | Le nouveau donne le code du parrain, dans l'app ou au point de collecte | Parrain 50, nouveau 20, après sa 1re vente confirmée |
| Duo avec un nouveau | Deux personnes ont collecté ensemble et l'une n'était pas encore inscrite : le point crée son compte sur place | Bonus extra : membre 70, nouveau 40 |
| Duo entre membres | Un ticket, deux codes | 10 chacun, une fois par jour au maximum |
| Groupe | 3 personnes ou plus, objectif de collecte ou d'épargne commun | 100 à partager quand l'objectif est atteint |
| Point de collecte | Le point inscrit ou accueille un nouveau collecteur actif | Point 30 |
| Campagne sponsorisée | Une entreprise finance un défi de propreté dans un quartier | Selon le sponsor |

**Exemple de duo avec un nouveau.** Ahmed arrive avec Sami, qui n'est pas inscrit. Le point crée le compte de Sami (carte ou téléphone), puis un seul ticket porte les deux codes. La vente de 12 DT est partagée 50/50, soit 6 DT chacun. Les deux confirment avec leur PIN et reçoivent le bonus extra.

**Garde-fous :** adultes uniquement, identité vérifiée, bonus « nouveau » accordé une seule fois par personne, un seul bonus par vente (le plus élevé du parrainage), aucun bonus sur une vente en cours de vérification.

- **Un seul niveau de parrainage**, sans commissions en cascade.

**Niveaux Green, Silver, Gold :** les points donnent gants, sacs, charrettes, transport et remises. Des entreprises sponsorisent des campagnes de propreté et de collecte.

**Mineurs :** pas de compte, de points liés à la collecte ni de crédit. Ils participent seulement à la sensibilisation, par exemple dans les écoles.

**TrustAI (fraude)**

| Risque | Parade |
| --- | --- |
| Fausse vente ou poids gonflé | Double confirmation, photo, balance, comparaison avec l'historique et les reventes du point |
| Doublon | Identifiant unique par transaction |
| Faux comptes et faux parrainages | Vérification d'identité, analyse du réseau, bonus après activité réelle |
| Collusion collecteur et point | Détection d'anomalies (règles et Isolation Forest), contrôles aléatoires |
| Vol de carte ou de compte | PIN, désactivation de la carte, journal d'audit |

Risque faible : validé. Moyen : provisoire, points en attente. Élevé : vérification humaine. Une anomalie n'est pas une preuve, et le collecteur peut contester.

**AlwaysOn (pannes)**

- QR illisible : saisie du code ou recherche par téléphone.
- Pas d'Internet : enregistrement local « en attente », puis synchronisation sans double comptage.
- Système en panne : reçu papier numéroté, ressaisi et vérifié ensuite.
- Aucun solde n'est crédité sans confirmation du serveur.

## Score écologique et défi des gouvernorats

Chaque kilo vérifié rapporte des points écologiques selon sa matière, et les gouvernorats sont classés chaque mois.

| Matière | Points écologiques par kg (illustratifs) |
| --- | --- |
| Plastique | 10 |
| Canettes et métaux | 8 |
| Carton et papier | 5 |
| Verre | 4 |

- **Classement équitable :** 60 % points écologiques par collecteur actif, 25 % diversité des matières, 15 % progression sur le mois précédent.
- **Prix du gouvernorat gagnant :** équipements de tri, matériel pour les collecteurs ou action de propreté, financés par des sponsors ou des partenaires publics à trouver.
- **Règles :** seules les ventes à confiance forte comptent. Les déchets dangereux sont exclus.
- **Séparation :** ce score écologique n'entre jamais dans le score financier.

## Interface en darija

Toute l'interface, sur téléphone comme sur desktop, est en darija écrite en lettres latines et chiffres, comme les Tunisiens écrivent sur Facebook (3, 7, 9). Chaque écran a de grandes icônes et un bouton vocal pour ceux qui ne lisent pas.

| Texte à l'écran | Sens |
| --- | --- |
| Aslema, chnowa t7eb ta3mel? | Bonjour, que veux-tu faire ? |
| Ana barbech / Ana point de collecte | Choix du rôle |
| Bi3a jdida | Nouvelle vente |
| Flousi | Mon argent |
| Nkhalles factoura | Payer une facture |
| No9ati | Mes points |
| Jib sa7bek | Parrainer un ami |
| Lamit m3a sa7bi | Collecte à deux |
| Akked bel code serri | Confirmer avec le PIN |
| Tartib el wileyet | Classement des gouvernorats |
| 3aweni | Aide |

## Prototype : le parcours complet

Trois supports partagent les mêmes comptes : **l'app téléphone** (collecteur), **l'app desktop** (point de collecte, avec une vue admin) et **la carte physique** (collecteur sans téléphone).

**La carte.** Recto : logo, nom, code (B-10452), grand QR, niveau. Verso : « À présenter dans un point partenaire », code de parrainage, « Ne partagez jamais votre PIN ». Le QR ne contient que l'identifiant.

1. **Connexion :** choix « Collecteur » ou « Point de collecte ».
2. **Inscription sans téléphone :** l'employé saisit le nom et la pièce d'identité, le collecteur tape son PIN, la carte s'affiche prête à imprimer.
3. **Avant la vente (avec téléphone) :** le collecteur parle en darija ou prend une photo ; l'app propose les matières et les points qui les achètent.
4. **Identification :** le point scanne le QR avec la webcam ou saisit le code ; nom et photo s'affichent.
5. **Pesée :** une photo et un poids par matière ; le tarif du point calcule les montants.
6. **Confirmation :** le ticket est lu en darija ; validation sur le téléphone, ou PIN sur le poste du point avec la carte seule.
7. **Paiement :** espèces ou wallet simulé, puis reçu avec QR.
8. **Mise à jour :** wallet, historique, points et score changent sur les deux apps.
9. **Après la vente :** solde, facture simulée, objectif d'épargne, coach vocal ; avec la carte seule, au point avec le PIN.
10. **Fraude :** une vente anormale passe en rouge et attend une vérification humaine.

**Exemple de ticket** (prix de démonstration) : plastique 10 kg, 6 DT ; verre 20 kg, 2 DT ; canettes 2 kg, 4 DT ; total 12 DT.

**Carte seule et wallet réel.** La carte donne l'historique, les points, le score et le paiement en espèces. Le wallet réel s'active quand les conditions du partenaire sont remplies : la fiche d'un compte de niveau 1 semble exiger un numéro de téléphone (à confirmer).

### Démo en 3 minutes

1. Inscrire Ahmed, sans téléphone, et montrer sa carte.
2. Son ami Sami, nouveau, arrive avec lui : le point crée son compte.
3. Enregistrer les trois matières sur un ticket à deux ; chacun tape son PIN.
4. Passer sur le téléphone de Sami : bonus de parrainage et commande en darija.
5. Montrer le score d'Ahmed et son objectif charrette avec un historique préchargé, annoncé comme tel.
6. Déclencher l'alerte avec une vente de 2 000 kg.

**Réel dans le prototype :** connexion, carte et QR, vente, ticket, PIN, points, synchronisation. **Simulé :** argent, factures, partenaires, historique passé. **Secours sur scène :** une phrase tapée et une photo préchargée.

## Faisabilité et pitch FINALL

**Cadre légal.** Raskl n'est ni une banque ni un prêteur : il s'adosse à des partenaires agréés. La [circulaire BCT 2026-10](https://businessnews.com.tn/wp-content/uploads/2026/09/yA1IYG-Cir_2026_10_fr.pdf) du 25 septembre 2026 prévoit des comptes de paiement de niveau 1 plafonnés à 1 500 DT, que des agents détaillants peuvent ouvrir. Elle interdit tout crédit sur ces comptes : le crédit passe donc par une banque ou la microfinance. Question à valider : quels points de collecte peuvent devenir agents ? Le [régime auto-entrepreneur](https://businessnews.com.tn/?p=1407446) est une piste de formalisation, avec affiliation à la CNSS, sous conditions d'éligibilité. Les données ne sont partagées qu'avec consentement.

**Revenus du modèle :** campagnes sponsorisées, abonnement avancé pour les points de collecte, commissions de partenaires là où la loi le permet, rapports anonymisés. L'usage de base reste gratuit pour le collecteur.

**MVP du hackathon** (argent simulé, données fictives)

| Priorité | À construire |
| --- | --- |
| Indispensable | Rôles collecteur et point, carte QR, saisie de vente, voix darija vers transaction, wallet simulé, score expliqué |
| Important | Parrainage, objectif d'épargne et coach, alerte de fraude |
| Si le temps le permet | Mode hors ligne, tableau de bord partenaire |

**Technique :** application web responsive en React, FastAPI, PostgreSQL, reconnaissance vocale et LLM pour extraire la darija, score à règles transparentes, Isolation Forest sur données synthétiques.

**Questions du jury**

| Question | Réponse |
| --- | --- |
| Pourquoi une banque vous croirait ? | Ventes confirmées, traçables, recoupées, avec un niveau de confiance |
| Pourquoi l'IA ? | Voix pour ceux qui ne lisent pas, anomalies, score explicable |
| Sans smartphone ? | Carte, code et point de collecte |
| Pourquoi un point adhérerait ? | Plus de fournisseurs, comptes clairs, son propre dossier de financement |
| Quel premier pas ? | Un pilote dans un quartier avec quelques points et une institution partenaire |

**Slogan :** *Raskl — chaque collecte construit un avenir.* Raskl: khedmtek 3andha 9ima

> **Suite :** chiffres du modèle économique, feuille de route du pilote avec KPI et script du pitch dans [RaskL — Dossier commercial](RaskL%20—%20Dossier%20commercial.md).
