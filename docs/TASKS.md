# HerpKeeper – úkolová matice

Pravidla pro každý úkol:
- Nejdřív přečti `docs/SPEC.md`, drž se stacku a struktury z něj. Nové závislosti jen se zdůvodněním v PR.
- Kompletní kód bez zástupných komentářů a TODO. Typové anotace, `ruff` čistý, testy zelené.
- Všechny texty UI přes `_()`, zdrojově anglicky, překlad do `cs` ve stejném PR. Identifikátory anglicky.
- Každá změna schématu = Alembic migrace. Žádná tajemství ani osobní data v repu.
- Jeden úkol = jedna větev a jeden PR s popisem, co a jak ověřit.

## Fáze 0 – příprava repozitáře (hotovo)

Soukromý repozitář (zveřejnění viz Fáze P), licence Apache-2.0, README (EN + CS), `repository.yaml`, `herpkeeper/config.yaml` s překlady voleb, `DOCS.md`, `CHANGELOG.md`, SPEC a TASKS v `docs/`.

## Fáze 1 – MVP (termín: konec listopadu 2026)

| ID | Úkol | Závisí na | Akceptace |
|---|---|---|---|
| T01 | Dockerfile, `pyproject.toml` + `uv.lock`, FastAPI s `/health`, `docker-compose.dev.yml`, `.pre-commit-config.yaml` (gitleaks, ruff), CI workflows: lint, testy a gitleaks na PR + `build.yml` (image do GHCR při tagu, SPEC §11) | – | `docker compose -f docker-compose.dev.yml up` vrací 200 na `/health`; add-on se v HA sestaví a zobrazí panel „HerpKeeper“ |
| T02 | `ingress.py` (`root_path` z `X-Ingress-Path`, allowlist `172.30.32.2`, uživatel z `X-Remote-User-*`, CSRF), globální error handlery, strukturované logování, `i18n.py` (Babel, výběr jazyka, formátování) | T01 | Požadavek z jiné IP → 403 (mimo DEV_MODE); odkazy mají prefix ingressu; `Accept-Language: cs` → česky, jinak anglicky; chyba vrací přeloženou stránku bez tracebacku; CI hlídá nepřeložené řetězce |
| T03 | `db.py`, `models.py`, první Alembic migrace, seed z YAML (druhy, geny, `named_combo`) s názvy `en` + `cs` | T01 | Čistá DB se vytvoří při startu; seed je idempotentní (2. start nic nezdvojí); pragmas ověřeny testem |
| T04 | Zvířata: seznam s filtry, detail, vytvoření/úprava, genetika zvířete s validací zygotnosti, soft delete, optimistický zámek | T02, T03 | Neplatná kombinace (např. `het` u Pastel) se neuloží a ukáže chybu u pole; souběžná úprava → 409; název morfu se skládá ve správném pořadí |
| T05 | Události: rychlý zápis (nakrmeno/odmítl/svlek/váha/poznámka) s vrácením do 10 s, časová osa, váhový graf SVG, pydantic validace `payload` podle typu | T04 | Záznam jedním klepnutím na mobilu; neplatná váha (≤ 0, > 20 000 g) se odmítne; graf funguje i s jedním bodem a bez dat |
| T06 ✅ | Umístění: místnosti, skříně, přihrádky, racky s policemi a sloupci, boxy zakládané z mřížky, přiřazení entit na kterékoli patro, cílové rozsahy, pravidla ustájení, přesuny, okruhy, údržba, import popisu z YAML a čtyři obrazovky, které to kreslí | T04 | Naskenovaný nebo ručně zadaný `HK:PR-0001` otevře kartu; neznámý kód → srozumitelná hláška; neexistující entity ID se uloží, ale označí se varováním |
| T07 | `media.py`: upload fotek a dokladů, HEIC → WebP (`pillow-heif`), resize 1600/400 px, odstranění EXIF, limity velikosti a MIME | T04 | iPhone HEIC se nahraje a zobrazí; soubor > 15 MB nebo špatný typ → 413/415 s hláškou; bez připojeného share → 503 a UI jede dál |
| T08 | Chov: páry sezóny, události páru, snůšky, inkubace s dopočtem líhnutí, průvodce líhnutím zakládající mláďata | T04, T05 | Mláďata mají rodiče, `clutch_id`, pohlaví `U`, stav `juvenile`, UID v řadě druhu; počet > oplozená vejce se odmítne |
| T09 | Přehled (dashboard): dnes ke krmení (podle intervalu druhu a posledního `feed`), aktivní páry, inkubace s odpočtem, stav poslední zálohy | T05, T08, T10 | Zvíře bez krmení se objeví v den splatnosti; inkubace ukazuje zbývající dny |
| T10 | `backup.py` + `scheduler.py`: noční záloha 02:30 s kontrolou integrity a rotací, `--checkpoint` pro `backup_pre` | T03 | Záloha vznikne, projde `integrity_check`, staré se smažou; nedostupný `backup_path` → chyba uložena a vidět na přehledu, add-on nespadne |

