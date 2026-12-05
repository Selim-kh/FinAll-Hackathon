# Raskl — Scoring, parrainage et IA

Comment Raskl note les **barbecha** (collecteurs) et les **points de collecte**, comment le parrainage et la fidélité rapportent, et ce que fait chaque modèle d'IA.

Principe : le score s'adapte à la personne. Il est calculé à partir de faits réels, et chaque utilisateur voit pourquoi il a ce score.

Code de référence :
- `app/services/scoring.py` : score collecteur, score point, historique ;
- `app/services/planner.py` : plan IA d'épargne ;
- `app/services/sales.py` : bonus parrainage et fidélité ;
- `app/services/ratings.py` : notes ;
- `app/services/insights.py` : réputation de paiement, photos réutilisées, points inactifs.

---

## 1. Score collecteur (/100)

### 1.1 Quatre axes, à partir de faits vérifiés (6 derniers mois)

| Axe | Ce qu'on mesure (données réelles) |
|---|---|
| **Nachat (activité)** | mois actifs sur 6 · régularité semaine par semaine (1 − coefficient de variation sur 12 semaines) · revenu mensuel ÷ revenu de référence du profil · nombre de points différents (90 j, 3 = plein) |
| **Wallet** | factures payées (3 en 3 mois = plein) · épargne ÷ revenu (10 % = plein) · solde > 0 · **pénalité** si plus de 50 % des ventes sont retirées dans l'heure (× (1 − 0,4 × part)) |
| **Fiabilité** | ventes confirmées ÷ ventes décidées · −0,15 par vente rejetée · −0,2 si fraude confirmée · −0,1 par signalement fondé |
| **Engagements** | avances remboursées (+0,2), en retard (−0,4), en cours (−0,1) |

Ces données n'entrent **jamais** dans le score :
- les points (no9at) et les kilos ;
- le parrainage ;
- les notes (étoiles) ;
- l'âge et le sexe.

### 1.2 Le poids change selon le **profil** choisi à l'inscription

| Profil | Activité | Wallet | Fiabilité | Engagements | Revenu de référence | Pourquoi |
|---|---|---|---|---|---|---|
| **main** — « c'est mon métier » | 35 | 25 | 25 | 15 | 300 DT/mois | la régularité du travail est la meilleure preuve de revenu |
| **extra** — « revenu en plus » | 25 | 30 | 25 | 20 | 150 DT/mois | l'activité pèse moins, la gestion de l'argent plus |
| **occasional** — « quand j'ai le temps » | 15 | 35 | 35 | 15 | 60 DT/mois | on ne lui demande pas d'être régulier ; le wallet et la fiabilité font la preuve |

Les sous-poids de l'activité varient aussi selon le profil. Exemple : la régularité compte 25 % pour *main* et 10 % pour *occasional*.

### 1.3 Le poids **à l'intérieur du wallet** change selon l'**objectif**

| Objectif | Factures | Épargne | Solde | Note |
|---|---|---|---|---|
| famille, équipement, maison, projet | 0,25 | **0,45** | 0,30 | on veut voir l'épargne |
| dettes | **0,45** | 0,20 | 0,35 | on veut voir les factures payées |
| santé | 0,35 | 0,35 | 0,30 | la micro-assurance compte comme épargne |
| aucun | 0,35 | 0,35 | 0,30 | |

### 1.4 Donnée manquante = « inconnu », pas négatif, mais prudent

1. Les axes sans donnée sont exclus, et leur poids est redistribué. Confiance = poids connu ÷ 100.
2. Avec peu de données, le score reste près du milieu :
   - score = 50 + (brut − 50) × min(1, confiance ÷ 0,85) ;
   - quelques semaines parfaites ne valent pas un long historique.

Exemples (démo) :

| Barbech | Profil / objectif | Brut | Confiance | **Score** |
|---|---|---|---|---|
| Ahmed (`B-10452`) | main / équipement | 92 | 85 % | **92** |
| Rim (`22000011`) | main / projet | 83 | 85 % | **83** |
| Walid (`22000013`) | main / famille — retire tout dans l'heure | 58 | 85 % | **58** (wallet 2/25) |
| Karim (`22000012`) | extra / dettes — pas encore de wallet | 75 | 50 % | **65** |
| Imed (`22000014`) | occasional / santé | 92 | 50 % | **75** |

### 1.5 Paliers d'inclusion

