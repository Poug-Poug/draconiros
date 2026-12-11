# Atelier Draconiros

Rentabilité des crafts Dofus 3 sur Draconiros : coût de craft et marge au prix moyen du jeu (MizanBot), recettes et images (DofusDB), popularité (Huzounet), favoris et calculateur de ressources.

- **Sur un PC** : `python server.py` (ou les lanceurs Windows / Mac), puis http://localhost:8765
- **Sur le VPS** : projet Docker `docker-compose.yml` ; au démarrage, le conteneur télécharge la dernière version de ce dépôt (`bootstrap.py`).
- **Relevés vidéo** : `data/releves.json` → `{"<id objet>": {"min": prix_mini, "v30": ventes_30_jours, "at": timestamp}}`