Z T06 vypadlo do vlastní práce (viz issue #1): editace ustájení v UI (dnes jen soubor `housing.yaml`), přesun zvířete mezi místy z obrazovky, posouzení místa proti `housing_rule`, porovnání `climate_target` s tím, co entita hlásí, termíny údržby z intervalu, a QR štítky se skenerem.

## Fáze 1b – krmné chovy (termín: prosinec 2026)

| ID | Úkol | Závisí na | Akceptace |
|---|---|---|---|
| T18 | Krmné chovy: `feeder_item`, `colony`, `litter`, `stock_movement`, seed krmných druhů a velikostí; UI pro mastomys (skupiny, vrhy, zásoba po velikostech z věku), dubia (sklizeň, inventura) a sklad cvrčků (nákupní dávky, úhyn, stáří) | T03, T06 | Zásoba = součet pohybů (test); vrh přejde do další velikosti podle věku; inventura zapíše rozdíl; dávka po `cricket_max_age_days` ukazuje varování |
| T1b-20 ✅ | Kolonii bez záznamů jde smazat, se záznamy jen ukončit | T18 | Kolonie s vrhem nebo pohybem vrátí na smazání 409 a zůstane; prázdná zmizí |
| T1b-21 ✅ | Katalog druhů: vlastní chované i krmné druhy, karta druhu s profilem a chovatelskou příručkou, referenční data s `source` a `customised` | T03 | Seed nepřepíše nic, co chovatel uložil; druh se zvířaty nebo geny nejde smazat; rozsahy min ≤ max hlídá formulář i seed |
| T1b-22 ✅ | Balík 21 druhů (hadi, ještěři, želvy, obojživelníci, bezobratlí) s cílovým klimatem a pásmy ustájení; každý údaj ověřený ve dvou nezávislých zdrojích | T1b-21 | Neověřený údaj zůstane prázdný; karta uvádí zdroje |
| T1b-23 ✅ | Co který druh žere: `species_diet` po skupinách potravy (základ, občas, výjimečně, nikdy), skupina u krmného druhu, formulář krmení podle druhu, editor jídelníčku, `seed_dismissal` pro odebrané dodané řádky | T05, T1b-21 | Želvě se nenabídne myš a podvržený zápis se odmítne; salát nemá počet ani stav kořisti; hmyz jde poprášit a počítat do 200; odebraný dodaný druh nebo řádek jídelníčku se po restartu nevrátí |
| T1b-24 ✅ | Podestýlky: katalog podkladů (`substrate`) s hodnocením pro všechny druhy, hodnocení podle druhu (`species_substrate`), podklad u dílu údržby (`maintenance_item.substrate_id`) | T1b-22 | Karta druhu ukazuje hodnocené podklady s důvodem a neohodnocený podklad nevydává za nevhodný; díl údržby nabídne podklady od doporučených po nevhodné pro obyvatele místa; nevhodný podklad na místě svítí s důvodem; cedrové a borové hobliny jsou nevhodné pro všechny druhy |
| T1b-25 ✅ | Oprava jídelníčku a příručky želvy zelenavé: bez řebříčku mezi základními bylinami (The Tortoise Table: nekrmit, druhý zdroj chybí), důvody omezení zeleniny přiřazené správně (špenát a mangold šťavelany, brukvovitá goitrogeny) | T1b-23 | Nezměněný dodaný řádek převezme opravu při startu, upravený chovatelem zůstane |
| T1b-26 ✅ | Katalog rostlin (`plant`, 81 dodaných: 54 krmných, 27 jedovatých) s hodnocením podle druhu (`species_plant`: volně / s mírou / střídmě / nikdy), panel na kartě druhu, karta rostliny se zdroji, přehled jedovatých rostlin pro výběh, našeptávání rostlin ve formuláři krmení | T1b-23 | Každý verdikt ze dvou nezávislých zdrojů, jinak chybí; rostlina, kterou druh nemá dostat, se mu v krmení nenabídne; jedovatá rostlina má důvod a je „nikdy“ pro všechny; druh bez hodnocení dostane všechno, co není jedovaté |
| T1b-27 ✅ | Fotky druhů: jedna fotka na každý z 21 dodaných druhů z Wikimedia Commons, jen CC0 / public domain / CC BY / CC BY-SA, ověřená proti Commons API, zmenšená na 800 px WebP bez metadat (`static/species`, `species.photo`, `static/species/ATTRIBUTION.md`); v katalogu náhled s autorem, na kartě druhu fotka s autorem, licencí a zdrojem, zvíře bez vlastní fotky ukáže fotku druhu označenou jako ilustrační | T1b-22 | Každá fotka má ověřitelnou licenci a autora, a kde autor chce vlastní řádek kreditu, dostane přesně ten; bez fotky se karta zobrazí jako dřív |
| T1b-28 ✅ | Fotky rostlin a ovoce u želv Testudo: 81 fotek z Wikimedia Commons (jen volné licence, ověřené proti Commons API, 640 px WebP bez metadat, `static/plants`, `plant.photo`), krmné rostliny tak, jak se trhají nebo kupují, jedovaté tak, jak rostou; u želvy zelenavé a žlutohnědé ovoce „nikdy“ v jídelníčku, u rostlin i v příručce (20 zdrojů, přísnější strana 2:2 rozporu), bez nedoložených tvrzení o pyramidování a ledvinách | T1b-26, T1b-27 | Každá fotka má ověřitelnou licenci a autora; jídelníček, rostliny i příručka Testudo říkají o ovoci totéž a uvádějí, že se zdroje rozcházejí |
| T1b-29 ✅ | Hadi a živá kořist: rešerše živá × usmrcená × rozmražená kořist, text v katalogu podle ní; rychlý zápis předvyplní způsob podání podle posledního krmení zvířete. Výsledek: pět zdrojů (ReptiFiles, RSPCA, LafeberVet, Chicago Exotics, PetMD) shodně doporučuje usmrcenou nebo rozmraženou kořist, protože živý hlodavec může hada poranit; rozpor mezi zdroji není, katalog proto uvádí „usmrcené či rozmražené“. Českou legislativu ověřit nešlo (weby se sbírkou zákonů jsou pro nás nedostupné), v katalogu o ní nic netvrdíme | T1b-23 | Každé tvrzení o kořisti ze dvou zdrojů; chovatel, který krmí živými, nemusí pokaždé přepínat; zvíře bez záznamu nedostane žádný předpoklad |
| T19 ✅ | Propojení krmení se zásobou: výběr krmiva a zdroje v rychlém zápisu, odečet v jedné transakci s událostí, „vrátit do zásoby“ u odmítnuté živé kořisti, zásoby a nesoulad na přehledu | T05, T09, T18, T1b-23 | Selhání zápisu pohybu vrátí i událost (rollback testem); záporná zásoba se zobrazí jako nesoulad s odkazem na inventuru; nízká zásoba podle `min_stock` je na přehledu |

## Fáze 2

| ID | Úkol | Závisí na | Akceptace |
|---|---|---|---|
| T11 ✅ | `genetics.py` + UI kalkulátoru (výběr samce a samice z evidence) | T04 | Všechny povinné testy ze SPEC §7 zelené; součet výsledků 100 % ± 0,01; varování wobble/super_wobble/`warning_i18n` se zobrazí |
| T12 ✅ | `ha_client.py`: stavy senzorů a přepínačů (teplota, vlhkost, světlo, UVB, topení) na boxech a přehledu, cache 60 s, timeout 5 s, pauza 60 s po chybě | T06 | Vypnutý HA API / chybná entita → „–“ a záznam v logu, stránka se načte do 1 s |
| T13 ✅ | Připomínky + notifikace přes `notify_service` s odkazem na ingress panel, včetně nízké zásoby krmiva a staré dávky cvrčků. Vypočtené připomínky (krmení, vážení, údržba, líhnutí, zásoba, cvrčci) se neukládají; vlastní připomínky v `reminder` (i bez zvířete a místa, migrace 0012); `sent_notice` hlídá, že každá věc odejde jednou; ranní souhrn v `notify_time`, vlastní ve svůj čas; obrazovka Připomínky se zkušební notifikací | T09, T12, T19 | Připomínka odejde jednou (`notified_at`), opakovaná se naplánuje podle `repeat_days`; prázdná `notify_service` → jen zobrazení v appce |
| T14 ✅ | Rodokmen na kartě zvířete (3 generace): rodiče, prarodiče, praprarodiče s kódem, jménem, morfem a odkazem; zvíře na více místech označené (liniová plemenitba nebo chybný zápis); odebraný předek zůstává bez odkazu; načtení po generacích, ne po zvířatech | T08 | Chybějící předek se zobrazí jako „neznámý“, žádná chyba |
| T20 ✅ | `ha_export.py`: publikace entit `sensor.herpkeeper_*` a `binary_sensor.herpkeeper_*` přes MQTT discovery s LWT, fallback REST `/api/states`, obnova každých 5 min | T09, T12, T19 | Entity se objeví pod zařízením „HerpKeeper“ s `unique_id`; po restartu HA jsou do 5 min zpět; bez brokeru běží fallback; zastavení add-onu → `unavailable` |
| T21 ✅ | Plán krmiva: týdenní potřeba podle zvířat proti zásobě a projekci vrhů mastomysů, pravidlo velikosti kořisti z váhy zvířete v nastavení (`prey_percent`); vrhy v plánu stárnou den po dni, výpadek je datum a počet chybějících krmení | T19 | Na testovacích datech sedí potřeba s ručním výpočtem; výpadek krmiva v horizontu 14 dní → připomínka |
| T22 ✅ | Průvodce stavbou umístění (`/housing/new`): skříň po patrech odspodu (patro s rackem se rozdělí deskami skříně na police a sloupce), samostatný rack s vanou z katalogu nebo vlastními rozměry a volbou kódování boxů (1A, A1, 1-1), samostatné terárium, inkubátor nebo karanténa s podlahou; nová místnost přímo v průvodci; živý výkres v měřítku a shrnutí; náhled je skutečné sestavení stejnými funkcemi jako import, vrácené rollbackem | T06 | Náhled nic neuloží; co se nevejde (patra vyšší než skříň, vana širší než sloupec nebo vyšší než police), se nakreslí, pojmenuje a nezaloží; kolize názvu nebo kódu boxu odmítne celý plán, nezůstane nic napůl; bez JavaScriptu funguje tlačítkem Překreslit |
| T24 ✅ | Oprava: identifikátory a čísla z adresy a formulářů se čtou jen z číslic 0–9 (`app/digits.py`); `str.isdigit` pouštěl horní indexy a jiné číslice, na kterých `int()` padal | T02 | Upravená adresa (`?species_id=²`) nikdy nevrátí 500 |
| T26 ✅ | Krmení po kolečku z přehledu: u každého zvířete v „Ke krmení“ tlačítka Nakrmeno a Odmítl, po zápisu návrat na přehled s posledním záznamem a „Vrátit zpět“ (v okně pro vrácení), nakrmené zvíře ze seznamu zmizí; z karty zvířete se dál vrací na kartu | T05, T09 | Celé kolečko bez opuštění přehledu; vrácení smaže záznam; jiný záznam nebo starý se jako poslední nenabídne |
| T27 ✅ | Štítky míst (`/labels/places`, i s `cabinet_id`/`rack_id`): QR kód `HK:<název místa>` pro každý box, terárium a inkubátor, v pořadí patro → police → sloupec; tlačítko v přehledu ustájení, u skříně a u racku; `/scan` po zvířeti zkusí místo (přesně, pak bez ohledu na velikost písmen) a otevře jeho kartu | T06, T22 | Štítky skříně obsahují i boxy racku v ní; kód zvířete má přednost; neznámý kód ukáže nápovědu i pro místa |

## Fáze 3

| ID | Úkol | Závisí na | Akceptace |
|---|---|---|---|
| T15 ✅ | Prodej: stavy, záloha, kanál, anonymizace kupce, certifikát původu a genetiky v PDF, text inzerátu v jazyce UI. Panel Prodej na kartě zvířete: nabídnout (cena, kanál) → rezervovat (kupující, kontakt, záloha) → prodat (cena, den; zvíře opustí místo se zápisem přesunu „prodej“) → zapomenout kupujícího; stažení z prodeje vrátí zvíře jako holdback. Volba `breeder_name` pro certifikát | T04, T11 | PDF s diakritikou (DejaVuSans); text inzerátu obsahuje morf, pohlaví, datum líhnutí, cenu v nastavené měně, stav krmení |
| T16 ✅ | Náklady + sezónní přehled výnos vs. náklady, včetně krmiva z nákupních dávek. Obrazovka Hospodaření (`/costs`): sezóna červenec–červen (2026/27) s přepínáním, příjmy z uzavřených prodejů ke dni prodeje, výdaje podle kategorie, krmivo z nákupních pohybů s cenou (počet × cena za kus), zápis a odebrání výdaje | T15, T18 | Součty sedí s daty v DB, filtr podle sezóny |
| T17 ✅ | Export CSV/JSON všech tabulek (ZIP) s manifestem (formát, verze appky, revize schématu, počty řádků); hodnoty přesně tak, jak je drží databáze; obrazovka Vaše data (`/data`) se stažením exportu a návratem exportu do prázdné instalace (nahradí všechny tabulky v jedné transakci, cizí klíče kontrolované až na konci, pak `foreign_key_check`) | T03 | Export je kompletní a znovu importovatelný do čisté DB testem (řádek po řádku stejné tabulky); instalace s vlastními záznamy, export jiného schématu nebo s nenavazujícími vazbami se odmítne a nic se nezmění |

## Až nakonec: vzhled a ovládání

Nejdřív funkce, aby appka chovatelům dávala co nejvíc; vzhled a ovládání se přepracují až po nich, najednou a podle schváleného návrhu.

| ID | Úkol | Závisí na | Akceptace |
|---|---|---|---|
| T23 ✅ | Katalog druhů a rostlin jako karty s fotkou (součást T30 nezávislá na volbě varianty): filtr podle skupiny, „jen co chovám“ (živá, neprodaná, neuhynulá zvířata), hledání podle názvu, latinského názvu i kódu bez ohledu na diakritiku; na kartě počet chovaných, skupina, zkušenost, CITES/příloha EU, kredit fotky s odkazem; jedovaté rostliny s varováním; filtry jsou odkazy a formulář, fungují bez skriptu | T1b-27, T1b-28 | Filtry se dají kombinovat a záložkovat; neznámá skupina ukáže vše; na 390 px dvě karty vedle sebe bez přetečení |
| T30.1 ✅ | Kostra navigace (součást T30 nezávislá na volbě varianty): boční menu ve třech skupinách (≥ 72 rem se slovy, užší jako sloupec ikon), na mobilu (< 48 rem) spodní lišta Přehled · Zvířata · + · Krmivo · Další; označení aktuální části podle šablony cesty routy (`app/navigation.py`); pole nahoře `/find` (kód → zvíře, název → místo, jedna shoda jména → zvíře, jinak seznam se `search`); stránky `/menu` (Další) a `/new` (Nový zápis); odkaz pro přeskočení na obsah; ikony jako makro | T27 | Na každé stránce obě nabídky a právě jedna položka označená; všechny dlaždice Další a Nový zápis vedou na stránku, která se otevře; tisk bez menu; bez vodorovného posunu na 390/800/1000 px |
| T30.2 ✅ | Přibalená písma (součást T30 nezávislá na volbě varianty): IBM Plex Sans (400, 400 kurzíva, 500, 600, 700), IBM Plex Mono (400, 500, 600) a Space Grotesk (600, 700) jako WOFF2 z Fontsource 5.3.0 v `app/static/fonts`, každý řez latin + latin-ext s `unicode-range`, licence OFL 1.1 a README u souborů | T30.1 | Každé písmo ze stylu je přibalené a každé přibalené ve stylu; žádná adresa na internet; ke každé latince i rozšířená; soubor < 64 KiB a opravdu WOFF2; servírováno jako `font/woff2` |
| T30.3 ✅ | Karta druhu jako chovatelský list (součást T30 nezávislá na volbě varianty): fotka vedle dlaždic s údaji zvířete, CITES/příloha EU v záhlaví, řada odkazů na části stránky (na mobilu posuvná), chovatelský list ve dvou sloupcích, tabulky po dvou (dlouhé přes celou šířku); `confirm` přes `tojson` | T30.2 | Každý odkaz vede na existující část; list před tabulkami; druh bez fotky bez prázdného místa; bez vodorovného posunu na 390 px |
| T30.4 ✅ | Karta zvířete (součást T30 nezávislá na volbě varianty): portrét (nejnovější fotka, jinak ilustrační foto druhu), jméno, morf, druh; dlaždice `app/glance.py` – naposledy krmeno, další krmení stejně jako přehled (odmítnutí se nepočítá, zpoždění zvýrazněné), váha se změnou, poslední svlek, umístění s Přesunout; rychlý zápis hned pod nimi; políčka rychlého zápisu přes celou šířku; všechny `confirm` přes `tojson` | T30.3, T26 | Nikdy nekrmené zvíře nemá den krmení; prodané žádné; zpožděné má záporný počet dní a zvýraznění; změna váhy proti předchozímu vážení; rychlý zápis před genetikou |
| T30.5 ✅ | Seznam zvířat bez druhého políčka pro kód (čte ho pole nahoře, `/find`), Štítky v záhlaví seznamu, texty archů štítků odkazují na horní pole; katalogy bez zastaralých záznamů (`--ignore-obsolete`) | T30.1 | Na seznamu jediný formulář `/find`, žádný `/scan`; odkaz na arch štítků zůstává |
| T30.6 ✅ | Opravy z nezávislé revize T27–T30.5: poslední krmení bez limitu 20 záznamů; dny krmení v nastaveném pásmu (`i18n.local_day`/`local_today`, přehled, připomínky, karta); `/find` – jméno zvířete má přednost před stejným názvem místa, `HK:` otevře místo; štítky míst seskupené po skříních a rackách; tlačítko + neoříznuté; přesnost data líhnutí a licence ilustrační fotky v záhlaví karty; `aria-current` page vs true; plynulejší čeština | T30.5 | Regresní test pro každý nález revize |
| T30.7 ✅ | Zásoba krmiva jako karty s pruhy (součást T30 nezávislá na volbě varianty): pruh na velikost, společné měřítko druhu (`SpeciesStock.scale`: největší zásoba nebo 1,5× nejvyšší hranice), značka hranice, barva pod hranicí / pod nulou, hranice ve skládacím „Změnit, kdy upozornit“ | T30.6, T18 | Plný pruh u největší zásoby; značka nikdy na samém konci; záporná zásoba = prázdný pruh; formuláře hranic zůstávají funkční |
| T30.8 ✅ | Karta rostliny ve stejném rozvržení jako karta druhu (fotka vedle názvu a údajů) | T30.3 | Fotka, název i „O rostlině“ v jednom bloku nahoře |
| T30 | Přepracování vzhledu a ovládání: audit obrazovek, klikací návrh ve dvou variantách ke schválení, design systém (barvy, typografie, rozestupy, komponenty, světlý i tmavý motiv), přestavba obrazovek po částech | T17 | Návrh schválený uživatelem; každá část vlastní PR se screenshoty před a po na 1280 a 390 px |

## Ruční kroky mimo vývoj

- NAS + HA síťová úložiště podle SPEC §12 (před T07 a T10).
- Přidat repozitář do HA až po T01 (dřív chybí Dockerfile a instalace selže), během soukromé fáze podle SPEC §14.
- Jméno `notify_service` z HA (*Developer tools → Actions → notify.*) do voleb add-onu (před T13).
- Add-on Mosquitto broker v HA, pokud ještě není (před T20).
- Bezpečnostní opatření pro topení a alarmy podle SPEC §13 (nezávisle na appce, ideálně hned).

## Fáze P – zveřejnění (až MVP spolehlivě běží)

| ID | Úkol | Akceptace |
|---|---|---|
| P1 | Audit před zveřejněním: `gitleaks` nad celou historií, kontrola issues/PR, README a DOCS aktuální | Žádný nález; instalační návod odpovídá skutečnosti |
| P2 | Přepnutí na veřejný + ochrana `main`, secret scanning, Dependabot | Nastavení aktivní, PR bez zeleného CI nejde sloučit |
| P3 | První veřejná release: tag, image v GHCR veřejný, `image` zapnutý v `config.yaml` | Čistá instalace v HA z veřejné URL stáhne hotový image |
| P4 | Přepnutí vlastní instalace HA na veřejnou URL, zneplatnění tokenu | Add-on se aktualizuje z veřejného repa, token neexistuje |
