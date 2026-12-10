# Raskl — Guide de démo devant le jury

Ce document explique, pas à pas, ce qui se passe dans l'application quand on teste chaque cas, pourquoi le système est construit comme ça, et comment le défendre.

Rappel important avant toute démo :
- l'argent, les partenaires et les personnes sont **simulés** (données de démo) ;
- pour repartir de zéro : `.venv/Scripts/python.exe -m scripts.seed` (attention : cela efface aussi les comptes créés à la main) ;
- les scores cités ici sont ceux de la démo à la date de rédaction ; ils peuvent bouger de quelques points selon le jour où tu testes, parce que le score regarde les 6 derniers mois glissants.

---

## 1. Le sujet en une phrase (à dire au jury)

- **Problème** : le barbech (collecteur informel de déchets recyclables) gagne de l'argent tous les jours, mais il n'a **aucune preuve de revenu**. Sans preuve, pas de compte, pas d'épargne, pas d'assurance, pas de crédit. Beaucoup n'ont pas de téléphone, lisent peu, et parlent darija.
- **Idée** : chaque vente pesée et confirmée dans un point de collecte devient une **preuve de revenu vérifiée par un tiers** (le point). Ces preuves construisent un **score explicable**, qui ouvre petit à petit le wallet, l'épargne, la micro-assurance, l'avance et enfin un dossier de crédit chez un partenaire.
- **Raskl ne prête jamais d'argent** : il fournit la preuve. La décision de crédit reste **humaine**, chez le partenaire (banque, microfinance).
- **Cibles** :
  - tous les types de barbecha : ceux dont c'est le métier principal, ceux qui ont un autre revenu, les occasionnels (étudiants, retraités), avec ou sans téléphone ;
  - les points de collecte : ils deviennent des **agents financiers de proximité** (dépôt et retrait cash, inscription assistée, impression de cartes) et sont eux aussi notés.
- **ODD (objectifs de développement durable)** :
  - ODD 1 (pas de pauvreté) et ODD 8 (travail décent) : revenu documenté, formalisation progressive ;
  - ODD 10 (inégalités) : inclusion de personnes sans téléphone, sans compte, peu alphabétisées ;
  - ODD 5 (égalité) : l'âge et le sexe n'entrent **jamais** dans le score ;
  - ODD 11, 12 et 13 (villes durables, consommation responsable, climat) : chaque kilo est tracé par matière et par gouvernorat (registre « éco »), avec un classement des gouvernorats.

En darija, pour le jury ou un barbech :
- « Kol bi3a t3mlha fel point, tet7seb preuve 3la dakhlek. »
- « Raskl ma ysallefch flous : ya3tik el preuve, w el banka hiya li te5tar. »
- « Ma 3andekch telifoun ? Mouch mochkla : carte + PIN, w el point y3awnek. »

---

## 2. Les comptes de démo

- **Admin** : `admin@raskl.tn`, mot de passe `Admin2026!` (page de connexion → « Partenaire / Admin »).
- **Partenaire microfinance** : `partner@raskl.tn`, mot de passe `Partner2026!`.
- **Ahmed**, barbech « main », **sans téléphone, carte seule** : carte `B-10452`, PIN `1234`.
- **Autres barbecha** : téléphones `22000001` à `22000006` et `22000011` à `22000015`, PIN `1234`.
  - Rim `22000011` : main, objectif projet.
  - Karim `22000012` : extra (a déjà un autre revenu), objectif dettes.
  - Walid `22000013` : main, retire tout son argent dans l'heure (cas de pénalité).
  - Imed `22000014` : occasional, objectif santé.
  - Hela `22000015` : extra.
- **Points de collecte** : `71000001` (Tunis Recycle, vérifié), `71000002`, `74000003`, `72000004` (Bizerte, **en attente de vérification**), `71000005` à `71000007` ; PIN `4321`.

### 2.1 Les comptes à utiliser devant le jury (créés exprès pour la démo)

