# 2. « Memory limit exceeded » sur un gros GROUP BY

*[English version](02-memory-limit-group-by.md)*

## Symptôme

Une agrégation échoue avec le code 241 :

```
Code: 241. DB::Exception: Query memory limit exceeded: would use 2.00 GiB ...
maximum: 2.00 GiB: While executing AggregatingTransform. (MEMORY_LIMIT_EXCEEDED)
```

Souvent, la requête fonctionne pour un petit client et échoue pour le plus gros.

## Cause

`GROUP BY` garde en mémoire une entrée par groupe, dans une table de hachage. La mémoire dépend du **nombre de groupes**, pas du nombre de lignes renvoyées. `LIMIT 10` n'aide pas : il faut compter tous les groupes avant de connaître les 10 premiers.

Notre exemple regroupe 28 millions de ventes par adresse complète, soit environ 15 millions de groupes.

## Solution

À essayer dans cet ordre :

1. **Agréger moins de données.** Filtrez plus tôt avec `WHERE` et retirez du `GROUP BY` les colonnes inutiles.
2. **Accepter un résultat approché** pour compter des valeurs distinctes : `uniq(user_id)` consomme beaucoup moins de mémoire que `uniqExact(user_id)`.
3. **Autoriser l'agrégation à écrire sur disque.** Commencez avec environ la moitié de la limite mémoire :

   ```sql
   SELECT postcode1, postcode2, street, addr1, addr2, count() AS sales
   FROM uk_by_address
   GROUP BY postcode1, postcode2, street, addr1, addr2
   ORDER BY sales DESC
   LIMIT 10
   SETTINGS max_memory_usage = 2147483648,
            max_bytes_before_external_group_by = 1073741824;
   ```

   Dans notre test, la requête se termine en 4 secondes environ avec 1,1 Gio. Sans écriture sur disque, elle échoue à 2 Gio.
4. **Agréger dans l'ordre de la clé** si les colonnes du `GROUP BY` contiennent le début de la clé `ORDER BY` de la table : `optimize_aggregation_in_order = 1`. Notre test n'a utilisé qu'environ 0,3 Gio, mais a duré environ 14 secondes.
5. **Pré-agréger** avec une vue matérialisée si le même rapport revient souvent.

Les versions récentes écrivent déjà sur disque par défaut, à 50 % de la limite mémoire (`max_bytes_ratio_before_external_group_by = 0.5`). Vérifiez d'abord la valeur sur votre serveur.

**L'écriture sur disque est active et la requête échoue encore ?** Nous avons observé deux cas avec une limite de 1 Gio :

- La requête échoue presque aussitôt, avant de pouvoir écrire sur disque. ClickHouse retient la taille de la table de hachage des exécutions précédentes et réserve cette mémoire dès le départ. `max_size_to_preallocate_for_aggregation = 0` désactive ce comportement.
- La requête lit ensuite toutes les lignes, mais échoue pendant la fusion des données écrites sur disque. Écrire sur disque réduit le besoin de mémoire sans le supprimer. L'option 4 a fonctionné avec la même limite de 1 Gio.

## Comment vérifier

L'écriture sur disque est-elle configurée ?

```sql
SELECT name, value
FROM system.settings
WHERE name IN ('max_memory_usage',
               'max_bytes_before_external_group_by',
               'max_bytes_ratio_before_external_group_by');
```

Quelles requêtes ont utilisé le plus de mémoire, ont-elles échoué, ont-elles écrit sur disque ?

```sql
SELECT
    event_time,
    exception_code,
    formatReadableSize(memory_usage) AS peak_memory,
    ProfileEvents['ExternalAggregationWritePart'] AS parts_written_to_disk,
    substring(query, 1, 100) AS query_start
FROM system.query_log
WHERE type != 'QueryStart'
  AND event_time > now() - INTERVAL 1 DAY
ORDER BY memory_usage DESC
LIMIT 10;
```

Après la correction, `exception_code` vaut 0. Si la requête a écrit sur disque, `parts_written_to_disk` est supérieur à 0.
