# FVG Smučišča (PromoTurismoFVG) – Interaktivni zemljevid in panorame

Mobilno prilagojena spletna aplikacija za vseh 7 smučišč PromoTurismoFVG (CARTAneve 2026/27):
- **GPS Zemljevid** (OpenTopoMap / Satelit + OpenSnowMap proge)
- **Panorama** z interaktivnimi značkami za odprte/zaprte proge in naprave (za Tarvisio je slika in pozicije že pripravljene)
- **Izračun dolžin in odstotkov** odprtih prog (skupaj + modre, rdeče, črne)
- **Samodejno dnevno posodabljanje** prek GitHub Actions (`data.json`)

## Hitra vzpostavitev na GitHub Pages

1. Ustvarite nov javen repozitorij na GitHubu (npr. `fvg-smucisca`) in naložite celotno vsebino tega ZIP arhiva.
2. Odprite **Settings → Pages** in nastavite **Deploy from a branch** → `main` / `/ (root)`.
3. Pod **Actions** enkrat ročno zaženite workflow **Posodobi Infoneve data.json**, ki bo ustvaril `data.json`.
4. (Opcijsko) V mapo `maps/` dodajte panoramske slike za ostalih 6 smučišč (`zoncolan.jpg`, `sellanevea.jpg`, `fornidisopra.jpg`, `sappada.jpg`, `piancavallo.jpg`, `sauris.jpg`), v aplikaciji uporabite gumb **TOČKE** za postavitev značk in izvoženi `panorama_pins.json` shranite v koren repozitorija.

## Podatki v živo (Cloudflare Worker)

Aplikacija ob vsakem odprtju prebere stran Infoneve prek posrednika
`https://fvg-infoneve.pazii2004.workers.dev/` (koda: `cloudflare/worker.js`).
Strežnik `turismofvg.it` sam ne dovoli branja z drugih strani (CORS) in blokira GitHub Actions.
Če posrednik ne odgovori, aplikacija uporabi zadnji `data.json`, sicer vgrajene podatke.
Desno zgoraj piše vir: **V živo: …** ali **Infoneve: …** (data.json).

## Posodabljanje podatkov s telefona (Android / Termux), rezerva

Strežnik `turismofvg.it` ne odgovarja GitHubovim strežnikom, zato je samodejni urnik v GitHub Actions izklopljen. Podatke posodobite s telefona.

### Enkratna nastavitev
1. Iz **F-Droid** (https://f-droid.org) namestite aplikacijo **Termux** (ne iz Trgovine Play).
2. V Termuxu:
   ```bash
   pkg update && pkg install python git python-lxml
   pip install requests beautifulsoup4
   git clone https://github.com/IzidorAQ/fvg-smucisca
   cd fvg-smucisca
   git config --global user.name "IzidorAQ"
   git config --global user.email "vas@email"
   git config --global credential.helper store
   ```
3. Na GitHubu ustvarite žeton: **Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token**
   - *Repository access*: Only select repositories → `fvg-smucisca`
   - *Permissions → Contents*: **Read and write**
   - Žeton kopirajte (prikaže se samo enkrat).

### Posodobitev (vsakič)
```bash
cd ~/fvg-smucisca && ./posodobi.sh
```
Ob prvem pošiljanju vnesite uporabniško ime `IzidorAQ`, kot geslo pa **žeton**. Termux si ga zapomni.
Za preverjanje razčlenjevanja strani: `./posodobi.sh --debug`.