1. **Identité** : 1ʳᵉ vente confirmée.
2. **Revenu documenté** : 3 mois actifs.
3. **Prêt à être évalué** : 6 mois et wallet connu.
4. **Formalisation** : palier 3, score ≥ 70 et identité vérifiée.

La décision de crédit reste toujours humaine, chez le partenaire.

### 1.6 Le score bouge en direct, avec la raison

Après chaque événement, `scoring.record()` recalcule le score. Il garde une trace seulement si le chiffre change, avec la raison.

Événements qui déclenchent un recalcul :
- vente confirmée ou payée ;
- facture, recharge, transfert ;
- dépôt dans une cha9a9a ou cha9a9a cassée ;
- dépôt ou retrait au point ;
- signalement fondé.

Sur la page **Score**, l'utilisateur voit :
- la courbe de son score ;
- « Chnowa baddel » : +2, −5… avec la cause ;
- un bloc **« Kifech n7sbou score mte3ek — enti bel dhat »** avec son profil, ses poids, son revenu de référence et l'effet de son objectif.

L'historique de départ est **rejoué** à partir des données de chaque semaine passée (`compute(now=date)`). Il n'est pas inventé.

---

## 2. Score point de collecte (/100, 90 jours)

| Axe | Poids | Calcul |
|---|---|---|
| **Khlas (paiement)** | 35 | 0,6 × part payée sur place + 0,25 × (1 − retard moyen ÷ 7 j) + 0,15 × (1 − dettes ÷ 5) |
| **Thi9a (confiance)** | 25 | 1 − 0,25 × signalements fondés − 0,5 × (taux de refus des déclarations au-delà de 20 %) |
| **Notes des barbecha** | 15 | (moyenne − 1) ÷ 4, à partir de 3 notes |
| **Fidélité** | 15 | part des barbecha qui reviennent (≥ 3 ventes en 90 j) ÷ 0,6 |
| **Activité** | 10 | ventes sur 30 j ÷ 20 · alerte « personne n'y va plus » à 14 j sans vente |

Même règle de prudence que pour les collecteurs : un point avec peu de données reste près de 50.

Démo :

| Point | Score |
|---|---|
| Tunis Recycle | 98 |
| Manouba Plast | 96 |
| Ben Arous (paie en retard) | 69 |
| **La Marsa Eco** (dettes + signalement fondé) | **47** |

Qui voit ce score :
- **le point** sur son tableau de bord, avec « comment s'améliorer » ;
- **l'admin** dans Points et À surveiller ;
- **les barbecha** dans « Win nbi3 ? », avec la réputation de paiement, les étoiles et les prix.

---

## 3. Parrainage et fidélité

### Parrainage (entre barbecha)

| Cas | Parrain | Nouveau |
|---|---|---|
| Inscription avec code ou lien, puis **1ʳᵉ vente confirmée** | +50 | +20 |
| Venu au point ensemble (duo nouveau + membre) | +70 | +40 |
| Duo de deux membres, 1× par jour | +10 | +10 |

Garde-fous :
- **un seul bonus par vente** (le plus élevé) ;
- rien sur une vente à **risque élevé** ;
- bonus « nouveau » une seule fois ;
- pas de cascade (un seul niveau).

Le parrainage **ne touche pas le score financier** : on ne peut pas acheter un score avec ses amis.

L'admin voit dans **À surveiller** :
- les filleuls bloqués depuis plus de 30 jours sans vente ;
- les **parrains suspects** : au moins 3 filleuls, dont moins d'un tiers ont vendu.

### Fidélité, le « parrainage » des points

Quand le **même barbech fait sa 3ᵉ vente confirmée au même point en 30 jours**, le point gagne **+15 points**. C'est au maximum une fois par barbech et par 30 jours, et jamais sur une vente à risque élevé.

Un point qui fait revenir les gens est récompensé, comme un parrain. La fidélité est aussi un axe du score point (15).

Côté collecteur, vendre à **plusieurs** points reste un plus pour l'activité (15 % de l'axe). La raison : une activité vérifiée par plusieurs points est plus dure à truquer avec un seul point complice. Les deux règles ne se contredisent pas : le point est récompensé s'il garde ses barbecha, et le barbech n'est pas pénalisé s'il est fidèle (il perd au plus 15 % de l'axe activité).

---

## 4. Notes (étoiles) entre barbecha et points

