---
title: TradingBot — Documentation fonctionnelle
subtitle: Comprendre le bot, la stratégie et les notions de finance
version: 0.1.1
---

# À lire d'abord

Ce document explique **ce que fait le bot, pourquoi, et avec quelles règles**, sans code. Il contient aussi un cours complet sur les notions de finance utilisées : chaque notion a une définition simple, un exemple chiffré et, quand ça aide, un schéma.

> **Avertissement.** Ce projet est un outil d'apprentissage et d'automatisation. Il ne constitue pas un conseil en investissement. La grande majorité des bots de trading amateurs perdent de l'argent, surtout à cause des frais et du sur-ajustement. Les cryptomonnaies sont très volatiles : on peut perdre tout ou partie de sa mise. On ne met en réel que de l'argent qu'on accepte de perdre, et seulement après une période de test sur compte fictif concluante.

# Objectif et périmètre

## Ce que fait le bot

- Il suit deux marchés : **BTC/EUR** (bitcoin) et **ETH/EUR** (ether), les plus liquides.
- Toutes les heures, il récupère les prix, calcule des indicateurs et décide, une fois par bougie de 4 heures, s'il faut **acheter**, **vendre** ou **ne rien faire**.
- À chaque achat, il fixe immédiatement un **stop loss** (prix de sortie en cas de perte) et un **take profit** (prix de sortie en cas de gain).
- Il ne risque jamais plus de **1 % du capital** sur un trade.
- Si le capital baisse de **15 %** depuis son plus haut, il vend tout et **s'arrête** (coupe-circuit) jusqu'à ce que tu le réactives volontairement.
- Il t'envoie des alertes (achat, vente, stop touché, erreur) et un récapitulatif chaque soir sur Telegram, via n8n.

## Ce qu'il ne fait pas

- **Pas de levier, pas de vente à découvert, pas de produits dérivés.** Le bot achète seulement ce qu'il peut payer comptant (marché « spot »).
- Il ne fait pas de « day trading » rapide : c'est du **swing trading**, quelques trades par semaine au maximum.
- Il ne garantit aucun gain. Il applique des règles fixes, testées sur le passé.

## Les étapes du projet

1. **Fondations** : récupération des prix, calcul des indicateurs. *(fait)*
2. **Backtest** : on rejoue la stratégie sur 2021 à aujourd'hui pour voir ce qu'elle aurait donné. *(fait, voir les résultats plus loin)*
3. **Paper trading** : le bot tourne en direct sur les vrais prix, avec de l'argent fictif. *(prêt)*
4. **Automatisation** : n8n lance le bot et envoie les alertes. *(prêt)*
5. **Rodage** : au moins 4 à 8 semaines en fictif, puis comparaison avec le backtest.
6. **Réel avec une petite mise** : seulement si l'étape 5 est concluante.

# Le choix de la plateforme

## Pourquoi pas Binance

Binance a connu des difficultés juridiques en France (enquête judiciaire, avertissements des régulateurs). Le bot n'en dépend pas : il utilise la librairie `ccxt`, qui parle à plus de 100 plateformes de la même façon. Changer de plateforme revient à changer une ligne de configuration.

## Le choix retenu

| Rôle | Plateforme | Pourquoi |
|---|---|---|
| Prix en direct et, plus tard, trading réel | **Kraken** | Plateforme ancienne, très utilisée en Europe, paires en euros, API fiable. |
| Historique pour le backtest | **Bitstamp** | Fournit des années d'historique gratuitement (Kraken ne donne que les ~120 derniers jours en 4 h). |
| Compte fictif | **Simulateur interne du bot** | Kraken n'a pas de compte de test : le bot simule les ordres lui-même sur les vrais prix de Kraken, frais compris. Aucun compte n'est nécessaire pour cette phase. |

**Avant de passer en réel**, vérifie que la plateforme est autorisée en France : liste blanche de l'AMF (amf-france.org) et registre européen MiCA de l'ESMA. Depuis la fin de la période de transition MiCA (juillet 2026 en France), une plateforme doit avoir un agrément de prestataire de services sur crypto-actifs (PSCA, « CASP » en anglais) pour servir des clients français.

## Et le MCP ?

