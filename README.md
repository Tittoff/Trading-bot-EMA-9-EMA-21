# Trading bot EMA 9/21 — OKX Demo Trading

Bot Python de stratégie daily long/short basé sur le croisement des EMA 9 et 21. Il comprend un backtest sur CSV et une exécution limitée à **OKX Demo Trading en margin cross sur BTC-USDT**. Il n’a aucun mode live.

## Stratégie

- EMA rapide : 9 périodes.
- EMA lente : 21 périodes.
- `long_cross` : l’EMA 9 croise au-dessus de l’EMA 21 ; la cible devient long.
- `short_cross` : l’EMA 9 croise au-dessous de l’EMA 21 ; la cible devient short.
- Entre deux croisements, la position cible est conservée.
- Avant le premier croisement, la cible est flat.
- Seules les candles daily avec `confirm=1` sont utilisées sur OKX ; leurs dates sont converties en UTC+8.

## Prérequis

- Python 3.11 ou supérieur.
- Un compte OKX Demo Trading.
- Une clé API créée dans **Demo Trading API**, avec les permissions Read et Trade.
- Le margin cross activé sur le compte démo, le mode de position net et le leverage/borrow configuré pour BTC et USDT. Le bot ne modifie pas ces réglages.

Pour l’exécution avec orders, exporter les identifiants dans l’environnement, sans les committer :

```bash
export OKX_API_KEY="votre_cle_demo"
export OKX_API_SECRET="votre_secret_demo"
export OKX_API_PASSPHRASE="votre_passphrase_demo"
```

## Backtest sur CSV

Le CSV doit contenir les colonnes `date,open,high,low,close,volume`, avec des dates ISO `YYYY-MM-DD`.

```bash
python -m trading_bot backtest examples/daily_ohlcv.csv --signals-out /tmp/signals.csv
```

Options utiles : `--fast-period`, `--slow-period`, `--initial-cash`, `--fee-rate`, `--leverage`, `--trend-period`.

À chaque croisement, la position ouverte est clôturée puis inversée à l’open de la bougie suivante. Le JSON du backtest contient `tradeLog` avec les dates du signal, d’entrée et de sortie, les prix, la taille en USDT, le PnL et la liquidation éventuelle.

La taille de chaque position daily est de **100 % de l’équity après les frais d’entrée**. Les frais sont appliqués à chaque entrée et à chaque sortie, y compris lors d’une inversion.

### Filtre de tendance

Utiliser `--trend-period 50` ou `--trend-period 100` pour n’accepter que les croisements alignés avec la tendance :

- Au-dessus de l’EMA de tendance, seuls les longs sont pris (`close > EMA tendance`) ;
- En dessous, seuls les shorts sont pris (`close < EMA tendance`).
- Avec le filtre activé, aucune inversion directe : à un croisement avec position ouverte, le bot passe en `flat` à l’open suivant. Une nouvelle position n’est ouverte que depuis `flat` et si sa direction est alignée avec la tendance.
- Si la position actuelle est dans l’autre sens sans croisement, elle est aussi clôturée en `flat`.

Sans `--trend-period`, les croisements inversent normalement la position. Si l’EMA de tendance n’est pas encore disponible, les entrées depuis `flat` sont ignorées. L’EMA de tendance est également exportée dans le CSV des signaux.

La liquidation est une **estimation simplifiée à partir du leverage** :

- long : liquidation si `low <= entry_price × (1 - 1 / leverage)` ;
- short : liquidation si `high >= entry_price × (1 + 1 / leverage)`.

Avec `--leverage 2`, les seuils sont donc 50 % du prix d’entrée pour un long et 150 % pour un short. Après une liquidation, le bot reste flat jusqu’au prochain croisement. Ce calcul ne reproduit pas exactement le `liqPx` OKX : maintenance margin, funding, borrowing et frais de compte ne sont pas modélisés.

## Signaux OKX sans ordre

Cette commande utilise les données publiques OKX, ne demande aucune clé et n’envoie aucun ordre :

```bash
python -m trading_bot okx
```

## Exécution sur OKX Demo Trading

L’option `--execute` est obligatoire pour synchroniser la position et envoyer des orders :

```bash
python -m trading_bot okx --execute --order-size 0.001
```

La taille est exprimée en BTC. Les cibles sont `+order-size` en long, `-order-size` en short et `0` en flat.

Le bot :

1. Récupère la position courante sur OKX.
2. Calcule l’écart avec la position cible.
3. Arrondit la quantité au `lotSz` de l’instrument.
4. Envoie un order **limit IOC** au dernier prix arrondi au `tickSz`.
5. Relit la position pour confirmer le résultat.

Les orders IOC utilisent une taille en devise de base des deux côtés, contrairement aux orders market margin dont le `sz` buy est exprimé en devise cotée. En cas d’erreur ou de timeout, le bot ne réessaie pas automatiquement un order pour éviter un doublon ; vérifier la position et les orders sur OKX.

## Tests

```bash
python -m unittest discover -s tests -v
```

## Documentation OKX

- [Guide API OKX v5](https://www.okx.com/docs-v5/en/)
- [Présentation du Demo Trading](https://www.okx.com/en-us/help/how-to-use-demo-trading)

Ce projet est un outil technique de backtest et de paper trading, pas un conseil en investissement.
