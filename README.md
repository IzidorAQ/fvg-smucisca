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