Un connecteur MCP sert à ce que **Claude** puisse utiliser un service. Le bot, lui, n'en a pas besoin : il parle directement à l'API de la plateforme. Un MCP pourra être ajouté à la fin, en lecture seule, pour que tu puisses demander à Claude « quelles sont mes positions ? » ou « combien a gagné le bot ce mois-ci ? ».

# Notions de finance

Cette partie est un petit cours. Les notions sont présentées dans l'ordre où on en a besoin.

## Marché, plateforme et paires

### Cryptomonnaie

Actif numérique échangé sur Internet sans banque centrale. Le **bitcoin (BTC)** est le premier et le plus échangé ; l'**ether (ETH)** est le deuxième. Leur prix est fixé par l'offre et la demande, et peut varier de 5 à 10 % en une journée.

### Plateforme d'échange (exchange)

Site où acheteurs et vendeurs se rencontrent (Kraken, Coinbase, Bitstamp…). Tu y déposes des euros, tu achètes des cryptos, tu les revends contre des euros. La plateforme se rémunère avec des **frais** sur chaque ordre.

### Paire

Un marché s'écrit **ACTIF/MONNAIE**. Dans **BTC/EUR**, on achète ou vend du bitcoin, et le prix est exprimé en euros. « BTC/EUR = 60 000 » veut dire : 1 bitcoin coûte 60 000 €. On peut acheter une fraction : 0,0005 BTC coûte 30 €.

### Stablecoin

Crypto conçue pour valoir une monnaie classique, par exemple l'USDT ou l'USDC (≈ 1 dollar), ou l'EURC (≈ 1 euro). Beaucoup de plateformes cotent les cryptos en USDT. Le bot utilise directement des paires en **euros** : pas de risque de change, et pas de dépendance à un stablecoin.

### Spot, levier et dérivés

- **Spot** : on achète vraiment l'actif et on le paie comptant. Si on achète pour 30 € de bitcoin, on ne peut pas perdre plus de 30 €. **C'est le seul mode utilisé par le bot.**
- **Levier** : on emprunte pour acheter plus que ce qu'on a. Avec un levier x10, 100 € permettent d'acheter 1 000 € de bitcoin. Si le prix monte de 5 %, on gagne 50 € (+50 %). S'il baisse de 10 %, on perd 100 € : **toute la mise**, et la plateforme ferme la position (« liquidation »).
- **Dérivés** (futures, options, CFD) : contrats dont la valeur dépend du prix de l'actif, presque toujours avec levier. Exclus du projet.

### Carnet d'ordres, liquidité et spread

Le **carnet d'ordres** est la liste des offres d'achat (prix auxquels des gens veulent acheter) et des offres de vente. Exemple :

| Acheteurs (bid) | Vendeurs (ask) |
|---|---|
| 0,5 BTC à 59 990 € | 0,3 BTC à 60 010 € |
| 1,2 BTC à 59 980 € | 0,8 BTC à 60 020 € |

- Le **spread** est l'écart entre le meilleur vendeur et le meilleur acheteur : ici 60 010 − 59 990 = 20 €, soit 0,03 %.
- La **liquidité** désigne la quantité disponible près du prix. Sur BTC/EUR, elle est très grande : un ordre de 30 € s'exécute instantanément au prix affiché. Sur une petite crypto, le spread peut atteindre 1 % ou plus.

### Frais maker et taker

- Un **taker** « prend » une offre déjà présente dans le carnet (ordre au marché) : frais plus élevés.
- Un **maker** ajoute une offre qui attend dans le carnet (ordre limite) : frais plus faibles.

