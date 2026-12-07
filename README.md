## Jak přidat filmy (vše přes web GitHubu, nic se neinstaluje)

1. **Nahrajte videa.** Otevřete složku `films` → **Add file → Upload files** → přetáhněte ukázky → **Commit changes**.
   - Požadavky na videa najdete níže v části „Jaká mají být videa“.
   - Název souboru může být libovolný, např. `Sůl.mp4`.
2. **Počkejte 1–3 minuty.** GitHub (záložka **Actions**) sám vytvoří ke každému videu náhled ve složce `posters` a do tabulky `films.csv` přidá řádek pro každý nový soubor.
3. **STILLS.** Pokud chcete u filmu vlastní obrázek místo automatického náhledu, nahrajte ho do složky `posters` se **stejným názvem jako video**, jen s příponou obrázku: k videu `Sůl.mp4` patří `Sůl.jpg` (nebo `.png`, `.webp`). Velikost nevadí, GitHub ho sám zmenší na 960 px. Still se dá nahrát před videem i po něm a GitHub ho nikdy nepřepíše. Chcete-li ho vyměnit, nahrajte nový se stejným názvem; chcete-li zpět automatický náhled, still smažte.
4. **Vyplňte název, autora, rok a délku.** Otevřete `films.csv` → ikona tužky (**Edit**) → vyplňte řádky → **Commit changes**:

```
video;title;author;year;duration
Sůl.mp4;Sůl;Jana Nováková;2026;14:26
Noc v lese.mp4;Noc v lese;Petr Svoboda;2025;08:03
```

- `video` je název souboru ve složce `films`. Ten neměňte.
- `title` (název), `author` (autor), `year` (rok), `duration` (délka) uvidí návštěvník po otevření filmu: název písmem Panell Expanded, pod ním autor · rok · délka písmem Neue Haas Display. 
- Každý film je na obrazovce ostře vždy nejvýš jednou. Teprve když jsou na obrazovce už všechny filmy (málo filmů), může se některý zopakovat: nejvýš dvakrát, co nejdál od prvního výskytu a vždy rozostřený s duhovou aberací. Při méně než cca 50 filmech je v prostoru i méně snímků, aby opakování bylo málo.
- Chcete-li film odebrat, smažte jeho soubor ve složce `films` i jeho řádek v `films.csv`.

Změny se na webu objeví 2–4 minuty po **Commit changes** (GitHub navíc přepočítá náhledy pro web).

## Jaká mají být videa

| | |
|---|---|
| Formát | **MP4 (H.264)** |
| Rozlišení | **1280×720**, na šířku 16:9 |
| Délka | **6–8 sekund**, maximálně 15 |
| Velikost | **do 3 MB**, maximálně 5 MB (datový tok cca 2 Mbit/s) |
| Zvuk | není potřeba, web ho nepřehrává |
| Snímková frekvence | 24 nebo 25 fps |
| Obsah | bez titulků, log a černých políček na začátku a na konci: ukázka se přehrává ve smyčce |

---

## Pro webového vývojáře (vložení na web)

Stránka je statická a běží na GitHub Pages na adrese **https://okp9911.github.io/famufest43/**. Na hlavní stránku famufest.cz (místo současného videa v hlavičce) ji vložte pomocí iframe:

```html
<iframe src="https://okp9911.github.io/famufest43/" title="FAMUFEST films"
        style="display:block;width:100%;height:80vh;border:0" loading="lazy"></iframe>
```

V iframe se stránka sama přepne do režimu „vloženo“: svislý swipe na telefonu posouvá stránku (prostor filmů se posouvá jen vodorovně a pinch gestem), kolečko myši přibližuje jen s Ctrl/⌘, takže se stránka nad blokem normálně posouvá.

| Parametr | Co dělá |
|---|---|
| `?wheel=on` | kolečko myši přibližuje vždy (i bez Ctrl/⌘) |
| `?embed=0` / `?embed=1` | vynutí samostatný / vložený režim |

### Datová a výkonová zátěž

