# OtterKlasse – egyszerű privát fotóoldal

Ez a változat csak a szükséges dolgokat tartalmazza:
- Fotóalbumok
- Fényképek megtekintése és letöltése
- Teljes album letöltése ZIP-ben
- Tanári/admin feltöltés
- Egyszerű üzenőfal, kiírásonkénti hozzászólásokkal
- Szülői fiókok
- Telefonon és számítógépen használható

## Indítás számítógépen
Python 3.11+ szükséges.

```bash
pip install -r requirements.txt
python app.py
```

Ezután: http://localhost:5000

Alap admin:
email: admin@otterklasse.local
jelszó: ChangeMe123!

Éles használat előtt az admin jelszót és az OTTER_SECRET értékét meg kell változtatni.

## Online használat
A projekt Dockerfile-lal készült, így olyan tárhelyre telepíthető, amely támogat Docker alkalmazást és tartós tárhelyet. A `data/` mappa tartalmazza az adatbázist és a feltöltött képeket, ezért éles környezetben tartós storage szükséges.

## Fontos
Iskolai/gyerekfotók miatt az alkalmazást csak HTTPS-en és privát belépéssel szabad használni. A szülői fiókokat az admin hozza létre.