Le bot compte **0,26 % par ordre** (valeur taker de Kraken au premier palier telle qu'indiquée par `ccxt` ; **à vérifier sur la grille tarifaire actuelle de Kraken**, qui évolue). Un aller-retour (achat puis vente) coûte donc environ 0,52 %. Sur 100 trades par an, les frais représentent ~52 % de la valeur moyenne d'une position : **c'est la première raison pour laquelle les stratégies trop actives perdent.**

### Slippage (glissement)

Différence entre le prix prévu et le prix réellement obtenu, parce que le prix bouge pendant l'exécution ou parce qu'il n'y a pas assez de liquidité. Le bot compte **0,05 %** de glissement à chaque exécution, par prudence.

## Les ordres

### Ordre au marché

« Achète tout de suite, au meilleur prix disponible. » Exécution garantie, prix non garanti. Utilisé par le bot pour entrer en position.

### Ordre limite

« Achète seulement à 59 500 € ou moins. » Prix garanti, exécution non garantie (si le prix n'atteint jamais 59 500 €, rien ne se passe).

### Ordre stop (stop loss)

Ordre en attente qui se déclenche quand le prix **descend** jusqu'à un seuil : « si le prix tombe à 58 200 €, vends au marché ». Il sert à limiter la perte. Attention : en cas de chute brutale, la vente peut se faire un peu sous le seuil (glissement, ou « gap » si le prix saute le niveau).

### OCO (One Cancels the Other)

Deux ordres liés : un stop loss et un take profit. Quand l'un s'exécute, l'autre est annulé. Kraken ne propose pas d'OCO au comptant : le bot pose le stop loss **sur la plateforme** (il protège même si le bot est éteint) et surveille lui-même le take profit.

### Position longue

Acheter un actif en espérant que son prix monte : c'est la seule position prise par le bot. (Une « position courte » parie sur la baisse : exclue, car elle demande des emprunts.)

## Lire les prix

### La bougie (chandelier) et l'OHLCV

Les prix sont résumés en **bougies**. Chaque bougie couvre une durée fixe et donne 5 informations, **OHLCV** :

- **O**pen : prix au début de la période ;
- **H**igh : plus haut atteint ;
- **L**ow : plus bas atteint ;
- **C**lose : prix à la fin de la période (le plus important) ;
- **V**olume : quantité échangée pendant la période.

![Anatomie d'une bougie](img/bougie.png)

Exemple : bougie BTC/EUR de 8 h à 12 h. Ouverture 60 000 €, plus haut 61 200 €, plus bas 59 700 €, clôture 60 900 €. Le corps est vert : le prix a monté pendant ces 4 heures.

### Timeframe (unité de temps)

Durée d'une bougie : 1 minute, 15 minutes, 1 heure, **4 heures** (choix du bot), 1 jour… Plus la bougie est courte, plus il y a de « bruit » (mouvements aléatoires) et de trades, donc de frais. Le bot décide uniquement sur des bougies **terminées**, pour que le signal ne change plus.

### Tendance

Direction générale du prix : **haussière** (sommets et creux de plus en plus hauts), **baissière**, ou **sans tendance** (le prix oscille dans une fourchette). Le bot cherche à n'acheter qu'en tendance haussière.

### Support et résistance

Un **support** est un niveau où le prix a souvent rebondi vers le haut (beaucoup d'acheteurs) ; une **résistance** est un niveau où il a souvent été repoussé vers le bas. Ces notions ne sont pas utilisées directement par le bot, mais elles aident à lire un graphique.

### Volatilité

Amplitude des variations de prix. Une crypto qui bouge de 4 % par jour est plus volatile qu'une action qui bouge de 1 %. Plus la volatilité est forte, plus le stop doit être éloigné pour ne pas être touché par un mouvement banal. Le bot la mesure avec l'**ATR** (voir plus bas).

## Les indicateurs techniques

Un indicateur est un calcul fait à partir des bougies. Aucun indicateur ne prédit l'avenir : chacun résume le passé récent sous une forme plus lisible.

![Moyennes mobiles et RSI](img/ema_rsi.png)

### Moyenne mobile simple (SMA)

Moyenne des N dernières clôtures. SMA 5 sur les clôtures 100, 102, 101, 105, 107 = 515 / 5 = **103**. À chaque nouvelle bougie, la plus ancienne sort du calcul : la moyenne « glisse ». Elle lisse le bruit et montre la tendance.

### Moyenne mobile exponentielle (EMA)

Comme la SMA, mais les bougies récentes comptent plus. Formule : EMA = α × prix + (1 − α) × EMA précédente, avec α = 2 / (N + 1). Pour une EMA 20, α ≈ 0,095 : la dernière clôture pèse 9,5 %. L'EMA réagit plus vite que la SMA aux changements.

Le bot en utilise trois :

| EMA | Rôle | Lecture |
|---|---|---|
| EMA 20 (rapide) | suit le mouvement récent | |
| EMA 50 (lente) | suit le mouvement de fond | EMA 20 au-dessus de EMA 50 = élan haussier |
| EMA 200 (tendance) | tendance longue (~33 jours en 4 h) | prix au-dessus = tendance haussière |

**Croisement** : quand l'EMA 20 passe au-dessus de l'EMA 50, l'élan devient haussier (« croisement doré » dans le jargon) ; quand elle repasse dessous, l'élan s'essouffle.

**Pièges** : les moyennes mobiles sont **en retard** (elles réagissent après le mouvement) et donnent beaucoup de faux signaux quand le marché n'a pas de tendance.

### RSI (Relative Strength Index)

Indice entre 0 et 100 qui compare la force des hausses et des baisses sur les 14 dernières bougies.

- Calcul : RS = moyenne des hausses / moyenne des baisses ; RSI = 100 − 100 / (1 + RS).
- Exemple : moyenne des hausses 2 €, moyenne des baisses 1 € → RS = 2 → RSI = 100 − 100/3 ≈ **66,7**.
- Lecture : **> 70** = « surachat » (le prix a beaucoup monté, risque de repli) ; **< 30** = « survente » ; **autour de 50** = équilibre.

Le bot exige un RSI **entre 50 et 70** pour acheter : les hausses dominent, mais le prix n'est pas encore « trop monté ».

**Piège** : en forte tendance, le RSI peut rester au-dessus de 70 longtemps ; ce n'est pas un signal de vente automatique.

### MACD

Différence entre l'EMA 12 et l'EMA 26, comparée à sa propre moyenne sur 9 périodes (la « ligne de signal »). MACD au-dessus de sa ligne de signal = élan haussier. Le bot le calcule et l'affiche, mais **ne s'en sert pas encore** pour décider : c'est une piste d'amélioration à tester en backtest.

### ATR (Average True Range)

Mesure de la volatilité : amplitude moyenne d'une bougie sur les 14 dernières, en euros. Le « vrai range » d'une bougie est le plus grand de : plus haut − plus bas, |plus haut − clôture précédente|, |plus bas − clôture précédente| (ça tient compte des sauts de prix entre deux bougies).

Exemple : si l'ATR 4 h du bitcoin vaut 900 €, une bougie de 4 h bouge en moyenne de 900 €. Un stop placé à 300 € de l'entrée serait touché par du simple bruit ; à 2 × ATR = 1 800 €, il laisse respirer le prix.

## Gestion du risque

C'est la partie la plus importante : une stratégie moyenne avec une bonne gestion du risque survit ; une bonne stratégie sans gestion du risque finit par tout perdre.

![Exemple de trade](img/trade_exemple.png)

### Stop loss

Prix auquel on accepte d'avoir eu tort et on vend pour limiter la perte. Règle du bot : **stop = prix d'entrée − 2 × ATR**.

### Take profit

Prix auquel on encaisse le gain. Règle du bot : **objectif = entrée + 2 × (entrée − stop)**.

### Le « R » et le ratio gain/risque

**1 R** = ce qu'on perd si le stop est touché. Un gain de 2 R = deux fois la perte acceptée. Le bot vise **2 R pour 1 R risqué** (ratio 2:1).

Conséquence : il suffit d'avoir raison **un peu plus d'une fois sur trois** pour être à l'équilibre avant frais. Avec 10 trades, 4 gagnants à +2 R et 6 perdants à −1 R donnent +8 − 6 = **+2 R**.

### Risque par trade et taille de position

Le bot ne choisit pas « combien d'euros acheter » au hasard : il part de **combien il accepte de perdre**, soit **1 % du capital**.

**Exemple avec 100 € de capital, sur BTC/EUR :**

| Étape | Calcul | Résultat |
|---|---|---|
| Risque accepté | 1 % × 100 € | **1,00 €** |
| Prix d'entrée | | 60 000 € |
| ATR (4 h) | | 900 € |
| Stop loss | 60 000 − 2 × 900 | **58 200 €** |
| Take profit | 60 000 + 2 × 1 800 | **63 600 €** |
| Perte par BTC si stop touché, frais compris | 1 800 + 0,26 % × (60 000 + 58 200) | ≈ 2 107 € |
| Quantité achetée | 1,00 € / 2 107 € | **0,000475 BTC** |
| Montant investi | 0,000475 × 60 000 | **≈ 28,50 €** |

Si le stop est touché, on perd ~1 € (1 % du capital), pas 28,50 €. Si l'objectif est atteint, on gagne ~1,55 € après frais. Plus le marché est volatil (ATR élevé), plus le stop est loin, et **plus la position est petite** : le risque reste constant.

Garde-fous supplémentaires : une position ne dépasse jamais 95 % du cash disponible (pas de levier) ; un ordre de moins de 5 € n'est pas passé (minimums des plateformes) ; une seule position à la fois par paire.

### Drawdown

Baisse du capital depuis son plus haut. Si le capital monte à 108 €, puis descend à 95 €, le drawdown est de (108 − 95) / 108 = **12 %**. Le **drawdown maximal** est la pire baisse sur toute la période : il mesure la « douleur » qu'il faudra supporter.

![Drawdown](img/drawdown.png)

Pourquoi c'est important : après une perte de 50 %, il faut **+100 %** pour revenir au point de départ. Après −15 %, il faut +17,6 %.

### Coupe-circuit

Si le drawdown atteint **15 %**, le bot vend toutes ses positions et s'arrête. Il ne repart que si tu le réactives volontairement (commande `/resume`), après avoir compris ce qui s'est passé. Ça évite qu'une stratégie qui ne marche plus vide le compte.

### Pourquoi pas de levier

Avec un levier x10, une baisse de 10 % (fréquente en crypto, parfois en quelques heures) efface 100 % de la mise. Le levier multiplie aussi les frais et ajoute des frais de financement. Pour un bot de débutant, c'est le moyen le plus rapide de tout perdre.

## Évaluer une stratégie

### Backtest

Rejouer la stratégie sur l'historique, bougie par bougie, comme si le bot avait tourné à l'époque, avec frais et glissement. Ça répond à la question : « ces règles auraient-elles marché ? ». Ça ne garantit pas qu'elles marcheront demain.

### Les indicateurs de résultat

| Indicateur | Définition | Exemple |
|---|---|---|
| Rendement total | gain ou perte en % du capital de départ | 100 € → 110 € = +10 % |
| Rendement annualisé | rendement ramené à un an | +21 % sur 2 ans ≈ +10 %/an |
| Drawdown max | pire baisse depuis un plus haut | voir plus haut |
| Nombre de trades | plus il y en a, plus le résultat est fiable statistiquement | moins de 30 = peu fiable |
| Taux de réussite | % de trades gagnants | 35 % |
| Gain moyen / perte moyenne | en euros | +1,55 € / −1,00 € |
| Espérance par trade | gain moyen attendu par trade = taux de réussite × gain moyen − taux d'échec × perte moyenne | 0,35 × 2 R − 0,65 × 1 R = **+0,05 R** |
| Profit factor | total des gains / total des pertes | > 1 = rentable ; 1,5 = bon ; < 1 = perdant |
| Acheter et garder | ce qu'aurait donné un simple achat au début, gardé jusqu'à la fin | la référence à battre (ou à égaler avec moins de drawdown) |

### Sur-ajustement (overfitting)

Danger n° 1 du backtest. En essayant des centaines de réglages, on finit toujours par en trouver un qui aurait très bien marché **par hasard** sur le passé, et qui échouera ensuite. Signes d'alerte : très peu de trades, résultats qui s'effondrent quand on change un peu un paramètre, règles très compliquées.

### Période hors échantillon

Parade au sur-ajustement : on règle les paramètres sur une période (ici **2021 à 2024**), puis on vérifie, **sans rien changer**, sur une période jamais utilisée (ici **2025 à aujourd'hui**). Si les résultats tiennent sur les deux, la stratégie a plus de chances d'être robuste.

### Paper trading

Faire tourner le bot en direct, sur les vrais prix, avec de l'argent fictif. Ça vérifie ce que le backtest ne voit pas : bugs, pannes, données manquantes, écarts entre le prix prévu et le prix réel. On compare ensuite les résultats du paper trading avec ceux du backtest sur la même période.

## Cadre français

### Plateformes autorisées

Vérifier avant tout dépôt que la plateforme figure sur les registres officiels (AMF, ESMA/MiCA). L'AMF publie aussi une **liste noire** des sites non autorisés. Méfiance absolue envers les plateformes qui promettent des rendements garantis.

### Fiscalité (principes généraux)

- En France, pour un particulier, l'impôt porte sur les **plus-values réalisées lors d'une vente de crypto contre des euros** (ou d'un achat de bien avec des cryptos). Un échange crypto contre crypto n'est pas imposé au moment de l'échange.
- Les plus-values des particuliers sont soumises à un prélèvement forfaitaire d'environ **30 %** (impôt + prélèvements sociaux). Ce taux a évolué récemment : **vérifier le taux en vigueur sur impots.gouv.fr**.
- Exonération si le total des ventes de l'année ne dépasse pas **305 €**.
- Déclaration : formulaire **2086** (plus-values) et **3916-bis** (déclaration de chaque compte ouvert sur une plateforme étrangère, même inutilisé ; oubli sanctionné par une amende).
- Le calcul de la plus-value française utilise une formule globale sur l'ensemble du portefeuille : le journal du bot (tous les trades, dates, prix, frais) servira de base, mais un outil fiscal spécialisé ou un conseiller est recommandé.

Ces éléments sont généraux et ne remplacent pas les sources officielles ni un professionnel.

# La stratégie du bot, pas à pas

## Le principe

**Suivi de tendance** : on n'achète que quand le marché est en tendance haussière **et** qu'un nouvel élan haussier démarre, et on sort vite si on s'est trompé.

## Les règles

1. **Filtre de tendance** : la clôture est au-dessus de l'EMA 200.
2. **Signal d'élan** : l'EMA 20 est passée au-dessus de l'EMA 50 il y a au plus 3 bougies.
3. **Confirmation** : le RSI 14 est entre 50 et 70.
4. Si les 3 conditions sont réunies à la clôture d'une bougie de 4 h, et qu'il n'y a pas déjà une position sur cette paire : **achat**, avec la taille calculée pour risquer 1 % du capital.
5. **Stop loss** à entrée − 2 × ATR ; **take profit** à entrée + 4 × ATR (2 R).
6. **Sortie anticipée** si l'EMA 20 repasse sous l'EMA 50 (l'élan est fini).
7. **Coupe-circuit** à −15 % depuis le plus haut du capital.

## Exemple de trade de bout en bout

1. Mardi, 12 h : la bougie de 8 h–12 h sur BTC/EUR clôture à 60 000 €. L'EMA 200 est à 55 000 € (tendance haussière), l'EMA 20 vient de croiser l'EMA 50, le RSI est à 58. ATR = 900 €.
2. 12 h 02 : n8n appelle le bot. Le bot calcule : stop 58 200 €, objectif 63 600 €, quantité 0,000475 BTC (≈ 28,50 €). Il achète.
3. Telegram : « ACHAT BTC/EUR : 0,000475 à 60 030 (stop 58 230, objectif 63 630) ». *(prix légèrement décalés par le glissement)*
4. Les heures suivantes, le bot vérifie chaque bougie terminée : le prix a-t-il touché le stop ou l'objectif ?
5. Vendredi : une bougie atteint 63 700 €. L'objectif est touché, le bot vend à 63 630 €.
6. Telegram : « TAKE PROFIT BTC/EUR : vendu à 63 630, résultat +1,56 (+1,82 R) ».

Le « R » affiché est calculé hors frais : le risque initial est 0,000475 × 1 800 € = 0,86 €, et le gain net de 1,56 € vaut donc 1,82 R. Frais compris, le risque réel au stop est bien d'environ 1 €.

Scénario inverse : si le prix était tombé à 58 230 €, vente au stop, perte ≈ −1 € (−1 R).

## Paramètres réglables

| Paramètre | Valeur | Effet si on l'augmente |
|---|---|---|
| Timeframe | 4 h | moins de trades, moins de frais, signaux plus lents |
| EMA rapide / lente / tendance | 20 / 50 / 200 | signaux plus lents et moins nombreux |
| RSI min / max | 50 / 70 | max plus haut : accepte d'acheter plus tard dans la hausse |
| Délai max du croisement | 3 bougies | plus d'entrées, mais plus tardives |
| Stop | 2 × ATR | stop plus loin : moins souvent touché, positions plus petites |
| Ratio gain/risque | 2 | objectif plus loin : gains plus gros mais plus rares |
| Risque par trade | 1 % | gains et pertes plus forts ; au-delà de 2 % c'est risqué |
| Coupe-circuit | 15 % | le bot tolère une plus grosse baisse avant de s'arrêter |
| Frais / glissement | 0,26 % / 0,05 % | à ajuster à la grille réelle de la plateforme |

# Résultats du backtest

## Stratégie de départ (4 h)

Capital de départ 100 €, BTC/EUR et ETH/EUR, frais 0,26 % et glissement 0,05 % par ordre. Calcul du 16/12/2026.

| Indicateur | Réglage 2021–2024 | Hors échantillon 2025–2026 |
|---|---|---|
| Rendement total | **−10,3 %** | **−6,6 %** |
| Drawdown max | 15,3 % | 11,6 % |
| Nombre de trades | 82 | 35 |
| Taux de réussite | 31,7 % | 34,3 % |
| Profit factor | 0,80 | 0,71 |
| Coupe-circuit | déclenché le 11/06/2024 | non |
| Acheter et garder | +346,9 % (drawdown 77 %) | −58,9 % (drawdown 67 %) |

**Conclusion : la stratégie de départ en 4 h perd de l'argent.** Elle limite bien les pertes (drawdown contenu, coupe-circuit efficace, bien moins de pertes que l'achat-conservation en 2025–2026), mais elle ne gagne pas : le taux de réussite (~32 %) est trop proche du seuil d'équilibre (33 % pour un ratio 2:1), et les frais font le reste.

![Capital — période de réglage](../reports/backtest_reglage.png)

![Capital — hors échantillon](../reports/backtest_hors_echantillon.png)

## Exploration des réglages

32 variantes testées (timeframe 4 h ou 1 jour, stop 2 ou 3 ATR, ratio 2 ou 3, RSI max 70 ou 80, délai de croisement 3 ou 10 bougies), sans coupe-circuit, **choisies uniquement sur 2021–2024**, puis vérifiées sur 2025–2026.

| Constat | Détail |
|---|---|
| En **4 h**, presque toutes les variantes perdent | les frais, sur ~100 trades, effacent l'avantage |
| En **1 jour**, toutes les variantes sont positives sur 2021–2024 | de +0,5 % à +9,5 %, drawdown 6 à 12 % |
| Hors échantillon, les variantes 1 jour sont à l'équilibre ou légèrement positives | de −0,3 % à +3,3 %, drawdown < 3,5 %, alors que l'achat-conservation perd 59 % |
| Mais très peu de trades | 16 à 22 trades en 4 ans, 3 à 6 en 2 ans : **statistiquement pas fiable** |

**Lecture honnête** : aucune variante ne montre aujourd'hui un avantage solide. La piste « bougies journalières » protège bien le capital, mais avec un rendement modeste et trop peu de trades pour conclure. **Décision du 16/12/2026 : on garde les bougies de 4 h** pour le paper trading. La piste 1 jour reste documentée et pourra être retestée plus tard. Dans tous les cas, le paper trading sert d'abord à vérifier le bon fonctionnement, et la stratégie actuelle ne remplit pas les critères pour passer en réel.

# Utilisation au quotidien

## Les alertes Telegram

| Message | Signification | Que faire |
|---|---|---|
| ACHAT … (stop …, objectif …) | une position vient d'être ouverte | rien |
| TAKE PROFIT … | objectif atteint, gain encaissé | rien |
| STOP LOSS … | stop touché, perte limitée à ~1 % | rien, c'est prévu |
| SORTIE TENDANCE … | l'élan est fini, sortie avant le stop | rien |
| 🚨 Coupe-circuit | baisse de 15 %, bot arrêté | analyser avant de réactiver |
| ⚠️ TradingBot ne répond pas | le bot ou le PC est éteint, ou erreur | vérifier que le bot tourne |
| 📊 Récap quotidien (20 h) | capital, positions, derniers trades | lire |

## Ce qu'il faut surveiller pendant le rodage

La stratégie fait peu de trades (environ 20 par an sur les deux paires en 4 h, encore moins en 1 jour). En 4 à 8 semaines, on n'en verra que quelques-uns : le rodage sert d'abord à vérifier que **tout fonctionne**, pas à prouver que la stratégie gagne.

- Le bot tourne-t-il bien toutes les heures (pas de message d'erreur) ?
- Les trades ressemblent-ils à ceux du backtest (fréquence, taille, gains et pertes autour de +2 R / −1 R) ?
- Le capital fictif évolue-t-il comme prévu ? Noter les écarts.

## Critères pour passer en réel

À décider ensemble à la fin du rodage. Proposition : aucun bug ni ordre anormal pendant le rodage, trades conformes aux règles et au backtest, et une stratégie dont le backtest **hors échantillon** est positif avec un profit factor > 1,2 (ce n'est pas le cas de la version actuelle). Puis : petite somme, clés API **sans droit de retrait**, mêmes règles.
