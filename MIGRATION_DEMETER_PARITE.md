# Migration Blockfrost → Demeter : parité stricte

Référence : release publique `CspoE`, commit `55de8ed6545742cddc5b0d2e45396901d90b50f4`, moteur 6.3.13. La base SQL, ses schémas et les archives d'époque restent inchangés.

## Critère de passage

Pour une même époque close, un même pool et les mêmes listes ordonnées N-1, les preuves `closed_epoch_evidence` doivent être **strictement identiques** : champs, types, valeurs, ordre des listes. Un champ manquant, un `404`, une limite de pagination ou un changement d'ordre est un échec. La comparaison hors ligne de deux JSON est disponible via `scripts/CspoE_provider_parity.py --left-json ... --right-json ...`. Le script n'écrit rien dans la base.

La parité des preuves est nécessaire, puis il faut aussi comparer les snapshots métier et le replay complet des époques 245–644 aux références historiques. Aucun écart n'est accepté pour délégants/propriétaires, positions et fidélité, stakes en lovelace, récompenses, blocs, paramètres du pool et transitions. Les comparaisons portent sur une même hauteur/époque stabilisée pour éviter les différences de cache en temps réel.

## Étapes et portes de sortie

1. **Inventaire (fait)** : tous les clients partagent `core/blockfrost.py`. Le moteur, les notifications, l'initialisation et le replay l'utilisent. Demeter/Dolos documente la plupart des routes utilisées ; `/pools/{id}/blocks` n'est pas annoncé dans la couverture publiée. Il faut tester la route ou prévoir une adaptation explicite pour le watcher des blocs.
2. **Point de bascule réversible (fait, local)** : `CSPOE_CHAIN_BASE_URL` et `CSPOE_CHAIN_PROJECT_ID` sont facultatifs. Sans eux, comportement et adresse Blockfrost inchangés. Pour Demeter mainnet : `CSPOE_CHAIN_BASE_URL=https://cardano-mainnet.blockfrost-m1.dmtr.host/api/v0` ; clé de port dans `CSPOE_CHAIN_PROJECT_ID`, jamais dans Git. Cette configuration ne doit pas être activée en production avant certification.
3. **Contrat des routes (en cours)** : vérifier réponses, pagination, `order`, erreurs 401/404/429, `Retry-After`, disponibilité historique complète et fraîcheur pour chaque appel de `core/blockfrost.py`, avec priorité à stakes, récompenses, certificats, blocs et historiques de pool. Le client suspend maintenant une requête 429 dont le délai dépasse une minute, sans relance prématurée. Tester séparément les notifications en temps réel et le watcher de DRep.
4. **Parité de preuves (outil initial fait)** : collecter les deux fournisseurs sur des époques closes représentatives, puis sur toute la plage historique, avec les mêmes entrées N-1. Le comparateur refuse toute divergence et ne masque pas les données. Examiner chaque différence ; corriger dans la couche d'accès au fournisseur sans changer les formules métier.
5. **Certification métier (à faire)** : exécuter les selftests existants, puis le replay 245–644 et les transitions sur une copie isolée des données ; comparer aux références historiques et aux sorties Blockfrost. Cas obligatoires : délégant à stake zéro, sortie par délégation, désenregistrement, propriétaire et changement de certificat, récompenses multi-époques, blocs ordonnés et fin d'époque. Aucune écriture sur la base de production.
6. **Bascule contrôlée (bloquée tant que la parité est inconnue)** : déployer le code inchangé côté base ; activer Demeter seulement après passage intégral ; garder un retour immédiat à la configuration Blockfrost tant que celui-ci est disponible. Surveiller santé, époques et notifications sans prendre un simple HTTP 200 pour une preuve de parité.

## Comparaison directe

Deux variables d'environnement distinctes, `CSPOE_PARITY_REFERENCE_KEY` et `CSPOE_PARITY_CANDIDATE_KEY`, servent uniquement au banc de comparaison ; elles ne sont ni affichées ni enregistrées. Exemple :

```bash
python3 scripts/CspoE_provider_parity.py --epoch 644 --pool-id "$BECH32_POOL_ID" \
  --previous-delegators-json /chemin/prive/delegants_643.json \
  --previous-owners-json /chemin/prive/proprietaires_643.json
```

Sans listes N-1, le script compare les preuves pour les entrées vides ; cela ne valide **pas** la récupération des titulaires à stake zéro. Toute panne de l'un des fournisseurs donne un résultat d'échec distinct (`stage=fetch`). Des clés de port réelles et un accès Blockfrost encore actif sont nécessaires pour certifier la parité en direct. GraphQL/autohébergement reste une voie de repli : un nœud Cardano, un index historique complet et un adaptateur reproduisant exactement ce contrat seraient requis ; GraphQL seul ne garantit ni les snapshots historiques ni l'ordre hérité.