- **Při načtení** se stáhne jen `web/index.json` a několik listů s malými náhledy (`web/thumb-*`, `web/heavy-*`, `web/light-*`): pro 130 filmů cca **0,8–1,2 MB**, 7–10 požadavků. Filmy naběhnou postupně, nic nečeká na vše.
- **Pohyb myší, lupa, drag a zoom nestahují nic.** Pouze snímek, který je zobrazený velký a ostrý (nebo na kterém kurzor chvíli stojí), si jednou dotáhne ostřejší still `web/hd/*.webp` (cca 15–30 KB), max. 2 souběžně, držených max. 56 (telefon 24).
- **Snímky v zorném poli hrají video**, ale malou kopii: GitHub z každé ukázky udělá `web/mini/*.mp4` (384×216, bez zvuku, cca 150–300 KB místo 3–5 MB). Hraje nejvýš 8 největších ostrých snímků na obrazovce (telefon 4, `?live=N` mění počet, `?live=0` jen stilly). Každá kopie se stáhne jednou a zůstává v paměti, takže návrat k filmu ani pohyb myší ji znovu nestahuje. Strop pro celou návštěvu je součet všech kopií (130 filmů ≈ 20–30 MB), běžně se stáhne jen zlomek.
- **Plné video** (`films/…`) se stáhne až po kliknutí na film a po zavření se uvolní.
- **Efekt rozostření (Lens distortion)** se už nepočítá v prohlížeči: GitHub ho předpočítá při nahrání (`tools/web_assets.py`) a stránka jen kreslí hotové obrázky. Žádné WebGL, žádné canvasy pro každý film.
- **Vykreslování** běží jen když je blok vidět (IntersectionObserver), záložka je aktivní, film není otevřený a něco se hýbe. Telefon kreslí 30 fps při nižším rozlišení; na pomalém zařízení stránka sama sníží rozlišení a hustotu snímků. Zrnitost je statická vrstva v CSS, ne překreslování canvasu.
- **`prefers-reduced-motion` nebo úspora dat (Save-Data / 2G):** prostor stojí, videa se nepřehrávají (jen stilly), na úspoře dat se nestahují ani ostřejší stilly.

Měření (Chrome, 130 filmů, ukázky po 3 MB): při načtení dříve cca 9 MB náhledů, nyní cca 0,8 MB; 2 s pohybu myší dříve 11 videí / 26 MB, nyní 3–5 malých kopií / cca 1 MB; prvních 17 s na stránce celkem cca 4 MB (telefon cca 2,3 MB). Na emulovaném telefonu (CPU 4× zpomalené) dříve medián 67 ms na snímek, nyní hlavní vlákno drží 60 Hz a kreslí stabilně 30 fps.

### Písma

`fonts/PanellExpanded-TRIAL-Regular.woff2` (název filmu) a `fonts/NeueHaasDisplay-Roman.woff2` (autor, rok, délka), načítají se až po náhledech (cca 100 KB). **Panell Expanded je zkušební (TRIAL) verze, jejíž licence nedovoluje umístění na veřejném serveru; před spuštěním ji nahraďte zakoupenou webovou licencí (stejný název souboru, nebo upravte `@font-face` v `index.html`). Neue Haas Display také vyžaduje webovou licenci.**

### Data

`films.csv` (`video;title;author;year;duration`, sloupec `year` je nepovinný, UTF-8, oddělovač `;` nebo `,`), videa ve složce `films/`, náhledy v `posters/<stejný název>.jpg`. Skript `tools/prepare.py` (spouští ho `.github/workflows/films.yml` při každém nahrání, potřebuje ffmpeg, numpy a Pillow) vytvoří chybějící náhledy, převede videa, která nejsou H.264 MP4, na H.264 MP4 bez zvuku, doplní do `films.csv` chybějící soubory a nakonec `tools/web_assets.py` vygeneruje složku `web/` (listy náhledů, předpočítaný efekt, malé kopie videí, `index.json`). Složku `web/` needitujte ručně. Dokud `web/` neexistuje, stránka si vezme přímo náhledy z `posters/` (bez efektu rozostření). Limity GitHub Pages: web do 1 GB, provoz cca 100 GB měsíčně (měkký limit).
