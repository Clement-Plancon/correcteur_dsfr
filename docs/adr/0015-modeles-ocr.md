# ADR 0015 — Choix du modèle de reconnaissance de caractères

- Statut : accepté
- Date : 2026-12-07

## Contexte

La reconnaissance de caractères (OCR) utilise Tesseract 5 avec le modèle français `fast` du
paquet Debian `tesseract-ocr-fra`, précédé d'un prétraitement : orientation, redressement et
contraste (ADR 0005, `documents/ocr.py`). Le périmètre P1 (O4) demande une comparaison
mesurée avec d'autres modèles libres utilisables hors ligne.

## Options évaluées

Banc `evaluation/ocr_benchmark.py`, résultats `evaluation/results/ocr.json` et
`docs/BENCHMARKS.md`.

| Option | Licence | Résultat |
|---|---|---|
| Tesseract `fra` fast (Debian) + prétraitement | Apache-2.0 | CER 0,0091, WER 0,0314, 4,2 s/page |
| Tesseract `fra` best (tessdata_best) + prétraitement | Apache-2.0 | CER 0,0089, WER 0,0233, 5,2 s/page |
| OnnxTR crnn_vgg16_bn (docTR, ONNX) | Apache-2.0 | CER 0,0146, WER 0,0802, 9,2 s/page, 164 Mo |
| OnnxTR parseq multilingue | Apache-2.0 | CER 0,0234, WER 0,1064, 47 s/page, 198 Mo |

Écartés sans mesure :
- EasyOCR et PaddleOCR : ils exigent PyTorch ou Paddle, plusieurs centaines de mégaoctets de
  dépendances, et téléchargent leurs modèles au premier usage.
- Kraken et Calamari : ils sont conçus pour les documents historiques et doivent être entraînés.

## Décision

- **Défaut inchangé** : Tesseract `fast` du paquet Debian, avec prétraitement. Il est fourni
  par la distribution, sans téléchargement, pour 1,1 Mo, et c'est le plus rapide.
- **Option** : modèle `best`, à monter par `deploy/docker-compose.ocr-best.yml`
  (`TESSDATA_PREFIX`). Il réduit d'un quart les mots mal lus, mais demande environ 25 % de
  temps en plus. L'administrateur le récupère sur un poste connecté, dans le dépôt
  `tesseract-ocr/tessdata_best` (Apache-2.0). Fichier mesuré : `fra.traineddata`, sha256
  `907743d98915c91a3906dfbf6e48b97598346698fe53aaa797e1a064ffcac913`, obtenu par le miroir
  Hugging Face `lm-kit/tessdata-best`, le dépôt GitHub n'étant pas joignable depuis la machine
  de mesure. Il faut aussi y copier `osd.traineddata` et les dossiers `configs/` et
  `tessconfigs/` du paquet Debian. Vérifié sur la pile : 21 formats sur 21 analysés.
- OnnxTR (docTR) n'est pas retenu : il est moins précis sur ces pages, et son alphabet ignore
  l'apostrophe typographique, les guillemets français et « œ ». Il est aussi plus lent et
  plus lourd.

## Conséquences

- Aucune dépendance nouvelle dans l'image ; le modèle `best` reste un choix d'exploitation.
- Mesure à refaire sur des numérisations réelles de l'organisation avant de changer le défaut.
