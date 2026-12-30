# Vantrak

Toutes les courses de sport auto, à l'heure de Paris : F1, WEC, ELMS, Asian Le Mans, IMSA, IndyCar, NASCAR, GT World Challenge, DTM, Super GT, Super Formula, Formula E, WRC, MX-5 Cup, Porsche Cup… (une cinquantaine de séries).

**Site :** https://nawetiti.github.io/Vantrak/

## Ce que ça fait
- **Maintenant** : ce qui est en piste, le compte à rebours du prochain départ, les 7 prochains jours et le rattrapage des derniers week-ends.
- **Week-end** : chaque séance à l'heure de Paris, avec le résultat de chaque séance (F1, NASCAR), les vainqueurs (autres séries) et les articles.
- **Séries** : calendrier de la saison, classements, articles. L'étoile marque tes séries favorites.
- **Alertes** : un calendrier par série à ajouter à l'iPhone (alerte 30 min avant chaque séance).
- Mode « sans spoiler » pour masquer les résultats.

## Comment ça tourne tout seul
Une tâche GitHub Actions (`.github/workflows/update.yml`) tourne toutes les 3 heures, gratuitement :
1. `python -m pipeline.main` récupère les sources gratuites et sans clé :
   - **OpenF1** et **Jolpica** : séances, résultats de chaque séance et classements F1 ;
   - **flux public NASCAR** : séances et résultats (Cup, O'Reilly, Truck) ;
   - **Wikipédia** : calendriers, vainqueurs et classements de toutes les autres séries ;
   - **flux RSS** des sites spécialisés pour les articles.
2. Elle écrit `site/data/*.json` et `site/ics/*.ics`, puis publie `site/` sur GitHub Pages.

Si une source change ou tombe, les autres continuent ; une série sans source garde le calendrier saisi dans `config/seed/`.

## Ajouter une série
Ajoute un bloc dans `config/series.yml` (nom, discipline, zone, titre de la page Wikipédia de la saison, couleur). Rien d'autre à toucher.

## Lancer en local
```
pip install -r requirements.txt
python -m pipeline.main          # ONLY=f1,wec pour quelques séries
python -m http.server -d site 8000
```