Après une vente confirmée, chacun peut noter l'autre une fois : 1 à 5 étoiles et des tags rapides (« Khlas fel wa9t », « Matière mkhallta »…).

On ne demande une note que de temps en temps :
- une invitation à la fois ;
- seulement pour une vente de moins de 14 jours ;
- puis 3 jours de pause.

Les notes s'affichent pour aider à choisir. Elles n'entrent **pas** dans le score collecteur, car elles sont subjectives et faciles à manipuler. Elles comptent pour 15 sur 100 dans le score point, à partir de 3 notes.

---

## 5. L'IA dans Raskl (locale, sans API externe)

| Modèle | Ce qu'il fait | Comment |
|---|---|---|
| **Reconnaissance de matière** | Sur la photo d'un sac : plastique, canettes, carton, verre, ou rien de recyclable | MobileNetV2 (ONNX) comme extracteur + régression logistique. Entraîné sur TrashNet (2 527 photos), **87,2 %** de précision sur 506 photos de test. Si la photo ne correspond pas à la matière déclarée, alerte moyenne. |
| **Photo réutilisée** | La même photo dans deux ventes | pHash (empreinte d'image), distance ≤ 6. Alerte TrustAI, et liste dans **Admin → À surveiller**. |
| **TrustAI** | Risque d'une vente (faible, moyen, élevé) | Règles explicables (poids hors norme, prix ≠ tarif, distance > 15 km, photo absente, réutilisée ou incohérente) + IsolationForest sur les montants. |
| **Plan IA d'épargne** | « Combien mettre, en combien de mois, est-ce que j'y arrive, puis-je avoir un crédit ? » | Simulation Monte Carlo : 1 000 futurs construits en retirant au hasard des semaines réelles du barbech (26 dernières semaines). Pour 3 taux d'épargne adaptés au profil, on obtient la durée médiane, la durée atteinte dans 80 % des cas et la chance de finir en 12 mois. |
| **Prévision de revenu** | Avance sur la semaine prochaine | Moyenne exponentielle × 0,9 (prudent). |

### Taux d'épargne proposés par profil

| Profil | Léger | Conseillé | Rapide |
|---|---|---|---|
| main | 8 % | 12 % | 18 % |
| extra | 12 % | 20 % | 30 % |
| occasional | 15 % | 25 % | 35 % |

### Ce que le plan IA dit à l'utilisateur

C'est sur la page **Ahdefi & cha9a9ati** :
- le plan conseillé : le plus léger qui finit en 12 mois dans 80 % des futurs ;
- si son propre plan est trop lourd pour son profil ;
- les conséquences : chaque mois sauté ajoute environ un mois ; l'argent de la cha9a9a est bloqué ; épargner 10 % fait monter l'axe Wallet ;
- **le crédit** :
  - possible si palier ≥ 3, score ≥ 60 et mensualité ≤ 30 % du revenu sur 24 mois au plus ;
  - le coût supplémentaire est indiqué (15 %, illustratif) ;
  - sinon, il voit ce qui manque.

Exemple (Ahmed, cha9a9a de 300 DT, déjà 180 DT dedans, revenu d'environ 231 DT par mois) : le plan conseillé est 18 DT par mois, terminé avant 07/2027 dans 80 % des cas. Le crédit est possible : environ 69 DT × 2 mois, pour 17 DT de plus que l'épargne.

---

## 6. Ce que voit chaque rôle

| Rôle | Où | Quoi |
|---|---|---|
| Barbech | Score | score, détail des axes, **ses** poids et pourquoi, courbe et causes de chaque changement |
| Barbech | Ahdefi & cha9a9ati | objectif d'inscription, cha9a9at bloquées, plan IA, conséquences, crédit |
| Barbech | Win nbi3 ? | points proches : score point, réputation de paiement, étoiles, prix |
| Point | Tableau de bord | score point, comment l'améliorer, points de fidélité, étoiles reçues, demandes en direct (cloche + notification toutes les 5 s) |
| Point | Tarifet | ses prix au kilo, comparés à la moyenne des autres points (saisis dès l'inscription) |
| Admin | Tableau de bord | bandeau « À surveiller » : alertes, signalements, photos réutilisées, points inactifs, dettes, points à vérifier, parrainages bloqués ou suspects |
| Partenaire | Profils | seulement les barbecha qui ont consenti : score, confiance, attestation |

Les seuils et taux sont ceux du prototype. Ils sont à valider avec les partenaires (IMF, banque, municipalités).