Avant la démo : `.venv/Scripts/python.exe -m scripts.seed` (remet tout à zéro, c'est voulu).

- **Admin** : `admin@raskl.tn` / `Admin2026!` → page de connexion « Partenaire / Admin ».
- **Partenaire (la « banque » / microfinance)** : `partner@raskl.tn` / `Partner2026!`.
- **Point de collecte** : Tunis Recycle `71000001` / PIN `4321` (bon point). Pour montrer un mauvais point : La Marsa Eco `71000007` (dettes en retard, signalement fondé).
- **Trois collecteurs au même historique** (PIN `1234` pour tous) :
  - **Yassine** `23000001` (carte `B-30001`) : profil **« main »**, le recyclage est son seul revenu ;
  - **Sarra** `23000002` (carte `B-30002`) : profil **« occasional »**, étudiante, vend de temps en temps ;
  - **Mehdi** `23000003` (carte `B-30003`) : profil **« extra »**, il a un emploi et collecte en plus.
- **Deux nouveaux collecteurs avec 100 DT chacun**, mais pas de la même façon :
  - **Nour** `23000004` / PIN `1234` : s'est inscrite seule avec son téléphone (identité **non vérifiée**), aucune vente. Elle a seulement **reçu 100 DT** de Rim (vrai transfert, Rim a payé 1 DT de frais) ;
  - **Slim** : **pas de téléphone**, inscrit au point avec sa CIN (identité **vérifiée**), se connecte avec la **carte `B-30005`** / PIN `1234`. Il a **déposé lui-même 100 DT en cash** au point Tunis Recycle.

### 2.2 Comptes pour comparer les points, les pénalités, les goals et l'assurance

Tous ces comptes sont créés par le seed. PIN `1234` pour les collecteurs, `4321` pour les points. Admin : `admin@raskl.tn` / `Admin2026!`.

**Règle à dire au jury : même action = mêmes points pour tout le monde.** Une vente confirmée donne +10 à chacun, quel que soit le profil. Les totaux diffèrent seulement parce que les **actions** diffèrent (parrainage, objectif atteint, attente d'un paiement, sanction).

Où regarder pour chaque collecteur :
- **`/c/points`** : l'historique des points, ligne par ligne, avec la raison ;
- **`/c/score`** : le score, les axes, la courbe et « Chnowa baddel » ;
- **`/c/goals`** : la cha9a9a ;
- **`/c/services`** : l'assurance et l'avance.

**Amine — `24000001` (carte `B-40001`) : le bon collecteur, métier principal**
- Profil « main », objectif équipement, **assurance activée** (5 millimes par kilo à chaque vente).
- Vend régulièrement depuis 5 mois, **toujours au même bon point** (Lac Recyclage) : il est fidèle.
- **Cha9a9a « Charrette jdida » de 200 DT atteinte** (gardée plus de 30 jours) → **+20 points**.
- A pris une **avance de 20 DT et l'a remboursée** → l'axe engagements est connu (12/15).
- A **parrainé Lina** → **+50 points** à la première vente de Lina.
- Paie ses factures avec le wallet.
- **Score 86, confiance 100 %, palier 4.**
- Points : bienvenue 100 + ventes 450 + objectif 20 + parrainage 50 = **620**.

**Lina — `24000002` (carte `B-40002`) : étudiante**
- Profil « occasional », objectif **santé**, **assurance activée** : pour elle, les cotisations d'assurance **comptent comme de l'épargne**.
- Inscrite avec le code d'Amine → **+20 points** de parrainage.
- Vend peu (environ une fois tous les 9 jours) → activité faible (6/15), mais l'activité ne pèse que 15 pour son profil.
- A essayé deux fois le mauvais point : payée **en retard** → **+30 points d'attente** et une prime d'attente dans son wallet. Une autre fois, le wallet du point était vide, elle est **partie ailleurs** : ticket annulé, **aucune pénalité** pour elle.
- **Score 73, palier 2.**
- Points : 100 + ventes 120 + attente 30 + parrainage 20 = **270**.

**Omar — `24000003` (carte `B-40003`) : a un emploi**
- Profil « extra », objectif **dettes** : les factures pèsent le plus dans son axe wallet. Il en a payé 4. **Pas d'assurance.**
- Au début, il vendait aussi au mauvais point (qui paie un peu plus au kilo, mais en retard) → **+75 points d'attente** et des primes.
- Deux ventes récentes au mauvais point **jamais payées** : elles apparaissent dans « Flousi → Flous testanna-hom », avec « fet ! » en rouge.
- Il a **signalé le point**, et l'admin a jugé le signalement **fondé**. Ensuite, il est retourné au bon point.
- **Score 81, confiance 80 %** (l'axe engagements pèse 20 pour son profil, et il est inconnu). Son salaire n'entre nulle part.
- Points : 100 + ventes 300 + attente 75 = **475**.

**Fares — `24000004` (carte `B-40004`) : le mauvais collecteur**
- Profil « main », objectif famille, pas d'assurance.
- **Retire tout son argent quelques minutes après chaque paiement** → wallet 4/25.
- Une **photo réutilisée**, vente **rejetée par l'admin** (TrustAI) → fiabilité −15 % et −20 % pour fraude.
- **Signalement fondé** du bon point (« poids gonflé ») → fiabilité −10 % et **−50 points**.
- **Score 44** (le plus bas), palier 2. Il vend autant qu'Amine, mais ses actions le pénalisent.
- Points : 100 + ventes 310 + attente 60 − sanction 50 = **420**.
- Leçon : **les points récompensent l'activité, le score mesure la confiance**. Fares a presque autant de points qu'Omar, mais un score deux fois plus bas.

**Lac Recyclage — `75000001` : le bon point**
- Paie toujours tout de suite, en wallet. Les barbecha reviennent.
- **Score 99/100** : Khlas 35/35, Thi9a 25/25, notes 14/15, fidélité 15/15, activité 10/10.
- **+15 points de fidélité** chaque mois où Amine (et une fois Omar) revient 3 fois en 30 jours → **190 points**.

**Sidi Hassine Récup — `75000002` : le mauvais point**
- Paie en retard, et parfois jamais : **2 dettes au-delà du délai de 72 h**.
- **Signalement fondé** d'Omar → **−50 points** et −25 % sur Thi9a.
- Refuse les déclarations (3 sur 3).
- **2 barbecha sont partis** parce que son wallet était vide.
- Les barbecha **ne reviennent pas** → fidélité 0/15.
- Notes basses (1 à 2 étoiles).
- **Score 5/100**, et seulement **50 points** (100 de bienvenue − 50 de sanction). Aucun bonus de fidélité.
- Son tableau de bord affiche l'historique du score avec les lignes rouges « Pénalité : dette #… fet el délai ».
- **Son wallet ne contient que 5 DT.** En démo live, une vente wallet chez lui affiche l'écran de choix du barbech. Comme il a des dettes en retard, « attendre » et « une partie maintenant » sont **bloqués** : il ne reste que cash ou un autre point.
- Côté admin : il apparaît dans **« À surveiller »** (dettes hors délai, barbecha perdus) et dans **Signalements**.

**Ta question sur le mauvais point : tu as raison.** Un point qui ne paie pas à temps et que les barbecha quittent doit recevoir un signalement chez l'admin et perdre des points. C'est exactement ce que fait l'app :
- **signalement fondé** : −50 points, −25 % sur Thi9a ;
- **chaque dette en retard** : −15 % sur Khlas et −10 % sur Thi9a ;
- **chaque barbech parti** : −5 % sur Thi9a ;
- **aucun bonus de fidélité**, puisque personne ne revient.

Parcours conseillé devant le jury :
- **Côte à côte** : `/c/points` d'Amine et de Fares (mêmes +10 par vente, actions différentes), puis leur `/c/score` (86 contre 44).
- **Assurance et goals** : `/c/services` et `/c/goals` d'Amine (assurance au kilo, objectif atteint), de Lina (santé : l'assurance compte comme épargne) et d'Omar (dettes : ce sont les factures qui comptent).
- **Points de collecte** : le tableau de bord de Lac Recyclage, puis celui de Sidi Hassine Récup (score, historique en rouge, dettes).
- **Admin** : « À surveiller », Signalements, TrustAI (la vente rejetée de Fares).

---

## 2bis. Démo clé : même historique, profil différent → calcul différent

### Ce qui est identique pour Yassine, Sarra et Mehdi

- Exactement les **mêmes ventes** depuis 6 mois (mêmes jours, mêmes kilos, mêmes points : Tunis Recycle et Manouba), environ **102 DT par mois**.
- Le **même objectif** : une charrette à 300 DT, avec la même cha9a9a (8 DT par mois, 5 fois).
- Les **mêmes factures** payées par le wallet (STEG, SONEDE, STEG).
- Le même solde (503,30 DT).

### Ce qui change : le score

- **Yassine (main, sans autre revenu) : 83/100**
  - activité 25/35 : son revenu de référence est **300 DT/mois**, donc 102 DT ne remplit que **34 %** du « niveau de revenu » ;
  - wallet 21/25, fiabilité 25/25 ;
  - confiance 85 %.
- **Sarra (étudiante, occasional) : 92/100**
  - activité 14/15 : sa référence est **60 DT/mois**, donc 102 DT remplit **100 %** ;
  - l'activité ne pèse que 15 : on ne lui demande pas d'être régulière ;
  - wallet 30/35 et fiabilité 35/35 : pour elle, c'est **la gestion de l'argent et l'honnêteté** qui font la preuve ;
  - confiance 85 %.
- **Mehdi (a un emploi, extra) : 85/100**
  - activité 20/25 : référence **150 DT/mois**, donc **68 %** ;
  - wallet 25/30, fiabilité 25/25 ;
  - **confiance seulement 80 %** : pour lui, l'axe « engagements » pèse 20 et il n'a encore jamais remboursé d'avance. Le score brut est 88, mais il est **ramené vers 50** par prudence → 85.
  - **Son salaire n'apparaît nulle part** : il n'est pas prouvé, donc il ne compte pas.

Comment le montrer : ouvrir `/c/score` des trois, côte à côte, et montrer le bloc « Kifech n7sbou score mte3ek — enti bel dhat » (profil, poids, revenu de référence). La courbe « Chnowa baddel » montre semaine par semaine comment chaque score s'est construit.

Ce qu'il faut dire au jury :
- « Mêmes faits, règle adaptée à la vie de la personne. »
- Le plus pauvre (Yassine) n'est pas favorisé artificiellement : 102 DT par mois, c'est vraiment faible pour quelqu'un dont c'est le métier. Le score le dit honnêtement, et les conseils lui disent quoi faire (vendre plus régulièrement, dans plusieurs points).
- Celui qui a un emploi (Mehdi) **ne gagne pas la confiance plus vite** : il est même un peu ralenti, parce qu'on attend de lui des preuves de gestion et d'engagements.

### Ce qui change : le plan d'épargne (page « Ahdefi & cha9a9ati »)

Pour la même charrette (300 DT) et le même revenu (102 DT/mois), l'IA ne propose pas le même effort :
- **Yassine (main)** : taux 8 %, 12 % ou 18 % → plan conseillé **18 DT/mois, environ 15 mois**. On ne lui demande pas plus, parce que cet argent le fait vivre.
- **Sarra (étudiante)** : taux 15 %, 25 % ou 35 % → plan conseillé **25 DT/mois, environ 11 mois**. C'est de l'argent de poche : elle peut épargner plus.
- **Mehdi (a un emploi)** : taux 12 %, 20 % ou 30 % → plan conseillé **31 DT/mois, environ 10 mois**. Il a un autre revenu pour vivre.

### Ce qui ne change pas : le crédit, l'assurance, l'avance (et pourquoi)

- **Crédit (partenaire / banque)** : la règle est **la même pour tous** : palier 3 ou plus, score de 60 ou plus, mensualité de 30 % maximum du **revenu prouvé par les ventes**, sur 24 mois au plus. Ici, les trois y ont droit : environ **31 DT × 10 mois**, soit 39 DT de plus qu'avec l'épargne.
  - Le partenaire voit le score, la confiance, le palier, le revenu vérifié et si l'identité est vérifiée. **Il ne voit pas le profil**, et la décision reste humaine.
  - C'est voulu : le profil change la façon de **lire les preuves**, pas le droit d'accès au crédit.
- **Micro-assurance** : **le même produit pour tous les collecteurs** (5 millimes par kilo vendu, prélevés sur les ventes payées en wallet). Une seule différence : avec l'objectif « santé », la cotisation compte comme de l'épargne dans le score.
- **Avance sur salaire** : la même règle pour tous (3 mois d'historique, 25 % du revenu prévu, maximum 25 DT, remboursée par 20 % de chaque vente).
- **Ce que l'objectif change** : la cha9a9a proposée à l'inscription, le service mis en avant sur l'accueil (« santé » → assurance, « dettes » → factures, « projet » → score), et le poids des factures ou de l'épargne dans l'axe wallet.

### « L'assurance doit être différente pour chacun, et aussi pour les points ? » — correction honnête

- **Tu as en partie tort sur le code actuel** : l'assurance n'est pas différente selon le profil, et les **points de collecte n'ont aucune assurance** dans l'app.
- **L'idée est bonne pour la suite**, et on peut la défendre comme évolution :
  - pour les collecteurs : un étudiant ou un salarié est souvent déjà couvert (CNSS, mutuelle des parents) ; un barbech « main » n'a rien. On pourrait proposer une cotisation plus élevée et une meilleure couverture au profil « main », et une couverture accident seule aux autres ;
  - pour les points de collecte, ce serait un autre produit : une assurance du **stock et du local** (incendie, vol), et surtout un **fonds de garantie** alimenté par un petit pourcentage de chaque vente, qui paierait les barbecha si un point ne rembourse pas ses dettes à temps. Ce fonds compléterait la règle des 72 heures.
- À dire au jury : « Aujourd'hui, l'assurance est la même pour tous les collecteurs, pour rester simple et lisible. La différenciation par profil et l'assurance des points sont la prochaine étape, avec un assureur partenaire. »

### Les deux nouveaux comptes avec 100 DT : pourquoi leurs scores ne sont pas pareils

- **Nour (100 DT reçus de Rim)** :
  - score **0 / « inconnu »**, confiance 0 % : **recevoir de l'argent ne prouve rien** (un cadeau peut venir de n'importe qui) ;
  - 100 points de bienvenue bloqués jusqu'à sa première vente ;
  - identité non vérifiée : elle ne pourra pas atteindre le palier 4 sans passer par un point avec sa CIN.
- **Slim (100 DT déposés lui-même en cash au point)** :
  - score **42**, confiance 35 % : le dépôt est **sa propre action**, donc l'axe wallet devient connu. Avec si peu de données, le score reste près de 50 par prudence ;
  - pas de téléphone : il fait tout avec sa **carte + PIN** ;
  - identité vérifiée (CIN vue au point).
- Suite de la démo avec eux : faire **une vente** au point pour Nour et pour Slim → les axes activité et fiabilité deviennent connus, la confiance monte, les 100 points se débloquent, et la ligne apparaît dans « Chnowa baddel ».

---

## 3. L'identité des deux côtés (la partie la plus importante pour l'inclusion)

### 3.1 Barbech avec téléphone (inscription seul)

- Il va sur la page d'inscription « Ana barbech ».
- Il remplit : nom, téléphone (8 chiffres), date de naissance, gouvernorat, comment il a connu Raskl, **son profil** (métier principal, revenu en plus, de temps en temps), **son objectif** (famille, équipement, santé, dettes, projet, maison), et un code de parrainage s'il en a un.
- Contrôles automatiques :
  - moins de 18 ans → refusé (les mineurs n'ont pas de compte) ;
  - téléphone déjà utilisé → refusé ;
  - code de parrainage inexistant → refusé.
- Il reçoit un **code par SMS** (en démo, le code s'affiche à l'écran ; il existe aussi un mode qui envoie un vrai SMS via le téléphone relié au PC).
- Il choisit un **PIN** (4 à 6 chiffres).
- À la création, le système lui donne automatiquement :
  - un wallet à 0 DT ;
  - une carte unique `B-xxxxx` ;
  - un code de parrainage `BRxxxx` ;
  - **100 points de bienvenue bloqués** jusqu'à sa première vente confirmée (pour éviter les faux comptes créés juste pour les points).
- Son identité est marquée **« non vérifiée »** : il n'a montré aucune pièce. Il pourra tout faire, sauf atteindre le palier 4 (« Formalisation »), qui exige une identité vérifiée.

### 3.2 Barbech **sans téléphone** (inscription assistée au point) — le cas à montrer en priorité

- Le barbech vient physiquement au point de collecte avec sa **carte d'identité (CIN)**.
- L'agent du point ouvre « Nouveau barbech » et saisit : nom, **numéro de CIN** (obligatoire), date de naissance (18 ans minimum), gouvernorat, téléphone **facultatif**, code de parrainage facultatif.
- **Le barbech tape lui-même son PIN deux fois** sur l'écran du point. L'agent ne connaît pas le PIN.
- Le compte est créé avec **identité vérifiée** (l'agent a vu la CIN en vrai).
- Une **carte Raskl `B-xxxxx` avec QR code** est imprimée tout de suite.
  - Le QR contient **seulement** `RASKL:B-xxxxx`, jamais de nom, de CIN ou de téléphone. Une carte perdue ne révèle rien.
- Ensuite, à chaque vente : l'agent scanne la carte, pèse, et le barbech **confirme avec son PIN sur l'écran du point**. Pas besoin de téléphone, ni de savoir lire : PIN + clavier numérique.
- Il peut aussi se connecter à son espace (sur n'importe quel écran) avec **carte + PIN**.
- **Carte perdue** : le point bloque l'ancienne carte et en imprime une nouvelle ; **tout l'historique suit la personne**, rien n'est perdu.

Argument fort pour le jury : **paradoxalement, le barbech sans téléphone inscrit au point a une identité plus solide** (CIN vue par un agent) que celui qui s'inscrit seul avec un téléphone. L'exclusion numérique ne devient pas une exclusion financière.

### 3.3 Le point de collecte

- Il s'inscrit (« Ana point de collecte ») : nom du commerce, responsable, téléphone, gouvernorat, adresse, et **ses prix au kilo pour les 4 matières** dès le premier jour (modifiables ensuite dans « Tarifet »).
- Il reçoit une carte d'agent `P-xxxxx` et un wallet professionnel.
- Il est **non vérifié** au départ. Tant que l'admin ne l'a pas vérifié (KYB, « know your business ») :
  - pas d'inscription assistée de barbecha ;
  - pas de déclarations reçues ;
  - pas de dépôts et retraits cash pour les barbecha.
- L'admin vérifie le point dans **Admin → Points**.

### 3.4 Sécurité commune

- **5 PIN faux → compte bloqué 15 minutes**, que ce soit à la connexion ou au moment de confirmer une vente au point.
- Le PIN est redemandé pour **chaque action sensible** : confirmer une vente, retirer, envoyer, payer, épargner, donner son consentement à un partenaire.
- Les PIN et mots de passe sont stockés chiffrés (bcrypt), jamais en clair.
- Chaque action importante est écrite dans le **journal d'audit** (Admin → Audit).
- Le partenaire ne voit **que** les barbecha qui ont donné leur consentement, et ce consentement peut être retiré à tout moment.

---

## 4. Le parcours d'une vente (le cœur du système)

### 4.1 Vente au point (avec ou sans téléphone)

- Le point ouvre « Bi3a jdida » et identifie le barbech (scan du QR, code carte, ou numéro de téléphone).
- **Duo** possible : 2 barbecha maximum sur un même ticket, partage 50/50.
- L'agent ajoute chaque matière avec son poids, et peut prendre **une photo** du sac.
- Il choisit le paiement : **wallet** (conseillé) ou **cash**. L'option libre « nkhalles ba3d » n'existe plus : une dette n'existe que si le barbech accepte d'attendre (voir 7.4).
- Au moment de l'envoi, **TrustAI** calcule le risque : faible, moyen ou élevé (voir partie 8).
- **Chaque participant confirme avec son PIN.**
- Ensuite, selon le risque :
  - **faible** → vente confirmée, tout est appliqué ;
  - **moyen** → vente confirmée et payée, mais les points de fidélité restent **en attente** et aucun point éco n'est compté ;
  - **élevé** → vente **bloquée** (« flagged »), rien n'est payé, l'admin doit décider.
- Paiement wallet = **vrai transfert** : le wallet du point paie le barbech. L'argent ne sort jamais de nulle part. Si le wallet du point ne suffit pas, **le barbech choisit** : une partie maintenant, attendre (avec délai et prime), cash, ou un autre point (voir 7.4).
- Un reçu imprimable avec QR est généré.

### 4.2 Ce qui se passe **automatiquement** à la confirmation (une seule transaction)

- Crédit du wallet du barbech (si paiement wallet).
- **Micro-assurance** : si le barbech l'a activée, 5 millimes par kilo sont prélevés et notés comme cotisation.
- **Remboursement d'avance** : s'il a une avance en cours, 20 % de la vente sont retenus automatiquement.
- **+10 points** de fidélité par vente.
- Déblocage des **100 points de bienvenue** à la première vente.
- Registre **éco** (kilos par matière et par gouvernorat), seulement si le risque est faible.
- **Bonus de parrainage** éventuel (partie 6).
- **Bonus de fidélité** pour le point éventuel (partie 6).
- **Recalcul du score** du barbech, avec la raison écrite.
- Ligne dans le journal d'audit.

### 4.3 Vente déclarée depuis le téléphone

- Le barbech va dans « Déclarer », choisit un point **vérifié**, met les matières, les kilos et des **photos**.
- Maximum **3 déclarations en attente** en même temps.
- Rien n'est payé à ce moment-là.
- Le point reçoit la demande en direct (cloche, rafraîchie toutes les 5 secondes) dans « Talabat ».
- Le point **repèse pour de vrai** : **c'est le poids du point qui compte**, pas celui déclaré.
  - Si l'écart dépasse 25 %, TrustAI ajoute une alerte moyenne.
- Le point peut :
  - **accepter** → le barbech confirme avec son PIN, puis même suite qu'une vente au point ;
  - **refuser** avec une raison ;
  - **refuser et signaler** (photo truquée, matière absente…) → un signalement part à l'admin.

---

## 5. Le score du barbech (/100) — comment il monte, comment il baisse

### 5.1 Les 4 axes

- **Activité (nachat)** : mois actifs sur 6, régularité semaine par semaine, revenu mensuel comparé au revenu de référence de son profil, nombre de points différents où il vend (3 points = plein).
- **Wallet** : factures payées (3 en 3 mois = plein), épargne (10 % du revenu gagné = plein), solde positif.
- **Fiabilité** : ventes confirmées sur ventes décidées, moins les rejets, fraudes et signalements fondés.
- **Engagements** : avances remboursées, en retard ou en cours.

### 5.2 Ce qui n'entre **jamais** dans le score (à dire au jury)

- les points de fidélité et les kilos ;
- le parrainage (on ne peut pas « acheter » un score avec ses amis) ;
- les notes en étoiles (trop subjectives, faciles à manipuler) ;
- l'âge et le sexe ;
- **l'argent reçu** d'une autre personne (un cadeau ne prouve rien).

### 5.3 Le score n'est pas la même règle pour tout le monde (profil)

- **main** (« c'est mon métier ») : activité 35, wallet 25, fiabilité 25, engagements 15 ; revenu de référence **300 DT/mois**. La régularité du travail est la meilleure preuve.
- **extra** (« j'ai un autre revenu ») : activité 25, wallet 30, fiabilité 25, engagements 20 ; référence **150 DT/mois**. On regarde plus la gestion de l'argent.
- **occasional** (étudiant, retraité, de temps en temps) : activité 15, wallet 35, fiabilité 35, engagements 15 ; référence **60 DT/mois**. On ne lui demande pas d'être régulier.
- Exemple à dire : un étudiant qui vend 60 DT par mois atteint 100 % sur le « niveau de revenu » ; un barbech « main » doit vendre 300 DT pour le même résultat.

### 5.4 L'objectif change le poids à l'intérieur du wallet

- famille, équipement, maison, projet → **l'épargne** pèse le plus (45 %) ;
- dettes → **les factures payées** pèsent le plus (45 %) ;
- santé → la **cotisation d'assurance compte comme de l'épargne** ;
- sans objectif → poids égaux.

### 5.5 La confiance : donnée manquante = inconnu, pas négatif

- Un axe sans aucune donnée est **exclu** du calcul, et son poids est redistribué. Ce n'est pas une pénalité.
- **Confiance** = poids des axes connus ÷ 100.
- **Prudence** : avec peu de données, le score reste près de 50.
  - Formule : score = 50 + (brut − 50) × min(1 ; confiance ÷ 0,85).
  - Quelques semaines parfaites ne valent pas un long historique.
- Exemple : Eya, nouveau compte, seul l'axe wallet est connu → score 44, confiance 25 %.

### 5.6 Les pénalités (ce qui fait baisser)

- **Retirer tout son argent dans l'heure, à chaque vente** (au moins 5 ventes, plus de 50 % retirées à 90 % ou plus en moins de 60 minutes) → l'axe wallet est multiplié par (1 − 0,4 × part). Exemple : Walid, score 58, wallet 2/25. Message affiché : « Khalli chwaya flous fel wallet 9bal ma tos7ob ».
- **Vente rejetée par l'admin** (après alerte TrustAI) → fiabilité −15 % par rejet.
- **Fraude confirmée** → fiabilité −20 %.
- **Signalement fondé** (le point signale, l'admin dit « fondé ») → fiabilité −10 % par signalement.
- **Avance en retard** → engagements −40 %.
- **Avance en cours** → engagements −10 % (léger, normal).
- Attention, à savoir pour ne pas se tromper devant le jury : **quand un point refuse simplement une déclaration, la fiabilité du barbech ne baisse pas**. Seuls le rejet par l'admin, la fraude confirmée et le signalement fondé la font baisser. Par contre, ce refus compte dans le score **du point** (voir partie 7). Le fichier `TESTING.md` dit l'inverse ; c'est le code qui fait foi.

### 5.7 Ce qui fait monter

- Une vente confirmée (activité et fiabilité deviennent connues → la confiance monte).
- Vendre chaque semaine (régularité) et chaque mois (mois actifs).
- Vendre dans 2 ou 3 points différents (activité plus difficile à truquer avec un seul point complice).
- Payer une facture avec le wallet.
- Épargner dans une cha9a9a (comptée **seulement jusqu'au revenu gagné par les ventes**, pas avec l'argent reçu en cadeau).
  - On compte l'**épargne nette** : l'argent mis dans les cha9a9at **moins** l'argent repris. Remplir une petite cha9a9a, la casser et recommencer ne fait donc **rien** monter.
  - Une cha9a9a ne peut être cassée qu'une fois l'objectif atteint. Si c'est une **vraie cha9a9a** (au moins 20 DT, gardée au moins 30 jours), elle **reste une preuve** même après avoir été ouverte : la personne a vraiment tenu son objectif.
  - Une petite cha9a9a (moins de 20 DT) ou remplie en moins de 30 jours ne compte plus une fois vidée.
- Garder un solde positif.
- Faire un dépôt cash au point, ou **envoyer** de l'argent (action personnelle).
- Rembourser une avance.

### 5.8 Le score bouge en direct, avec la raison

- Après chaque événement (vente, facture, recharge, transfert, dépôt ou retrait au point, épargne, cha9a9a cassée, signalement), le score est recalculé.
- Si le chiffre change, une ligne est ajoutée avec la cause.
- Sur la page **Score** (`/c/score`), le barbech voit :
  - la courbe de son score ;
  - « Chnowa baddel » : +2, −5… avec la raison ;
  - « Kifech n7sbou score mte3ek — enti bel dhat » : son profil, ses poids, sa référence, l'effet de son objectif ;
  - des conseils concrets (« Bi3 f akther men point we7ed », « Waffer 10 % men dakhlek »…).
  - le **« Journal kamel — kol dinar, kol no9ta, kol 3o9ouba »** (en bas de la page Score).

#### Le journal complet : comprendre d'où vient chaque point

- **Le problème qu'il règle** : le barbech voyait « +2 » dans « Chnowa baddel », mais sans savoir quelles actions avaient donné ce +2. Maintenant chaque mouvement est écrit, avec son effet.
- **Comment il est construit** :
  - un bloc par mise à jour du score, avec le changement (+2, −3…), le nouveau score et la date ;
  - sous chaque bloc, toutes les actions que cette mise à jour a prises en compte ;
  - rien n'est inventé : tout vient des registres existants (transactions du wallet, registre des points, parrainages, historique du score).
- **Ce qu'on voit pour chaque action** :
  - l'argent : vente, retrait, facture, épargne, cha9a9a cassée, assurance, avance et remboursement, transfert, dépôt, prime d'attente (+/− DT) ;
  - les points : vente, bienvenue, parrainage, fidélité, objectif atteint, attente (+/− no9ta) ;
  - le parrainage : qui tu as parrainé, de quel type, et les parrainages **en attente** (« mazel ma 3mal awel bi3a ») ;
  - les **pénalités** en rouge (signalement fondé −50, mauvais poids, fausse déclaration), avec la raison ;
  - une petite phrase « pourquoi » : par exemple « Ydakhel fel Engagements » pour une facture, ou « El no9at ma ydkhlouch fel score financier » pour les points.
- **Ce qui a bougé dans le score** : pour chaque bloc, les axes qui ont bougé (Nachat +2, Wallet −1…).
  - Quand le score baisse, le journal dit si c'est une vraie pénalité (axe en rouge) ou juste un nouvel axe qui commence à compter (nouvelles données, pas une sanction).
- **En haut, cinq totaux** : argent entré et sorti, points gagnés et perdus, points de parrainage (confirmés et en attente), total des hausses et des baisses du score, nombre de blocs avec une pénalité ou une baisse.
- **Filtres** : Kol chay / Flous / No9at / Parrainage / Score tbaddel / 3o9oubat. Le filtre « 3o9oubat » ne garde que les blocs où le score a baissé ou où des points ont été retirés.
- **À montrer au jury** :
  - **Amine** (`24000001`) : journal propre, +50 de parrainage, aucune pénalité ;
  - **Fares** (`24000004`) : filtre « 3o9oubat », 4 blocs rouges, dont « 3o9ouba: signalement mathbout −50 no9ta », et des baisses du score à cause des retraits qui vident le wallet.

### 5.9 Les paliers d'inclusion (ce que le score ouvre)

- **Palier 1 — Identité** : 1re vente confirmée → wallet, points.
- **Palier 2 — Revenu documenté** : 3 mois actifs → attestation d'activité, micro-épargne, micro-assurance.
- **Palier 3 — Prêt à être évalué** : 6 mois actifs **et** wallet utilisé → dossier de microcrédit.
- **Palier 4 — Formalisation** : palier 3 + score ≥ 70 + **identité vérifiée** → auto-entrepreneur, compte bancaire, financement plus grand.

### 5.10 La question « quelqu'un qui a déjà un revenu gagne-t-il la confiance plus vite ? »

Réponse courte : **non, et c'est voulu.** Voici comment l'expliquer :
- Le salaire extérieur **n'est pas vérifié**, donc il **n'entre nulle part** : ni dans le score, ni dans la capacité de remboursement. Seul le revenu des ventes confirmées compte.
- La **confiance** dépend uniquement des faits enregistrés (ventes, wallet, fiabilité), jamais du revenu.
- Le profil « extra » a une référence plus basse (150 DT) : il atteint plus facilement le « niveau de revenu », **mais** l'activité pèse moins pour lui (25 au lieu de 35), et le wallet et les engagements pèsent plus. Il doit donc **prouver qu'il gère bien son argent**.
- Le barbech sans autre revenu (« main ») est jugé sur ce qu'il fait le mieux : **travailler régulièrement**. Sa régularité vaut 25 % de l'axe activité.
- Donc personne n'est avantagé parce qu'il est déjà « riche » : le système est construit pour que **le plus pauvre puisse construire sa preuve avec son propre travail**.
- Ce qui pourrait venir plus tard (à dire honnêtement) : si une personne fournit une fiche de paie validée par l'admin ou le partenaire, on pourrait l'ajouter à la capacité de remboursement. Ce n'est pas encore fait.

Comment le **montrer** en démo :
- ouvrir Rim (main) puis Karim (extra) puis Imed (occasional) sur `/c/score` ;
- montrer le bloc « Kifech n7sbou score mte3ek » : mêmes types de données, poids différents, référence différente ;
- montrer Karim : wallet encore inconnu → confiance 50 % → score tiré vers 50 (65), même si ses ventes sont bonnes.

---

## 6. Points, parrainage et fidélité

### 6.1 Points (no9at)

- Inscription : 100 points, **bloqués** jusqu'à la 1re vente confirmée.
- Chaque vente confirmée : +10.
- **Objectif de cha9a9a atteint : +20**, seulement pour une vraie cha9a9a (au moins 20 DT, créée depuis au moins 30 jours), une fois par cha9a9a. Une petite cha9a9a remplie en un jour ne rapporte rien.
- Mettre de l'argent dans une cha9a9a **ne donne pas de points** à chaque dépôt : l'épargne est récompensée dans le **score financier** (axe wallet), qui compte beaucoup plus. Les points restent une récompense de l'activité.
- Démo : Yassine (`23000001`) a une cha9a9a « Charrette jdida » de 300 DT ouverte depuis 155 jours. Si on la complète, il gagne +20 points et le message « Wsolt l hadfek! +20 no9ta » s'affiche.
- Échangeables contre des récompenses (gants, sacs, remise, transport, charrette).
- **Ne comptent jamais dans le score financier.**

### 6.2 Parrainage entre barbecha

- Le parrain donne son code `BRxxxx` (ou son lien, ou son QR, page `/c/referral`).
- Le nouveau s'inscrit avec ce code (seul au téléphone, **ou au point** pour quelqu'un sans téléphone).
- Rien n'est donné à l'inscription : le bonus arrive **seulement après la 1re vente confirmée** du nouveau.
- Bonus :
  - parrainage individuel : parrain **+50**, nouveau **+20** ;
  - **duo « nouveau + membre »** (ils viennent vendre ensemble) : membre **+70**, nouveau **+40** ;
  - duo de deux membres : +10 chacun, **une fois par jour**.
- Garde-fous :
  - un seul bonus par vente (le plus élevé) ;
  - aucun bonus si la vente est à risque élevé ; s'il est moyen, le bonus reste en attente ;
  - le bonus « nouveau » une seule fois par personne ;
  - un seul niveau (pas de pyramide) ;
  - l'admin voit dans « À surveiller » les filleuls bloqués depuis plus de 30 jours sans vente et les **parrains suspects** (au moins 3 filleuls, dont moins d'un tiers ont vendu).

### 6.3 Le « parrainage » des points : la fidélité

- Quand **le même barbech fait sa 3e vente confirmée au même point en 30 jours**, le point gagne **+15 points**.
- Au maximum une fois par barbech et par 30 jours, jamais sur une vente à risque élevé.
- **+30 points** pour le point quand un barbech dont il a imprimé la carte fait sa 1re vente chez lui (récompense de l'inscription assistée).
- Pas de contradiction avec le score du barbech : le point est récompensé s'il garde ses barbecha, et le barbech fidèle à un seul point perd au plus une petite part de son axe activité (« plusieurs points »).

### 6.4 Comment tester le parrainage

- Se connecter avec un barbech existant, noter son code sur `/c/referral`.
- Se connecter avec un point vérifié (`71000001`), créer un nouveau barbech **avec ce code** (inscription assistée).
- Faire une vente pour le nouveau, le nouveau confirme avec son PIN.
- Vérifier : le parrain a +50, le nouveau +20 (+100 de bienvenue débloqués, +10 de vente) sur `/c/points`.
- Variante duo : au lieu d'une vente seule, mettre le nouveau **et** le parrain sur le même ticket → +70 / +40.

---

## 7. Le score du point de collecte (/100, sur 90 jours)

### 7.1 Les 5 axes

- **Khlas (paiement), 35** : part payée sur place, retard moyen de paiement, nombre de ventes encore non payées.
- **Thi9a (confiance), 25** : −25 % par signalement fondé contre le point, et pénalité si le point refuse plus de 20 % des déclarations.
- **Ta9yim (notes des barbecha), 15** : moyenne des étoiles, à partir de 3 notes.
- **Fidélité, 15** : part des barbecha qui reviennent (au moins 3 ventes en 90 jours).
- **Nachat (activité), 10** : ventes sur 30 jours (20 = plein) ; alerte à l'admin si personne n'est venu depuis 14 jours.
- Même règle de prudence : peu de données → score près de 50.

### 7.2 Ce que tu peux montrer

- Tunis Recycle (`71000001`) : très bon score (paie sur place, barbecha fidèles).
- Ben Arous : moyen, paie en retard.
- **La Marsa Eco** : très mauvais, **27/100** (12 dettes au-delà du délai de 72 h, signalement fondé) → apparaît dans Admin → « À surveiller ». Son tableau de bord montre l'historique du score avec une ligne rouge « Pénalité : dette #… fet el délai » par dette en retard. Les options « attendre » et « une partie maintenant » y sont bloquées.
- Sur son tableau de bord, le point voit son score, **comment s'améliorer**, ses points de fidélité et ses étoiles.
- Les barbecha voient le score des points dans « Win nbi3 ? » avec la réputation de paiement, les étoiles et les prix. **Le marché récompense les bons points.**

### 7.3 Faire bouger le score du point

- **Monter** : payer sur place (« Khalles fel blasa »), garder des barbecha qui reviennent, recevoir de bonnes notes.
- **Baisser** : payer en cash plutôt qu'en wallet (70 % au lieu de 100 %), laisser une dette dépasser son délai de 72 h, perdre un barbech parce que le wallet est vide, refuser beaucoup de déclarations, recevoir un signalement jugé fondé, ne plus avoir de ventes.

### 7.4 Le point n'a pas assez d'argent dans son wallet : le barbech choisit

C'est un cas réel : le point veut payer en wallet, mais son wallet ne suffit pas. Avant, la vente échouait au dernier moment. Maintenant, **c'est le barbech qui décide**, avec son PIN, et tout reste traçable dans le wallet (pour réduire le cash et mesurer la fiabilité des deux côtés).

Ce qui se passe, étape par étape :
- L'agent prépare le ticket et choisit « Wallet ». Sous le bouton, l'app affiche le **solde du wallet du point**, en rouge s'il ne suffit pas.
- À l'étape PIN, un encadré jaune apparaît : « Rasid wallet el point 2,00 DT — el ticket 6,80 DT (na9es 4,80 DT) ».
- Le barbech choisit une des 4 options, puis tape son PIN (au point ou sur son propre téléphone) :
  - **« Khoudh 2,00 DT tawa, w el ba9i ba3d »** : le point paie tout de suite ce qu'il a, le reste devient une dette.
  - **« Nestanna el kol »** : toute la somme devient une dette.
  - **« Cash tawa »** : le point paie en espèces maintenant, sans attente ni prime.
  - **« Nemchi l point ekher »** : le ticket est annulé et le barbech va vendre ailleurs. **Aucune pénalité pour lui.**
- Sans choix, la confirmation est refusée : on ne peut pas créer une dette sans l'accord du barbech.

Les règles de la dette (quand le barbech accepte d'attendre) :
- **Délai : 72 heures**, affiché sur le reçu, dans l'historique du point et chez le barbech (« délai 09/12 06h »).
- **Prime d'attente payée par le point** : **0,5 % du montant restant par jour commencé, plafonnée à 3 %**. Exemple : 40 DT payés après 3 jours, le barbech reçoit 40,60 DT. Elle arrive dans son wallet comme une ligne « Prime d'attente ».
- **Points d'attente** offerts par Raskl : **+5 par jour, maximum +15**, donnés quand la dette est entièrement payée. Ce sont des points de fidélité : ils ne touchent jamais le score financier.
- **Paiement automatique** : dès que de l'argent entre dans le wallet du point (recharge, ou retrait cash d'un barbech), il sert **d'abord** à payer les dettes, **la plus ancienne en premier**, avec leur prime. Un point ne peut donc pas encaisser sans payer ses barbecha.
- Le point peut aussi payer à la main dans « Historique » : la ligne affiche « reste + prime = total · délai ».
- **Côté barbech** : sa vente compte **tout de suite** dans son activité et sa fiabilité (le poids a été vérifié par le point). Attendre ne lui coûte rien sur son score. Dans « Flousi », il voit « Flous testanna-hom » avec le reste, la prime du moment et le délai.

Les pénalités du point :
- **Payé en wallet sur place** : compte à 100 % dans l'axe Khlas.
- **Payé en cash sur place** : compte seulement à **70 %**, parce qu'un paiement cash ne peut pas être vérifié. Le point est donc poussé vers le wallet.
- **Dette en retard (délai de 72 h dépassé)** :
  - **−15 % sur l'axe Khlas** et **−10 % sur l'axe Thi9a**, pour chaque dette en retard ;
  - le point **ne peut plus proposer « attendre » ni « payer une partie »** tant qu'il n'a pas tout payé : il ne reste que le cash ou un autre point ;
  - le point apparaît dans **Admin → À surveiller** avec un badge rouge « hors délai (72 h) » ;
  - la prime continue de monter jusqu'à 3 %.
- **Barbech parti vers un autre point** (wallet vide) : **−5 % sur Thi9a** pour chaque barbech perdu. L'admin voit aussi « barbech perdus (wallet vide) ».

Ce que le point voit dans l'**historique de son score** (tableau de bord → « Chnowa baddel score el point ») : chaque événement s'affiche avec **sa raison**, même quand le chiffre ne bouge pas, par exemple :
- « Bi3a #333 : dette 6,80 DT (barbech stanna), délai 09/12 06h » ;
- « Bi3a #340 tkhalset cash (wallet ywazen akther) » ;
- « Pénalité : dette #333 fet el délai (6,80 DT) », en rouge ;
- « Bi3a #341 t5asret : rasid wallet ma ykaffich (12,00 DT) », en rouge ;
- « Dette #333 tkhalset automatiquement (6,80 DT + prime 0,10 DT) » ;
- « Pénalité : signalement fondé #12 », en rouge.
Chaque ligne affiche l'écart (+2, −5, 0), la date, le nouveau score et les axes qui ont bougé (« Khlas −5 »).

Côté barbech, l'historique de son score (« Chnowa baddel ») affiche aussi « Bi3a #333 m2akda, el point ykhallsek 6,80 DT 9bal 09/12 06h », puis « el point khallsek (+prime) ».

Pourquoi c'est financièrement raisonnable (à dire au jury) :
- le barbech n'est jamais obligé d'attendre, et il est payé pour son attente ;
- 0,5 % par jour, plafonné à 3 %, c'est assez pour pousser le point à payer vite, sans devenir un taux abusif ;
- une dette a toujours une date limite et se paie automatiquement à la première rentrée d'argent ;
- le wallet est encouragé (100 %) et le cash découragé (70 %) : chaque paiement laisse une trace, ce qui renforce la preuve de revenu ;
- le point qui ne paie pas est pénalisé, bloqué pour les nouvelles dettes et signalé à l'admin ; le barbech, lui, ne perd rien.

Comment le tester en démo :
- Avant la démo, vider le wallet d'un point de test, ou faire un ticket plus grand que son solde.
- Ticket en « Wallet » → l'encadré jaune apparaît → choisir « Nestanna » → PIN du barbech → le reçu affiche la dette, le délai et la prime.
- Ouvrir le barbech → « Flousi » : « Flous testanna-hom » avec le délai.
- Point → « Wallet & cash » → Recharge → la dette est payée automatiquement, avec la prime → l'historique du score du point affiche la ligne.
- Refaire un ticket et choisir « Nemchi l point ekher » → ticket annulé, aucun changement de fiabilité chez le barbech, ligne rouge chez le point.

### 7.5 Ticket annulé : jamais une pénalité pour le barbech

- Quand le point appuie sur « Battel », ou quand le barbech choisit un autre point, le ticket passe au statut **« annulé »** (« Mbattla »).
- Avant, il était enregistré comme « rejeté », ce qui faisait perdre 15 % de fiabilité au barbech sans raison. C'est corrigé.
- Seul un **rejet par l'admin après une alerte TrustAI** compte encore comme un rejet (−15 %), et une fraude confirmée −20 %.

### 7.6 Le point comme agent financier

- **Dépôt cash** : le barbech donne du cash au point, son wallet est crédité (PIN du barbech sur l'écran du point).
- **Retrait cash** : l'inverse. C'est le seul moyen de retirer : l'assistant ne peut pas faire de retrait.
- Ces opérations recalculent le score du barbech.

---

## 8. L'IA : comment on vérifie que c'est du plastique, et le reste

### 8.1 Reconnaissance de matière sur la photo

- Modèle **local** (aucune API externe, tourne sur le CPU en 30 à 60 ms).
- Fonctionnement :
  - la photo est redimensionnée et centrée en 224 × 224 pixels ;
  - **MobileNetV2** (réseau pré-entraîné, au format ONNX, gelé) transforme la photo en 1 280 nombres qui décrivent ce qu'elle contient ;
  - une petite **régression logistique** que nous avons entraînée transforme ces nombres en probabilité pour chaque classe : plastique, métal (canettes), carton/papier, verre, « autre » (pas recyclable).
- Données : **TrashNet** (2 527 photos), 2 021 pour l'entraînement, 506 pour le test.
- Résultat : **87,2 % de bonnes réponses** sur les 506 photos de test (carton 96 %, plastique 81 %, métal 84 %, verre 83 % en F1 ; la classe « autre » est la plus faible).
- Ce que ça fait dans l'app :
  - si l'IA est sûre à au moins 60 % que la photo montre **une autre matière** que celle déclarée → alerte **moyenne** (« taswira fiha canettes, mouch plastique ») ;
  - si elle voit « rien de recyclable » → alerte moyenne ;
  - **l'IA seule ne bloque jamais une vente** : elle ajoute un signal. Si le modèle est absent ou plante, la vente continue (les règles et le contrôle de doublon tournent toujours).
- Pourquoi ce choix : léger, rapide, sans internet, explicable ; une erreur de l'IA ne prive jamais quelqu'un de son argent.

### 8.2 La même photo envoyée deux fois

- À chaque photo, on calcule une **empreinte perceptuelle (pHash)** de 64 bits.
- Cette empreinte reste presque identique même si la photo est **redimensionnée, recompressée, légèrement recadrée ou recolorée**.
- On compare avec toutes les photos des ventes précédentes : si la distance est **≤ 6 bits sur 64**, c'est « la même photo ».
- Conséquences :
  - alerte **élevée** : « Taswira deja mesta3mla (vente #…) » ;
  - après la confirmation par PIN, la vente est **bloquée** (« flagged ») : rien n'est payé, pas de points, pas de bonus de parrainage ;
  - elle apparaît dans **Admin → TrustAI** et dans **« À surveiller »** (photos réutilisées) ;
  - l'admin décide :
    - **valider** → la vente est payée normalement ;
    - **rejeter** → vente rejetée, **fiabilité du barbech −15 %** et **−20 %** pour fraude confirmée.
- Ça marche que ce soit le même barbech ou un autre qui renvoie la photo.
- Pour la démo : déclarer une vente avec une photo, puis déclarer une **deuxième vente avec la même photo** (ou une copie redimensionnée) → regarder les raisons du risque et la file admin.

### 8.3 TrustAI (le risque de chaque vente)

- **Règles explicables** (chaque alerte a une phrase en darija) :
  - plus de 300 kg d'une matière → élevé ;
  - poids plus de 4 fois la médiane habituelle du barbech → moyen ;
  - 6 ventes ou plus dans la journée → moyen ;
  - prix éloigné de plus de 30 % du tarif du point → moyen ;
  - compte de moins de 7 jours avec plus de 120 kg → moyen ;
  - photo réutilisée → élevé ;
  - écart de plus de 25 % entre poids déclaré et poids pesé → moyen ;
  - photo qui ne correspond pas à la matière (IA) → moyen ;
  - déclaration par téléphone sans aucune photo → moyen ;
  - déclaration faite à plus de 15 km du point → moyen.
- **Score d'anomalie statistique** : on compare le poids de la vente (en logarithme) à la médiane personnelle du barbech (dès 5 ventes d'historique). Une vente très inhabituelle ajoute une alerte moyenne.
  - À savoir : le README parle d'IsolationForest, mais le code actuel utilise ce score statistique (écart à la médiane). Devant le jury, dis « score d'anomalie par rapport à son propre historique ».
- Niveau final = le plus grave des signaux.
- **Une anomalie n'est pas une preuve** : le barbech peut contester, et la décision finale est humaine (admin).

### 8.4 L'assistant (chatbot) « Mosa3dek edhaki »

- Il parle **darija en lettres latines** (3, 7, 9…), arabe ou français, selon la langue de l'utilisateur, et il marche **à la voix** (reconnaissance vocale du navigateur).
- Moteur principal : un **grand modèle de langage** (Gemini, ou Claude en second) qui a accès à des **outils** sur les vraies données du barbech :
  - solde et transactions, revenus, dépenses, factures, assurance, avance, épargne ;
  - simulation d'épargne ;
  - « où j'en suis pour le crédit » (palier, score, ce qui manque) ;
  - points et parrainage ;
  - ouvrir le bon écran de l'app.
- Il garde la **mémoire** de la conversation (« w el SONEDE ? » se comprend après une question sur la STEG).
- Il **n'invente jamais un chiffre** : il doit utiliser ses outils.
- **Il ne déplace jamais l'argent lui-même** :
  - il **prépare** l'action (payer STEG, recharge Ooredoo, envoyer 10 DT, mettre 20 DT dans la cha9a9a, activer l'assurance, demander l'avance) ;
  - une carte de confirmation s'affiche ;
  - **le barbech tape son PIN** pour exécuter.
  - Le retrait cash est impossible par le chatbot : il renvoie vers les points proches.
- **Sans internet ou sans clé** : repli sur un **classifieur local** entraîné sur des phrases en darija (TF-IDF sur des morceaux de 2 à 5 lettres + régression logistique). Avant la classification, l'arabe est translittéré en lettres latines, et les nombres en mots (« khamsa », « 3echrin », « خمسة ») sont convertis. Il reconnaît l'intention (payer, recharger, envoyer…), la matière, le fournisseur et le montant.
- Exemples à dire au jury en direct :
  - « 9addech 3andi fel wallet ? »
  - « khallasli factourat dhaw » → carte de confirmation STEG → PIN.
  - « kadech lezemni nsob flous bch na5ou crédit ? » → il explique qu'il n'y a **pas** de somme à déposer, ce qui compte, et où il en est.

### 8.5 Le plan d'épargne IA

- Simulation **Monte Carlo** : 1 000 futurs construits en tirant au hasard dans les **vraies semaines** du barbech (26 dernières semaines).
- Pour 3 taux d'épargne adaptés au profil (main 8/12/18 %, extra 12/20/30 %, occasional 15/25/35 %), on calcule la durée médiane, la durée atteinte dans 80 % des futurs, et la chance de finir en 12 mois.
- Plan conseillé = le plus léger qui finit en 12 mois dans 80 % des cas.
- Il montre aussi si le **crédit** est possible : palier ≥ 3, score ≥ 60, mensualité ≤ 30 % du revenu, sur 24 mois maximum (coût indiqué, illustratif).
- **Prévision de revenu** : moyenne exponentielle × 0,9 (prudente).

---

## 9. L'aspect financier (à maîtriser parfaitement)

- **Wallet** :
  - registre qui ne s'efface jamais (chaque mouvement est une ligne), montants en millimes ;
  - plafond **1 500 DT** (compte de paiement niveau 1) ; le wallet du point n'a pas ce plafond ;
  - PIN pour chaque opération.
- **Transfert entre utilisateurs** : frais de 1 % (minimum 0,100 DT, maximum 1 DT), affichés **avant** le PIN ; impossible de s'envoyer à soi-même ; le destinataire ne gagne **rien** sur son score.
- **Factures** (STEG, SONEDE, Ooredoo, TT, Orange) et **recharges** téléphoniques depuis le wallet.
- **Cha9a9a (épargne bloquée)** : l'argent est bloqué jusqu'à l'objectif ; on peut la casser, mais c'est noté.
- **Micro-assurance au kilo** : 5 millimes par kilo vendu, prélevés automatiquement sur les ventes payées en wallet, activable et désactivable avec le PIN (assureur simulé). Pour l'objectif « santé », la cotisation compte comme de l'épargne dans le score.
- **Avance sur revenu (tasbi9a)** :
  - conditions : 3 mois d'historique, aucune avance en cours, montant d'au moins 5 DT ;
  - montant : 25 % du revenu prévu pour la semaine prochaine, **plafonné à 25 DT** ;
  - frais : 2 % ;
  - remboursement **automatique** : 20 % de chaque vente jusqu'à zéro ;
  - remboursée → engagements montent ; en retard → engagements −40 %.
- **Partenaire (microfinance)** :
  - voit seulement les profils avec **consentement** ;
  - voit score, confiance, palier, revenu mensuel vérifié, explication du score, identité vérifiée ou non ;
  - imprime une **attestation d'activité** ;
  - enregistre une **décision humaine** (étudier, approuver, refus motivé) ;
  - chaque consultation est enregistrée dans l'audit.

---

## 10. Scénarios de démo, étape par étape

### Scénario A — Barbech sans téléphone, de zéro à la première preuve (le plus important)

- Se connecter comme point `71000001` / PIN `4321`.
- « Nouveau barbech » : nom, CIN, date de naissance (adulte), gouvernorat, **pas de téléphone**, PIN tapé deux fois.
- Montrer la **carte imprimée avec QR** : le QR ne contient que le code.
- « Bi3a jdida » → saisir le code carte → 12 kg de plastique (avec une photo) → paiement wallet → envoyer.
- Le barbech tape son PIN sur l'écran du point → reçu.
- Se connecter avec **carte + PIN** du nouveau barbech :
  - wallet crédité ;
  - 100 points de bienvenue débloqués + 10 ;
  - score avec confiance encore faible, palier 1 « Identité » ;
  - identité **vérifiée** (visible côté partenaire).
- Message à faire passer : « Il n'avait rien, maintenant il a une identité financière et une première preuve de revenu. »

### Scénario B — Étudiant ou occasionnel avec téléphone

- S'inscrire seul : profil « Ki nal9a wa9t », objectif « santé ».
- Montrer que l'identité est **non vérifiée** (aucune pièce montrée) : il ne pourra pas atteindre le palier 4 tant qu'il n'est pas passé par un point.
- Déclarer une vente depuis le téléphone avec photo → côté point, « Talabat », repeser, accepter → PIN.
- Activer l'assurance → expliquer qu'elle compte comme épargne pour son objectif santé.
- Comparer avec Imed (`22000014`) : profil occasionnel, référence 60 DT.

### Scénario C — Comparer les profils (pauvre sans autre revenu contre extra)

- Ouvrir `/c/score` de Rim (main), Karim (extra), Imed (occasional).
- Montrer les poids différents et la référence de revenu.
- Expliquer la partie 5.10 : le salaire extérieur ne compte pas ; la confiance vient des faits.

### Scénario D — Pénalités

- Walid (`22000013`) : wallet presque à zéro parce qu'il retire tout dans l'heure ; montrer le conseil affiché.
- **Photo réutilisée** : déclarer deux ventes avec la même photo → la 2e est à risque élevé → après PIN, bloquée → Admin → TrustAI → **rejeter** → retourner sur le score du barbech : fiabilité en baisse, ligne « Chnowa baddel » avec la cause.
- **Signalement** : côté point, « Talabat » → refuser et signaler (« Taswira mzayfa ») → Admin → Signalements → « fondé » → fiabilité −10 %.

### Scénario E — Point de collecte et fidélité

- Avec le même barbech, faire **3 ventes confirmées** au même point → à la 3e, le point gagne +15 (fidélité), visible sur son tableau de bord.
- Montrer l'axe Fidélité du score du point.
- Faire un ticket wallet plus grand que le solde du point → le barbech choisit « Nestanna » → dette avec délai et prime → recharger le wallet du point → la dette se paie toute seule et l'historique du score du point affiche la raison (voir 7.4).
- Montrer La Marsa Eco dans « À surveiller » côté admin.
- Montrer un point **non vérifié** (`72000004`) : il ne peut pas inscrire de barbecha ; l'admin le vérifie dans Points.

### Scénario F — Parrainage

- Voir partie 6.4 (code parrain → inscription assistée avec code → 1re vente → +50 / +20 ; ou duo → +70 / +40).
- Montrer que le score du parrain **ne bouge pas** : seuls ses points bougent.

### Scénario G — Chatbot

- Barbech connecté → assistant → à la voix ou au clavier : « 9addech 3andi ? », puis « khallasli factourat dhaw » → carte → PIN, puis « w el SONEDE ? ».
- Demander « nnajem nekhou crédit ? » → il donne le palier et ce qui manque.

### Scénario H — Partenaire

- `partner@raskl.tn` → profils consentis → profil d'Ahmed → explication du score → attestation → décision humaine → portefeuille.
- Côté barbech, retirer le consentement → le profil disparaît chez le partenaire.

---

## 11. Questions probables du jury et réponses

- **« Et si le point triche avec un barbech complice ? »**
  - le paiement wallet est un vrai transfert depuis le wallet du point (pas d'argent inventé) ;
  - TrustAI regarde les poids, les prix, la fréquence, la distance, les photos ;
  - vendre dans plusieurs points est valorisé, parce que c'est plus dur à truquer ;
  - les points sont vérifiés par l'admin (KYB) et notés.
- **« Pourquoi les étoiles ne comptent pas dans le score du barbech ? »** Trop subjectives et faciles à manipuler entre amis ; elles servent à choisir, pas à prêter.
- **« Pourquoi pas de score pour quelqu'un sans données ? »** Inconnu n'est pas négatif : on reste prudent (près de 50) au lieu de punir.
- **« Votre IA peut se tromper ? »** Oui (87 %) : c'est pour ça qu'elle ne bloque jamais seule ; elle ajoute une alerte et l'humain décide.
- **« Qui prend la décision de crédit ? »** Toujours un humain, chez le partenaire. Raskl fournit une preuve explicable.
- **« Et la vie privée ? »** Données minimales, QR sans données personnelles, consentement révocable, chaque consultation partenaire auditée.
- **« Pourquoi le darija ? »** Parce que c'est la langue réelle des utilisateurs ; voix + PIN pour ceux qui lisent peu.

---

## 12. Limites honnêtes (à dire si on te les demande)

- Argent, assureur et partenaires **simulés**.
- Seuils et poids **de prototype**, à valider avec les partenaires (IMF, banque, municipalités).
- Revenu extérieur (salaire) **non pris en compte** tant qu'il n'est pas prouvé.
- Le modèle de matière est entraîné sur TrashNet (photos propres sur fond blanc) : il faudrait le réentraîner avec de vraies photos de sacs tunisiens.
- Le score d'anomalie est statistique (écart à la médiane), pas encore un modèle IsolationForest.
