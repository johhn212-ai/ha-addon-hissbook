# HissBook – specifikace (v1)

Evidence chovu plazů (krajty královské, agamy vousaté, želvy) a krmných chovů (mastomys, šváb dubia, sklad cvrčků) jako **Home Assistant add-on**.
Veřejný projekt se zveřejněným zdrojovým kódem (FSL-1.1-ALv2, katalog Apache-2.0), repozitář `johhn212-ai/ha-addon-herpkeeper`. UI vícejazyčné (cs, en), identifikátory a zdrojové texty v kódu anglicky.

## 1. Rozhodnutí o architektuře

| Oblast | Rozhodnutí | Důvod |
|---|---|---|
| Běh | HA add-on na x86 stroji s Home Assistant OS, `amd64` | Levné NAS (Synology j-řada) nemají výkon na kontejnery; HAOS neumí vlastní Docker mimo add-ony |
| Úložiště | Fotky, doklady a zálohy na NAS připojeném v HA jako *Network storage* | Data na úložišti, appka mimo NAS |
| Přístup | Výhradně HA Ingress (panel „HissBook“ v postranním menu, i v HA Companion appce) | Autentizace dělá HA, žádný otevřený port |
| Hranice s HA | HA měří, řídí a alarmuje prostředí všech boxů včetně krmných chovů (teplota, vlhkost, světla, UVB, topení, inkubátor). Appka eviduje zvířata a krmivo, entity HA jen čte a zobrazuje, připomínky posílá přes `notify` | Žádná duplicita automatizací |
| Jedno místo | HA je jediný vstup: panel add-onu + entity `sensor.herpkeeper_*` publikované appkou (zásoby krmiva, krmení dnes, inkubace, záloha) | Vše v jednom UI, data a vývoj appky oddělené od konfigurace HA |
| Stack | Python 3.12, FastAPI, SQLAlchemy 2, Alembic, SQLite (WAL), Jinja2 + HTMX, Babel, bez frontend buildu | Jeden kontejner, malá paměť, záloha = jeden soubor |
| Workers | Uvicorn `--workers 1` | SQLite + in-process scheduler, žádné duplicitní úlohy |
| Veřejnost | Žádná tajemství ani osobní data v repu; testovací data syntetická; měna, jazyk a časové pásmo konfigurovatelné | Použitelné pro kohokoli, nejen pro jeden chov |

## 2. Struktura repozitáře

```
ha-addon-herpkeeper/
├── repository.yaml
├── README.md / README.cs.md
├── LICENSE.md                   # FSL-1.1-ALv2 (katalog: hissbook/catalogue/LICENSE, Apache-2.0)
├── CONTRIBUTING.md / SECURITY.md
├── docs/                        # SPEC.md, TASKS.md
├── hissbook/                  # add-on
│   ├── config.yaml
│   ├── DOCS.md / CHANGELOG.md
│   ├── translations/            # en.yaml, cs.yaml (popisky voleb add-onu)
│   ├── Dockerfile
│   ├── pyproject.toml           # uv, zamčené verze (uv.lock)
│   ├── babel.cfg                # mapování pro pybabel extract
│   ├── app/
│   │   ├── main.py              # FastAPI app, lifespan (migrace, scheduler)
│   │   ├── settings.py          # pydantic-settings: /data/options.json + env
│   │   ├── i18n.py              # Babel, výběr jazyka, formátování dat/čísel/měny
│   ├── logging_setup.py     # strukturované logování s kontextem požadavku
│   ├── templating.py        # Jinja2 prostředí, i18n, prefix ingressu
│   ├── errors.py            # globální chybové handlery
│   │   ├── locales/             # messages.pot, cs/ a en/ .po (+ .mo při buildu)
│   │   ├── db.py                # engine, pragmas, session
│   │   ├── models.py
│   │   ├── migrations/          # Alembic
│   │   ├── catalogue_source.py  # kde je katalog, jeho manifest a verze
│   │   ├── catalogue_bundle.py  # balíček katalogu pro jiné aplikace (zip: catalogue.json + obrázky)
│   │   ├── ingress.py           # root_path, IP allowlist, uživatel z hlaviček
│   │   ├── ha_client.py         # Supervisor/Core API, čtení entit
│   │   ├── ha_export.py         # publikace entit (MQTT discovery / REST)
│   │   ├── feeders.py           # krmné chovy: kolonie, vrhy, zásoby, pohyby
│   │   ├── genetics.py          # výpočetní jádro (fáze 2)
│   │   ├── media.py             # fotky a doklady
│   │   ├── backup.py
│   │   ├── scheduler.py
│   │   ├── routers/             # animals, events, enclosures, breeding, feeders, genetics, sales, settings
│   │   ├── templates/
│   │   └── static/              # htmx, html5-qrcode (vendorováno, žádné CDN)
│   ├── catalogue/               # katalog jako samostatný verzovaný celek (§5a)
│   │   ├── catalogue.yaml       # manifest: verze (SemVer), formát, licence, jazyky, datové soubory
│   │   ├── data/                # YAML: druhy, geny, klima, jídelníčky, substráty, rostliny, doplňky…
│   │   ├── assets/              # fotky a kresby (species, plants, feeders, substrates, supplements)
│   │   └── README.md / CHANGELOG.md
│   └── tests/
├── docker-compose.dev.yml
└── .github/workflows/build.yml  # při tagu v*: image amd64 → GHCR, release s balíčkem katalogu
```

## 3. Add-on konfigurace (`hissbook/config.yaml`)

Platná verze je v repozitáři. Klíčové body:
- `ingress: true`, `ingress_port: 8099`, `panel_icon: mdi:snake`, `panel_admin: false` (panel vidí všichni uživatelé HA, nejen správci – rodinný chov), `arch: [amd64]`, `init: false`
- `homeassistant_api: true`, `hassio_api: true`, `services: [mqtt:want]`
- `map: [{type: share, read_only: false}]`
- `backup_pre: python -m app.backup --checkpoint`
- Volby: `language` (`auto`/`cs`/`en`), `theme` (`auto`/`light`/`dark`), `palette` (`terarium`/`velin`/`jarvis`), `density` (`comfortable`/`compact`) – výchozí vzhled, každý prohlížeč si může nastavit vlastní na stránce Vzhled (cookie `herpkeeper_look`), `timezone` (prázdné = z HA), `currency` (ISO 4217, výchozí `CZK`), `breeder_name` (chovatel na certifikátu původu, prázdné = žádný), `media_path`, `backup_path`, `backup_keep_days`, `notify_service`, `notify_time` (`HH:MM`, kdy odchází ranní souhrn), `weigh_every_days` (0 = bez připomínek vážení), `cricket_max_age_days`, `prey_percent` (pravidlo velikosti kořisti pro plán krmiva, výchozí 10 %), `ha_entities` (publikace entit do HA, výchozí zapnuto), `dashboard_path` (kam vede „Zpět na dashboard“, prázdné = výchozí dashboard přihlášeného uživatele)
- `image` zapnout až od první release z CI; do té doby HA sestavuje image lokálně z Dockerfile.

Dockerfile: `python:3.12-slim`, balíčky `fonts-dejavu-core`, instalace přes `uv sync --frozen --no-dev`, kompilace `.mo` při buildu. Spuštění:
`uvicorn app.main:app --host 0.0.0.0 --port 8099 --workers 1`
Bez `--proxy-headers`: Supervisor posílá v `X-Forwarded-For` adresu prohlížeče, takže by se jí přepsala peer adresa, na které stojí allowlist v §4.

## 4. Ingress, bezpečnost, jazyky

- Middleware nastaví `request.scope["root_path"]` z hlavičky `X-Ingress-Path`. Všechny odkazy přes `url_for`, včetně HTMX (`hx-get`, `hx-post`).
- IP allowlist: požadavky mimo `172.30.32.2` → 403; navíc je povolen loopback kontejneru, ze kterého běží `HEALTHCHECK`. Kontroluje se skutečná peer adresa, nikoli hlavička. Výjimka jen při `HERPKEEPER_DEV_MODE=1`.
- Uživatel pro audit z `X-Remote-User-Display-Name` (fallback `X-Remote-User-Name`, jinak „unknown“ přeložené).
- Přístup: panel otevře každý uživatel HA a může v něm všechno. Proto se u událostí a pohybů zásob zapisuje, kdo je zadal, a návrat exportu se přijme jen do instalace bez vlastních záznamů, takže žádný uživatel nepřepíše evidenci.
- Změnové operace jen `POST`/`DELETE` s CSRF tokenem (double-submit, cookie `SameSite=Strict`).
- Upload: max 15 MB, whitelist MIME (`image/jpeg`, `image/png`, `image/webp`, `image/heic`, `application/pdf`), název souboru se generuje (UUID), originál jen v DB.
- Údaje kupců: jen jméno a kontakt, akce „anonymizovat“ po uzavření prodeje.
- **i18n:** zdrojové texty anglicky v `gettext`/`_()` (Jinja2 extension `i18n`), katalogy Babel `cs`, `en`. Jazyk: volba `language`, při `auto` hlavička `Accept-Language`, fallback `en`. Data, čísla a měna přes Babel podle jazyka. Přeložitelná data v DB (názvy druhů, genů, krmiv, varování) jako JSON `{"en": …, "cs": …}`, fallback `en`.
- CI kontrola: `pybabel extract` bez rozdílu proti `messages.pot` a žádné nepřeložené řetězce v `cs`.

## 5. Datový model

Časy v UTC, zobrazení v časovém pásmu (volba nebo HA). Peněžní částky jako `Decimal` v měně z volby `currency`. Tabulky s `created_at`, `updated_at`; `animal` navíc `version` (optimistický zámek) a `deleted_at` (soft delete). Všechny tabulky kromě místních nesou `sync_id`, katalogové navíc `catalog_key` (oddíl Příprava na synchronizaci níže).

| Tabulka | Klíčové sloupce |
|---|---|
| `species` | `code`, `name_i18n`, `latin`, `uid_prefix` (výchozí PR, PV, SP), `group` (`snake`/`lizard`/`tortoise`/`turtle`/`amphibian`/`invertebrate`/`mammal`/`other`; `mammal` = drobní savci chovaní v kleci nebo v nádrži, ne psi, kočky ani ptáci), výchozí intervaly krmení mládě/adult (dny), inkubace °C a dny min/max; volitelný profil (délka a hmotnost dospělce, dožití, aktivita, UVB a UVI v desetinách, `sheds`, zimování, náročnost, CITES, příloha EU, `legal_i18n`), příručka `care_i18n` po oddílech, `sources`, `notes`. Bez CHECK (přestavba tabulky, na kterou ukazuje pět dalších); min ≤ max hlídá formulář a seed.; `photo` (JSON: `file` v `static/species`, `author`, `license`, `license_url`, `source`, případně `credit_line`) - dodaná fotka druhu, seed ji drží i u druhu, který chovatel upravil, protože ji chovatel needituje |
| `species_diet` | `species_id`, `food_group` (`rodent`/`bird`/`insect_soft`/`insect_hard`/`aquatic`/`egg`/`greens`/`vegetable`/`fruit`/`flower`/`hay`/`seed`/`pellet`), `role` (`staple`/`occasional`/`treat`/`never`), `note_i18n`; unikátní (`species_id`, `food_group`). Sepsaný jídelníček je uzavřený seznam: formulář krmení nabízí jen skupiny s řádkem kromě `never`, druh bez řádků dostane všechno. |
| `seed_dismissal` | `kind` (tabulka: `species`/`feeder_species`/`species_diet`/`substrate`/`species_substrate`/`plant`/`species_plant`/`species_supplement`/`substrate_mix`/`species_bedding`/`supplement_product`), `key` (`catalog_key` odebraného řádku, např. `python_regius.rodent`; do 0.0.72 s dvojtečkou, migrace 0018 ji převedla); dodaný řádek, který chovatel odebral, a seed ho proto nevrací. Řádek bez klíče (vlastní) žádné odebrání nezanechá. |
| `substrate` | `code` (unikátní), `name_i18n`, `default_rating` (`recommended`/`usable`/`never`, volitelné), `note_i18n`, `picture` (kresba v `static/substrates`; seed ji drží i u upraveného dodaného podkladu), `source`, `customised`. Hodnocení pro všechny druhy mají jen podklady špatné bez ohledu na druh (cedr, borovice). Podklad použitý u dílu údržby se nedá smazat. |
| `substrate_component` | `code` (unikátní), `name_i18n`, `picture` (kresba v `static/substrates`), `source`, `customised`. Z čeho se míchají směsi (zemina, praný písek, jíl, kokos, kapradinové vlákno, orchidejová kůra, rašeliník, rašelina, uhlí, trouchnivé dřevo, listí); není to substrát, který druhy hodnotí. |
| `substrate_mix` | `code` (unikátní), `name_i18n`, `depth_min_cm`, `depth_max_cm`, `prepare_i18n`, `drainage_i18n`, `suits_i18n`, `avoid_i18n`, `sources`, `source`, `customised`. Recept na dno; dodaný recept stojí na ≥ 2 zdrojích. Směs, kterou má některý druh ve vrstvě, se nedá smazat. |
| `substrate_mix_part` | `mix_id`, `component_id`, `share_min_pct`, `share_max_pct`, `position`; unikátní (`mix_id`, `component_id`). Podíl z objemu jako rozpětí ze zdrojů; nejnižší podíly dohromady ≤ 100 ≤ nejvyšší. Kalkulačka začíná ve středu rozpětí přepočteném na sto (největší zbytek). |
| `species_bedding` | `species_id` (unikátní), `mix_id` (volitelné), `depth_min_cm`, `depth_max_cm`, `note_i18n`, `sources`, `source`, `customised`. Vrstva substrátu druhu jako celek; řádek jen tam, kde zdroje něco říkají (směs, výška nebo poznámka). |
| `supplement_product` | `code` (unikátní), `name_i18n`, `topic` (téma doporučení `species_supplement`, volitelné), `about_i18n`, `for_whom_i18n`, `how_i18n`, `storage_i18n`, `label_i18n`, `cautions_i18n` (`{"cs": [...], "en": [...]}`), `groups` (skupiny druhů, u kterých ji karta druhu nabízí; prázdný seznam = zdroje ji k běžnému používání nedoporučují), `picture` (kresba v `static/supplements`), `sources`, `source`, `customised`. Karta doplňku, jak se kupuje; dodaná stojí na ≥ 2 zdrojích. |
| `species_substrate` | `species_id`, `substrate_id`, `rating` (`recommended`/`usable`/`never`), `note_i18n`, `source`, `customised`; unikátní (`species_id`, `substrate_id`). Přebíjí hodnocení podkladu pro všechny druhy. Podklad bez hodnocení není nevhodný, jen neohodnocený. |
| `plant` | `code` (unikátní), `latin`, `name_i18n`, `food_group` (`greens`/`vegetable`/`fruit`/`flower`/`hay`), `parts_i18n`, `toxic`, `note_i18n`, `sources` (název + odkaz), `photo` (jako u `species`, obrázek v `static/plants`), `source`, `customised`. `toxic` = škodí všemu, co ji sní (seznam pro kontrolu výběhu), na rozdíl od rostliny, která je jen špatnou potravou pro některý druh. |
| `species_plant` | `species_id`, `plant_id`, `verdict` (`freely`/`moderation`/`sparingly`/`never`), `note_i18n`, `source`, `customised`; unikátní (`species_id`, `plant_id`). Škála říká, jak moc lze věřit rostlině; jak velký díl stravy tvoří její skupina, říká jídelníček. Formulář krmení našeptává jen rostliny s hodnocením kromě `never` ve skupinách, které jídelníček nabízí; druh bez jakéhokoli hodnocení dostane všechny nejedovaté. |
| `gene_complex` | `species_id`, `name`, `locus` (gen genomu podle studie: `TYR`, `EDNRB2`, `TYRP1`; volitelné), `pair_name` (jméno libovolných dvou alel komplexu, např. BEL; volitelné), `pair_includes_super` (platí i pro dvě kopie jednoho genu), `note_i18n`, `sources`, `source`, `customised`; unikátní (`species_id`, `name`). Alelický komplex: jeden lokus, zvíře nese nejvýš dvě jeho alely. |
| `gene` | `species_id`, `name` (seed ho drží podle katalogu, gen se hledá podle klíče), `abbrev`, `inheritance` (`recessive`/`incdom`/`dom`), `complex_id` (→ `gene_complex`; null = samostatný lokus), `line_group` (volitelné; jméno z chovatelské hantýrky, které pod sebe sdružuje geny a linie, např. `desert_ghost`, `axanthic`), `produced_by`, `produced_year` (kdo a kdy gen poprvé vyprodukoval), `sources` (jeden zdroj = jeden hlas, gen se dodává i tak), `deprecated` (stažený gen: zůstává kvůli zvířatům, výběr ho nenabízí), `dispute_i18n` + `dispute_sources` (kde je sporná genetika samotného genu, např. Desert Ghost: DGa + DGb × DgC; prázdné = nesporná) |
| `gene_alias` | `species_id`, `gene_id`, `line_id` (volitelné: linie, kterou alias myslí, Bell Line DG), `name`, `folded` (jméno bez diakritiky, velikosti písmen a interpunkce, `app.catalogue_keys.fold`), `sources` (prázdné = zdroje genu), `deprecated`, `source`, `customised`; částečný unikátní index (`species_id`, `folded`) WHERE `deprecated = 0`. Jiné jméno, pod kterým se gen prodává (Black Axanthic = Axanthic (TSK)). Katalog odmítne alias, který by ukazoval na dva geny nebo je jménem či zkratkou genu. |
| `combo_warning` | `species_id`, `kind` (`lethal`/`defect`/`wobble`/`fertility`/`note`), `gene_a_id` + `zygosity_a`, volitelně `gene_b_id` + `zygosity_b` (`single`/`super`/`visual`/`any`; CHECK: obojí, nebo nic), `sex` (`M`/`F`, jen když se týká jednoho pohlaví), `text_i18n`, `confidence` (`high`/`medium`/`low`), `sources`, `source`, `customised`. Co se hlásí u genotypu (Super Spider, Spider × Champagne, samice Desert). Nic neodebírá, jen označuje. |
| `gene_line` | `gene_id`, `name`, `note_i18n`, `sources`, `source`, `customised`; unikátní (`gene_id`, `name`). Linie existuje jen u genu, pod jehož jménem se prodává víc kmenů (Desert Ghost: Bell, Enhancer, NERD…). Axanthic má VPI, TSK, MJ a Jolliff jako samostatné geny, ne linie. |
| `gene_line_compatible` | `line_a_id` < `line_b_id` (CHECK), `confidence` (`high`/`medium`/`low`), `sources`, `source`, `customised`; unikátní dvojice. Dvojice linií, o které zdroje říkají, že jsou jeden lokus. Dvojice, která tu není, je „neznámo, že jsou slučitelné“, tedy neslučitelná. Důkaz patří dvojici, ne linii. |
| `named_combo` | `gene_a_id`, `gene_b_id` (menší id první), `name`, `sources` (např. Lesser+Mojave → BEL, YB+YB → Ivory, YB+Gravel → Highway, Albino+Candy → Candino). Pojmenovaná dvojice přebíjí `pair_name` komplexu. |
| `animal` | `uid` (unikátní, `PR-0001`), `species_id`, `name`, `sex` (`M`/`F`/`U`), `hatch_date`, `hatch_precision` (`day`/`month`/`year`/`unknown`), `origin` (`own`/`bought`), `breeder`, `purchase_price`, `sire_id`, `dam_id`, `clutch_id`, `status` (`breeding`/`holdback`/`juvenile`/`for_sale`/`reserved`/`sold`/`deceased`), `enclosure_id`, `notes` |
| `animal_gene` | `id`, unikátní (`animal_id`, `gene_id`), `zygosity` (`single`/`super`/`visual`/`het`/`poss_het`), `probability` (100, nebo 1–99 u `poss_het`), `line_id` (volitelné, linie genu), `line_verified` (ověřeno testem DNA nebo papíry od chovatele, jinak 0) |
| `room` | `name`, `note` |
| `cabinet` | `room_id`, `name`, `label`, vnější `width_mm`, `height_mm`, `depth_front_mm`, `panel_mm` (bočnice), `plinth_mm` (sokl), `location`, `notes` |
| `compartment` | `cabinet_id`, `level`, `column` (pořadí zleva), `kind` (`terrarium`/`rack`/`incubator`/`technical`/`storage`/`wardrobe`/`drawers`/`appliance`/`empty`), `label`, `x_mm`, `y_mm` (světlá výška dna nad podlahou), `width_mm`, `height_mm`, právě jedno z `rack_id` / `enclosure_id` nebo žádné |
| `rack` | `name`, `label`, `room_id`, `shelf_count`, `shelf_pitch_mm`, `shelf_thickness_mm`, `divider_mm`, `shelf_labelling` a `column_labelling` (`number`/`letter`/`custom`), `location`, `notes` |
| `rack_column` | `rack_id`, `index` (zleva), `width_mm`, `box_model`, `box_model_id`, `label` |
| `box_model` | `code`, `vendor`, `name`, `width_mm`, `depth_mm`, `height_mm` (katalog kupovaných boxů) |
| `enclosure` | `name`, `kind` (`rack_box`/`terrarium`/`incubator`/`quarantine`/`rodent_rack`/`roach_bin`/`cricket_bin`), volitelné `rack_id` + `shelf` + `column` (box v racku), `floor_width_mm`, `floor_depth_mm`, `notes`. Bez cizího klíče a bez CHECK: přidání kteréhokoli z nich znamená v SQLite přestavbu tabulky, na kterou ukazuje pět dalších. Jednoznačnost pozice v racku drží unikátní index. |
| `entity_binding` | právě jedno z `room_id` / `cabinet_id` / `compartment_id` / `circuit_id` / `rack_id` / `enclosure_id`, u racku volitelně `shelf` nebo `column` (ne obojí), `scope` (odvozený, drží ho CHECK), `role` (`temp_warm`/`temp_cool`/`temp_ambient`/`humidity`/`thermostat`/`heating`/`light`/`uvb`/`camera`/`other`), `entity_id`, `label` |
| `circuit` | `name`, `label`, `kind` (`heating`/`light`/`uvb`/`socket`/`fan`/`other`), právě jedno z `cabinet_id` / `rack_id` / `compartment_id`, `breaker`, `rated_w`, `bimetal_tenths_c`, `notes` |
| `climate_target` | `species_id` nebo `enclosure_id`, `role`, `season` (`all`/`active`/`cooling`/`incubation`), `day_min_tenths`, `day_max_tenths`, `night_min_tenths`, `night_max_tenths` |
| `housing_rule` | `species_id`, `stage`, `weight_from_g`, `weight_to_g`, `length_from_mm`, `length_to_mm`, minimální `floor_cm2`, `width_mm`, `height_mm` |
| `placement` | `animal_id`, `enclosure_id`, `moved_at`, `reason` (`new`/`grown`/`quarantine`/`breeding`/`treatment`/`sold`/`other`), `note` |
| `maintenance_item` | `enclosure_id` nebo `compartment_id`, `kind` (`substrate`/`lamp`/`uvb`/`filter`/`thermostat`/`other`), `substrate_id` (jen u `kind=substrate`, volitelné), `label`, `interval_days`, `installed_on`, `last_done_on`. Podklad, který má některý druh obyvatel místa hodnocený `never`, se na místě ukáže jako nevhodný i s důvodem; uložení se neodmítá. |
| `maintenance_log` | `maintenance_item_id`, `done_on`, `action` (`replaced`/`cleaned`/`checked`/`repaired`), `note` |
| `event` | `animal_id` nebo `enclosure_id` (CHECK: právě jedno), `type`, `ts`, `payload` JSON, `user`, `note` |
| `pairing` | `male_id`, `female_id`, `season` (`2026/27`), `status` (`planned`/`active`/`done`/`failed`) |
| `pairing_event` | `pairing_id`, `ts`, `type` (`intro`/`lock`/`separated`/`ovulation`/`prelay_shed`), `note` |
| `clutch` | `female_id`, `pairing_id`, `laid_date`, `eggs_total`, `eggs_fertile`, `eggs_slug`, `incubator_id`, `incubation_temp_c`, `hatch_from`, `hatch_to` (dopočet z druhu), `hatched_count` |
| `sale` | `animal_id` (unikátní), `asking_price`, `price`, `channel` (`marketplace`/`social`/`expo`/`direct`/`other`), `channel_note`, `buyer_name`, `buyer_contact`, `deposit`, `reserved_at`, `sold_at` |
| `document` | `animal_id`, `kind` (`photo`/`origin`/`invoice`/`other`), `path`, `original_name`, `mime`, `size` |
| `reminder` | nejvýš jedno z `animal_id` / `enclosure_id` (CHECK, migrace 0012; připomínka může být i o celé sbírce), `kind` (vlastní připomínky `custom`), `due_at`, `repeat_days`, `done_at`, `notified_at`, `note`. Jen to, co chovatel napíše sám; co vyplývá ze záznamů (krmení, vážení, údržba, líhnutí, zásoba, stáří cvrčků), se počítá a neukládá. Hotová opakovaná připomínka se posune o celé kroky od termínu. |
| `sent_notice` | `key` (unikátní, např. `feed:<zvíře>:<den termínu>`, `stock:<velikost>`), `sent_at`. Co už odešlo notifikací, aby neodešlo znovu; klíč stavu (nízká zásoba, stará dávka cvrčků) se po skončení stavu smaže, ostatní po 90 dnech. |
| `expense` | `date`, `category` (`food`/`energy`/`equipment`/`vet`/`animals`/`other`), `amount`, `note` |
| `feeder_species` | `code`, `kind` (`rodent`/`roach`/`cricket`), `name_i18n`, `latin` (volitelně), `food_group` (čím je krmivo pro zvíře, které ho žere; prázdné = nabídne se jen druhu bez jídelníčku). Samostatná tabulka, ne `species`: chovaný druh má povinný `uid_prefix`, oba intervaly krmení a inkubační okno, a mastomys nemá ani jedno. Ve společné tabulce by se čtyři hodnoty musely vymýšlet a každý výběr druhu v appce by musel krmivo filtrovat. `kind` říká, jak se zásoba počítá. |
| `feeder_item` | `species_id` (→ `feeder_species`), `size_code`, `name_i18n`, `sort_order` (pořadí na obrazovce; pinky, fuzzy, hopper, weaned, adult není abecedně a věk mají jen hlodavci), `age_from_days`, `age_to_days` (jen hlodavci; poslední velikost bez horní hranice), `unit_weight_g` (orientačně), `min_stock` (práh nízké zásoby, 0 = nikdy nevaruj) |
| `colony` | `kind` (`rodent_breeding`/`rodent_growout`/`roach`/`cricket_storage`), `species_id` (→ `feeder_species`, po vzniku kolonie se nemění), `enclosure_id`, `name`, `founded_at`, `active` |
| `litter` | `colony_id`, `born_date`, `count_born`, `note` (hlodavci; velikost se dopočítá z věku vrhu) |
| `stock_movement` | `colony_id`, `feeder_item_id`, `litter_id` (volitelně), `delta` (+/−), `reason` (`birth`/`purchase`/`harvest`/`feed`/`death`/`cull`/`census`/`transfer`/`return`), `ts`, `event_id` (vazba na krmení), `unit_price` (nákup), `supplier`, `user` |

Umístění je v celých milimetrech, protože výkres skříně je v milimetrech. Místnost drží skříně, skříň je rozdělená na přihrádky ve výškách, ve kterých ji truhlář rozřezal, a přihrádka drží buď terárium, nebo celý rack. Boxy racku se zakládají z mřížky (police × sloupce), každý dostane kód `R2-1A`. Rack se před přijetím změří proti přihrádce; o milimetr širší nebo vyšší se odmítne s chybným rozměrem.

Entita se přiřazuje na kterékoli patro: box, polici, sloupec, rack, přihrádku, skříň, okruh nebo místnost. Box čte to, co k němu doteče, od nejkonkrétnějšího: `enclosure → shelf → column → rack → compartment → cabinet → circuit → room`. Jedno čidlo na polici tak obsluhuje všechny boxy na té polici, takže topná zóna nepotřebuje vlastní tabulku.

Celé ustájení lze popsat jedním souborem YAML na sdíleném úložišti (volba `housing_file`, výchozí `/share/hissbook/housing.yaml`) a načíst; opakované načtení téhož souboru nezmění nic. Formát je popsaný v `hissbook/DOCS.md`.

**Zásoba se počítá dvěma způsoby, protože jsou dva druhy zásoby**, a `feeder_species.kind` říká, který platí. Dřívější formulace („zásoba = součet `delta`“ a zároveň „u hlodavců zbývá = `count_born` + pohyby vrhu“) neplatily obě: pohyb `birth` by každé zvíře započítal dvakrát a bez něj by první věta byla nepravdivá.

- **Hlodavci (`rodent`) se počítají po vrzích.** Zbývá = `count_born` + součet `delta` pohybů toho vrhu; **pohyb `birth` se nezapisuje**. Velikostní třída vrhu se určuje z jeho věku k dnešku, takže vrh přejde do další velikosti sám. Pohyb nese `feeder_item_id` velikosti, ve které zvířata v tu chvíli byla — kvůli historii a kvůli vazbě na krmení — ale do dnešní zásoby mluví vrh, ne pohyb.
- **Šváb (`roach`) a cvrčci (`cricket`) se počítají součtem `delta`** na velikost. Nic v těch boxech podle záznamů nepřechází do jiné velikosti; u dubií je zásoba odhad, který se opravuje inventurou.

Inventura (`census`) zapíše **rozdíl** proti vypočtené zásobě, a když se počet se záznamy shoduje, nezapíše nic: pohyb s nulovým `delta` je řádek historie, který neříká nic. Inventurou lze přepočítat celou velikost, nebo jeden konkrétní vrh (pohyb pak nese `litter_id`).

**Nákupní dávka není vlastní tabulka.** Dávka = pohyb `purchase` s datem a cenou. Kolik z ní ještě v boxu je, se dopočítává: nejstarší se zkrmují první, takže zbytek patří nejnovějším nákupům. Nákupy se procházejí od nejnovějšího a každý dostane svůj díl zbývající zásoby; dávka, na kterou už zbytek nedosáhne, je vyčerpaná. Nejstarší dávka, ve které něco zbývá, je ta, o které mluví varování na stáří. Při zkrmení cvrčka se tak nemusí zapisovat nic, což je jediný způsob, jak počet cvrčků zůstane pravdivý.

Typy událostí a validace `payload` (pydantic model pro každý typ):
`feed` {accepted, food_group?, feeder_item_id?, count? (celá kořist do 20, hmyz do 200), prey_state?: `live`/`prekilled`/`frozen_thawed`, dusted?: [`calcium`/`d3`/`multivit`], prey?, colony_id?, litter_id?}, `weight` {grams}, `length` {mm, measure: `total`/`scl`}, `shed` {complete}, `defecation` {}, `supplement` {kind: `calcium`/`d3`/`multivit`}, `health` {symptom, treatment}, `uvb_change` {} (enclosure), `note` {}.

Co krmení nese, rozhoduje jídelníček druhu (`app/diet.py`) dřív, než payload dojde k validaci: jedno klepnutí zapíše základ jídelníčku, velikost krmiva určí skupinu, skupina mimo jídelníček nebo `never` se odmítne (`reason=diet`), velikost jiné skupiny než zvolené taky (`reason=feeder`). Počet nesou jen kusové skupiny (celá kořist, hmyz, vejce), stav kořisti jen celá kořist, poprášení jen hmyz; salát se tedy neuloží jako „1×, rozmražené“. Odkud krmivo pochází (`colony_id`, `litter_id`), se z formuláře nikdy nebere.

Krmení zapíše odběr ze zásoby (`stock_movement`, reason `feed`, `event_id`) ve stejné transakci jako událost (`app/feeding.py`). Zdroj se ve formuláři volí jedním výběrem: **vrh** (hlodavci; velikost určí věk vrhu v den krmení a pohyb nese `litter_id` i `feeder_item_id` té velikosti), **velikost v konkrétním boxu** (šváb, cvrček) nebo **velikost odjinud** (koupené, mražené — neodepisuje se nic). Nabízí se jen aktivní kolonie, jen to, co v nich zbývá, a jen krmné druhy, které druh podle jídelníčku žere. Hlodavec se ze samotné velikosti neodepisuje nikdy. Nedostatek zásoby krmení neodmítne: záporná zásoba je nesoulad, který přehled ukáže s výzvou ke spočítání boxu. Odmítnutou **živou** kořist ze zásoby jde akcí „vrátit do zásoby“ jednou vrátit kladným pohybem s reason `return` a stejnými `colony_id`, `litter_id`, `feeder_item_id`, `event_id`. Zpětné vzetí nebo smazání krmení smaže i jeho pohyby. Přehled ukazuje zásobu chovaných krmných druhů, velikosti pod `min_stock` a záporné velikosti.

Seed (YAML, editovatelný, názvy v `en` + `cs`): 45 druhů (hadi, ještěři, želvy, obojživelníci, bezobratlí a drobní savci chovaní v kleci) s profilem, příručkou, cílovým klimatem, pásmy ustájení a jídelníčkem; každý údaj ověřený ve dvou nezávislých zdrojích, neověřený zůstává prázdný. Referenční data (druhy, geny, kombinace, pravidla ustájení, krmné druhy a velikosti, jídelníček, podklady a rostliny a jejich hodnocení) nesou `source` (`builtin`/`own`) a `customised`: seed doplní chybějící, nezměněné dodané řádky drží v souladu se souborem, vlastní a upravené nechá být a nevrátí, co chovatel odebral (`seed_dismissal`). Seed hledá dodané řádky podle `catalog_key`, ne podle jména ani podle pořadí v souborech. Kód dodaného druhu a krmného druhu se nedá změnit, protože je to jejich klíč. Vlastní řádek chovatele, který drží kód nebo místo, které nové vydání katalogu dodává, zůstane chovateli a dodaný řádek se přeskočí s varováním v logu, stejně jako u prefixu. Cílové klima seed jen doplňuje. Když nový dodaný druh chce prefix, který už má chovatelův vlastní druh, seed ho přeskočí a zapíše varování místo pádu startu.

Krmné druhy: mastomys *Mastomys natalensis* (pinky / fuzzy / hopper / weaned / adult, výchozí věkové hranice 0–6, 7–13, 14–21, 22–42, 43+ dní – upravit podle praxe), šváb *Blaptica dubia* (S / M / L / adult), cvrček (druh nastavitelný; small / medium / adult).

Geny krajty královské (katalog 3.0.0): 217 genů z Morphpedie (MorphMarket); dědičnost podle Morphpedie, druhý zdroj World of Ball Pythons, kde uvádí stejnou dědičnost. Vynechané: Normal, Paradox, Ringer, Ringer Mark, Hybrid, Volta (lokalita), RECO (vázaný na pohlaví), Dinker (neprokázaný), polygenní Brown Back, Fader, Genetic Black Back, Genetic Reduced; Black Axanthic (= Axanthic (TSK)), Enhancer (linie Desert Ghostu), High Intensity OD (linie Orange Dream). Powerball je stažený (`deprecated`, `replaced_by: python_regius.spotnose`): je to Super Spotnose.
- Komplexy: BEL (Lesser, Butter, Mojave, Russo, Phantom, Mystic, Mocha, Bamboo, Honey, Special, Het Daddy, Chino; `pair_name` BEL i pro supery), 8 Ball (Black Pastel, Cinnamon, Enchi, Het Red Axanthic, Huffman, Jolt, Razor), Super Stripe/EDNRB2 (Yellow Belly, Gravel, Asphalt, Spark, Specter), Spider (Spider, Champagne, Woma, Hidden Gene Woma, Sable, Spotnose, Black Head, Chocolate, Cypress, Wookie, Bongo, Saar, Shadow), Fire/BlkEL (Fire, Vanilla, Disco, Flame, Lemonback, Sulfur, Creed), Albino/TYR (Albino, Candy), Clown (Clown, Cryptic, Migraine), Mahogany (Mahogany, Cinder), Ultramel/TYRP1 (Ultramel, Monarch), Monsoon (Monsoon, Moray). Člen jen podle domněnky (Static, Confusion, Copper, Stranger, Patternless, Zip Belly) zůstává na vlastním lokusu; Scaleless Head a Microscale zvlášť, protože je chovatelé hlásí jako různé geny.
- Aliasy (`gene_alias`, katalog 3.1.0): jména z Morphpedie, Axanthic (NERD) a NERD Axanthic = Axanthic (VPI) (samotné NERD ne, to je i linie Desert Ghostu), Black Axanthic = Axanthic (TSK), Bell Line DG = Desert Ghost, linie Bell. Desert Ghost má spornou genetiku (`dispute`).
- Axanthic: VPI, TSK, MJ, Jolliff, GCR – každá linie samostatný lokus (`line_group: axanthic`).
- Hlášení u genotypů (`combo_warning`, 30): letální (Super Spider, Super Champagne, Spider × Champagne, Super HGW, Spider × Sable), vady (8 Ball a jeho supery, oči Super Lesser/Butter a Lesser/Butter Piebald, Caramel Albino, Scaleless, Black Belly), wobble (Spider, Champagne, Woma, HGW, Champagne × HGW, Super Sable, Super Spotnose), plodnost (samice Desert, samice Caramel Albino), poznámky.

### Příprava na synchronizaci

Druhá verze (web a mobil mimo HA) bude data synchronizovat. Tahle část zatím nic nesynchronizuje, jen zajišťuje, že každý řádek má identitu platnou i mimo jednu databázi. Celočíselná `id` a cizí klíče zůstávají lokální a beze změny.

Každá tabulka je v `app/sync_registry.py` zařazená do jedné ze tří kategorií:

| Kategorie | Identita | Tabulky |
|---|---|---|
| `CATALOG` | `catalog_key` (nullable, unikátní) + `sync_id` | druhy, komplexy, geny, linie a jejich dvojice, kombinace, hlášení u genotypů, pravidla ustájení, krmná zvířata a velikosti, cílové klima (cíle místa jsou chovatelovy, bez klíče), jídelníček, podklady, složky, směsi a jejich díly, vrstva, rostliny a hodnocení, doplňky a karty doplňků |
| `SYNCED` | `sync_id` | vše, co chovatel zapisuje: zvířata a jejich geny, události, umístění, páry, snůšky, prodeje, dokumenty, připomínky, výdaje, kolonie, vrhy, pohyby zásob, ustájení (místnosti, skříně, přihrádky, racky, sloupce, boxy, okruhy, modely boxů, šablony), údržba a `seed_dismissal` |
| `LOCAL_ONLY` | žádná navíc | `backup_run`, `sent_notice`, `entity_binding` (entity HA platí jen v jedné instalaci) |

- **`sync_id`**: UUID v4 jako text (36 znaků), `NOT NULL`, unikátní index. Výchozí hodnotu dává SQLAlchemy na sloupci, takže funguje pro ORM i Core `insert()`. Surové SQL bez `sync_id` NOT NULL odmítne. Nikdy se nemění, není v URL ani v UI. Záloha (kopie souboru), export i jeho návrat ho zachovají; obnova ani import nevyrábí nové hodnoty.
- **`catalog_key`**: klíč záznamu v souborech katalogu (pravidla v `hissbook/catalogue/README.md`, kód v `app/catalogue_keys.py`). Segment `[a-z0-9]+(_[a-z0-9]+)*` do 48 znaků, složený klíč spojuje segmenty tečkou, celkem do 96 znaků. Zdroj pravdy je YAML; sloupec ho jen zrcadlí. Klíč se po zveřejnění nemění, nepoužije znovu a neruší (stažený záznam dostane `deprecated: true`, případně `replaced_by`). Vlastní řádek chovatele v katalogové tabulce klíč nemá.
- **`sync_id` katalogového řádku** s klíčem je `uuid5(6f1c2a7e-4b8d-5e93-a1f0-3c7d9e2b5a14, "<tabulka>:<klíč>")`, takže je stejné v každé instalaci; vlastní řádek má náhodné.
- **Pravidlo: nová tabulka = zařadit do registru** ve stejném PR. Test selže, když v modelu přibude tabulka, která v registru chybí, nebo když sloupce neodpovídají kategorii.
- Mimo rozsah (TASKS, T48–T52): tombstony u všech synchronizovaných tabulek, změnový log a serverový kurzor, hybridní hodiny, zařízení původu, kolize lidských jmen (`animal.uid`, názvy míst), synchronizace souborů dokumentů a fotek.

## 5a. Katalog

Katalog (druhy, krmná zvířata, rostliny, substráty a směsi, doplňky, fotky a kresby) je samostatný celek v `hissbook/catalogue/` s vlastní verzí, aby ho mohly použít i další aplikace (web, mobil) bez add-onu. Leží uvnitř složky add-onu, protože Home Assistant staví add-on jen z ní.

- **Manifest** `catalogue.yaml`: `name`, `version` (SemVer nezávislý na add-onu: MAJOR = změna formátu, kterou starší čtenář nepřečte; MINOR = nové druhy, karty nebo pole; PATCH = opravy údajů), `format` (rozvržení souborů, teď 3: záznamy mají klíče a odkazují na sebe kódy, gen odkazuje na svůj komplex), `license` (Apache-2.0; fotky mají vlastní licence v `ATTRIBUTION.md`), `languages`, `data` (všechny datové soubory v pořadí, v jakém se čtou), `assets` (složky obrázků podle druhu).
- **Kontrola:** add-on odmítne neznámý formát, soubor uvedený v manifestu, který chybí, i soubor v `data/`, který v manifestu není (`app/catalogue_source.py`). Před zápisem zkontroluje i klíče: chybějící, neplatný nebo zdvojený klíč, odkaz na neexistující klíč a `replaced_by`, který nikam nevede; chyba jmenuje soubor a záznam. Seed se pak nespustí vůbec.
- **Klíče a pořadí:** seed páruje řádky podle `catalog_key`; na pořadí souborů ani záznamů nezáleží a přejmenování (např. genu) změní jen jméno řádku.
- **Obrázky** se servírují přímo ze složky katalogu na `/catalogue-assets/<druh>/<soubor>` (šablony přes `catalogue_asset()`).
- **Balíček pro jiné aplikace:** `python -m app.catalogue_bundle --out <složka>` vytvoří `herpkeeper-catalogue-<verze>.zip` s `catalogue.json` (manifest a všechna data jako JSON), původními YAML, obrázky, README a CHANGELOG. Zip je reprodukovatelný: stejný katalog dá bajtově stejný soubor. Bajty deflate proudu ale závisí i na zlib, takže to platí pro jedno prostředí: CI i `scripts/build-catalogue-bundle.sh` ho sestavují v základním image z `hissbook/Dockerfile` (Python i verze `uv` se berou odtamtud) a sestavení dvakrát musí dát shodné bajty. K releasu tagu `v*` se přikládá jako `herpkeeper-catalogue-<verze katalogu>.zip`, SHA-256 je v textu releasu. Každý záznam v `catalogue.json` nese vypočtený `key`. `--previous <předchozí balíček>` sestavení odmítne, když zmizel klíč, který předchozí vydání zveřejnilo, verze šla dolů, formát se změnil bez nové MAJOR, cokoli v balíčku (data, obrázky, README, CHANGELOG, zápis JSON) se změnilo pod stejnou verzí, nebo verze nemá oddíl v `catalogue/CHANGELOG.md` (`edition_problems`). Úloha `release` v `build.yml` stáhne balíček releasu s nejvyšší verzí pod tagem, který balíček má (`scripts/previous-catalogue-bundle.sh`), a sestavuje s ním; první release nemá s čím srovnávat.
- Verze katalogu je vidět na stránce Katalog a v Tvých datech a zapisuje se do logu seedu.

## 6. Funkce a obrazovky

**Fáze 1 – MVP (termín: konec listopadu 2026, před krytím)**
1. Přehled: dnes ke krmení, připomínky, aktivní páry, inkubace s odpočtem, stav poslední zálohy. Nahoře řada dlaždic (Nakrmeno s kroužkem dnešního kola, Měření, Údržba, Krmivo, V inkubaci, Záloha), pod ní Ke krmení a vedle co čeká. Počty u Připomínek a Údržby v menu odpovídají jejich stránkám (`app/badges.py`).
2. Zvířata: seznam s filtry (druh, stav, box, pohlaví), karta zvířete (foto, genetika jako čitelný název morfu, váhový graf jako server-side SVG, časová osa událostí).
3. Rychlý zápis (velká tlačítka pro mobil): nakrmeno / odmítl / svlek / váha / poznámka. Jedno klepnutí = jeden záznam, s vrácením do 10 s.
4. Umístění: přehled skříní kreslených ve společném měřítku, nárys skříně s přihrádkami a okruhy, rack jako mřížka, karta boxu s obyvatelem, entitami, cílovým rozsahem, údržbou a historií. Kresba je v milimetrech skříně (`viewBox` = vnější rozměr), barvy jen ve stylopisu.
5. Boxy + QR štítky: PDF arch štítků (A4, kód `HK:PR-0001`), skener v appce přes `html5-qrcode` jen při `window.isSecureContext`, jinak pole pro zadání kódu.
6. Fotky a doklady: HEIC/JPEG/PNG → WebP, max 1600 px + náhled 400 px, odstranění EXIF.
7. Chov: páry sezóny, události páru, snůšky, inkubace. Průvodce líhnutím založí N mláďat (N ≤ oplozená vejce) s `sire_id`, `dam_id`, `clutch_id`, pohlavím `U` a stavem `juvenile`.
8. Zálohy: noční záloha DB na NAS s rotací, `backup_pre` provede WAL checkpoint před zálohou HA.
9. Jazyky cs + en od první verze.

**Fáze 1b – krmné chovy (prosinec 2026)**
9. Mastomys: chovné skupiny, vrhy, odchovné boxy, zásoba po velikostech dopočítaná z věku vrhů, úhyn a utracení.
10. Dubia: odhad zásoby po velikostech, sklizně, pravidelná inventura.
11. Cvrčci (jen sklad nakoupených): nákupní dávky (počet, velikost, cena, dodavatel, datum), úhyn, varování na stáří dávky.
12. Krmení odečítá zásobu automaticky; přehled ukazuje zásoby, nízké stavy (`min_stock`) a nesoulad (záporná zásoba) s výzvou k inventuře.

**Fáze 2**
13. Genetický kalkulátor (samec × samice z evidence): výsledky podle pravděpodobnosti, název morfu, 100% hety a „X% poss het“; u každého výsledku štítky hlášení (`combo_warning`), pod tabulkou každé hlášení jednou s podílem snůšky, jistotou a zdroji; nad tabulkou hlášení o plodnosti rodičů (samice Desert). Nic se neodebírá.
14. Entity HA u boxů a na přehledu, jen čtení: teplota, vlhkost, stav světla, UVB a topení (cache 60 s, timeout 5 s).
15. Připomínky přes `notify_service`: krmení podle intervalu druhu, vážení, údržba (včetně výměny UVB), blížící se líhnutí (3 dny před oknem), nízká zásoba krmiva a nesoulad, stará dávka cvrčků, vlastní připomínky chovatele. Vypočtené odcházejí jednou notifikací v `notify_time`, vlastní ve svůj čas; každá věc jednou (`sent_notice`, `notified_at`). Obrazovka Připomínky, zkušební notifikace, vlastní připomínky na přehledu.
16. Publikace entit do HA (§8).
17. Plán krmiva (`app/plan.py`, `/feeders/plan`): potřeba na 7 a 14 dní podle zvířat, jejichž základem jsou hlodavci (interval druhu od posledního přijatého krmení, jeden hlodavec na krmení), velikost kořisti = velikost s typickou váhou nejbližší `prey_percent` % poslední váhy zvířete (shoda → menší); proti vrhům, které v plánu den po dni stárnou, krmí se z nejstaršího vrhu správné velikosti. Nenarozené vrhy a koupené mražené se nepočítají. Výpadek = první den nepokrytého krmení + počet chybějících krmení; výpadek do 14 dní je připomínka (`plan:<velikost>:<den>`).
18. Rodokmen na kartě zvířete (3 generace).
19. Průvodce stavbou umístění (`app/housing_wizard.py`, `/housing/new`): skříň, samostatný rack nebo samostatné místo (terárium, inkubátor, karanténa). Skříň se zadává vnějšími rozměry, bočnicí, soklem a patry odspodu (co obsahuje, výška, název); patra zabírají celou vnitřní šířku a dělí je deska tloušťky bočnice. Patro s rackem dostane rack ze stejných desek: sloupce si rovným dílem dělí šířku, police výšku (zaokrouhleno dolů), rack se tak do patra vždy vejde. Kódování boxů 1A / A1 / 1-1 (`position_template`). Náhled = skutečné sestavení funkcemi importu a editačních obrazovek, poté rollback; kontroly názvů a kódů proběhnou před prvním zápisem. Co nejde přečíst, se odmítne s důvodem; co nesedí rozměrem, se nakreslí s pojmenovaným problémem a nezaloží.

**Fáze 3**
20. Prodej (`app/sales.py`, `app/certificate.py`, panel Prodej na kartě zvířete): nabídka (požadovaná cena, kanál) → rezervace (kupující, kontakt, záloha ≤ cena) → prodej (cena, den ≤ dnes a ne před posledním přesunem; zvíře opustí místo, `placement` s důvodem `sale`) → anonymizace kupce (jen u prodaného, nevratná; cena, den a kanál zůstávají). Stažení z prodeje smaže nabídku a vrátí stav `holdback`. Částky jako `Decimal` se dvěma místy, zápis s mezerami a desetinnou čárkou. Certifikát původu a genetiky v PDF (fpdf2 + DejaVuSans, v jazyce UI): druh, morf, pohlaví, líhnutí v zapsané přesnosti, původ, chovatel z volby `breeder_name`, geny, rodiče a prarodiče; neznámé jako neznámé. Text inzerátu podle jazyka: druh, morf, pohlaví, líhnutí, poslední váha, krmení (přijato z posledních 5, způsob podání, poslední přijaté), rodiče, cena v měně z volby, kód.
21. Náklady a sezónní přehled výnos vs. náklady, včetně ceny krmiva z nákupních dávek (`app/costs.py`, obrazovka Hospodaření `/costs`). Sezóna = chovná sezóna 1. 7.–30. 6. (`2026/27`), dny v časovém pásmu doplňku. Výdaje: `expense` podle kategorie + nákupní pohyby zásoby s `unit_price` (|delta| × cena). Příjmy: `sale.price` uzavřených prodejů podle `sold_at`. Výsledek = příjmy − výdaje. Nic se neodhaduje: dávka bez ceny nic nestojí, nabídnuté neprodané zvíře nic nevydělalo; tatáž dávka zapsaná i jako výdaj se započte dvakrát a obrazovka na to upozorňuje.
22. Export CSV/JSON všech tabulek (`app/data_export.py`, obrazovka `/data`): ZIP s `manifest.json` (`format`, `format_version`, `app_version`, `schema_revision`, `created_at`, počty řádků), `csv/<tabulka>.csv` (UTF-8 s BOM) a `json/<tabulka>.json`; hodnoty tak, jak je drží databáze (čas v UTC, částky jako text se dvěma desetinnými místy, JSON jako text, volby jako uložené hodnoty). Návrat exportu jen do instalace bez vlastních záznamů a jen ze stejné revize schématu; nahradí všechny tabulky v jedné transakci s odloženou kontrolou cizích klíčů a `PRAGMA foreign_key_check` před potvrzením.
23. Souhrny (`app/summaries.py`): druh na jednom listu (`/catalogue/{id}/summary`) a péče o zvíře na jeho kartě a jako list k tisku (`/animals/{id}/care`). Obojí se skládá jen z řádků karty druhu. Stadium zvířete: `juvenile` = mládě, `breeding` + samice = chovná samice, jinak dospělec; rada k doplňku pro stadium, jinak rada pro dospělce; doplňky `not_needed` se zvířeti neukazují. Vlastní cíl místa nahrazuje cíl druhu téže role (stejně jako u odečtů), substrát v místě = položky údržby `substrate` s hodnocením pro druh.
24. Geny (`app/gene_cards.py`, `/catalogue/genes`): seznam druhů s geny, seznam genů druhu (`/catalogue/{id}/genes`, hledání ve jménu, zkratce, linii a aliasu) a karta genu (`/catalogue/genes/{id}`): dědičnost, komplex a jeho ostatní alely, pojmenované kombinace, hlášení u genotypů s jistotou a zdroji, linie a jejich slučitelnost, geny pod stejným jménem (axanthic), sporná genetika, původce a rok, aliasy, zdroje (jediný zdroj viditelně), vlastní zvířata s genem a odkaz do Morphpedie (bez textů a obrázků). Našeptávač ve formuláři zvířete: server vrací fragment (`/catalogue/{id}/genes/suggest?q=`), JS v `animals.js` ho vloží a vybraný gen (případně linii) dá do selectu; bez JS zůstane select. Pořadí: přesná shoda > začátek jména > začátek slova > výskyt; při shodě jméno genu > linie > alias. Stažené geny se nenabízejí.

## 7. Genetické jádro (fáze 2)

- Lokus = komplex genu (`complex_id`), jinak samotný gen. Každý rodič má na lokusu dvě alely (divoká nebo konkrétní gen).
- Zygotnost → alely: `visual`/`super` = 2× gen; `single`/`het` = gen + divoká; `poss_het` p % = směs (p: het, 1−p: divoká/divoká). Zvíře nese na komplexu nejvýš dvě kopie (formulář).
- Potomek: pro každý lokus 4 kombinace × 0,25, lokusy nezávislé (kartézský součin, násobení).
- Dvě různé recesivní alely jednoho komplexu jsou vizuál (Albino + Candy = Candino) a zapisují se jako het každé z nich; nevizuální potomci nesou každou alelu se svou pravděpodobností (33% poss het Albino 33% poss het Candy).
- Pojmenování: viditelné geny (single/super/pojmenovaná kombinace/jméno komplexu) → vizuální recesivy → `het X` (100 %) → `X% poss het Y`, kde X = P(het | nevizuál), zaokrouhleno dolů na celé %. Dvě kopie na lokusu: pojmenovaná dvojice (`named_combo`) → `pair_name` komplexu (u dvou kopií jednoho genu jen s `pair_includes_super`) → „Super X“, případně oba názvy. Každá část abecedně, aby název vypadal stejně v každé instalaci.
- Linie: pokud mají oba rodiče tentýž gen se zapsanou linií a dvojice linií není v `gene_line_compatible`, počítá se každá linie jako vlastní lokus (`gene:<id>|line:<id>`, název „Desert Ghost (Bell)“), takže dvě vizuální zvířata různých linií dají dvojité hety a žádný vizuál. Nezapsaná linie lokus nerozdělí (optimistický výpočet) a kalkulátor i stránka páru to řeknou varováním; stejně tak neověřená linie.
- Hlášení u genotypů (`app/genotype_issues.py`): výsledek odpovídá hlášení, když nese požadované kopie (`single` = 1 kopie dominantního nebo neúplně dominantního genu, `super` = 2, `visual` = 2 kopie recesivu nebo složený vizuál komplexu, `any` = gen se projevuje); možný het není kopie. Výsledky se neodebírají ani nepřepočítávají, jen označí. Hlášení s pohlavím se u zvířete známého pohlaví ukáže jen tomu pohlaví, u výsledku křížení s pohlavím v popisu.
- Výsledky se stejným názvem se sčítají, výstup má součet 100 % ± 0,01.
- Povinné testy (pytest), mimo jiné:
  - Pastel DG × Pastel DG het Pied → 25 % Super Pastel DG, 50 % Pastel DG, 25 % DG, vše 50% poss het Piebald.
  - Lesser Pinstripe Clown × GHI DG het Clown → 50 % Clown (vše het DG), 50 % het Clown het DG; Lesser, Pinstripe, GHI každý 50 %.
  - Lesser × Mojave → 25 % BEL.
  - het × het → 25 % vizuál, nevizuálové 66% poss het.
  - Spider Woma × normál → 50 % Spider, 50 % Woma (žádný Spider Woma, žádný normál).
  - Lesser × Phantom → 25 % BEL (pravidlo komplexu); Mojave × Mystic → 25 % Mystic Potion (dvojice přebíjí pravidlo).
  - Spider × Spider → 50 % Spider, 25 % Super Spider označený „hlášeno jako letální“ (25 % snůšky), 25 % normál; nic se neodebírá.
  - Yellow Belly × Gravel → 25 % Highway; Black Pastel × Cinnamon → 25 % 8 Ball s vadou.
  - Albino het × Candy het → 25 % Candino.
  - Lesser het Pied × het Pied → Lesser Piebald s vadou (jistota střední), Lesser poss het Pied bez hlášení.
  - Samice Desert v páru → hlášení o plodnosti u páru i v kalkulátoru; samec Desert nic.

## 8. Integrace s Home Assistantem

- Core API: `http://supervisor/core/api/`, hlavička `Authorization: Bearer $SUPERVISOR_TOKEN`.
- Čtení: `GET /states/{entity_id}`. Notifikace: `POST /services/notify/{notify_service}` s `title`, `message` a `data.url` + `data.clickAction` na ingress panel (URL z `GET http://supervisor/addons/self/info`, pole `ingress_url`; když chybí, bez odkazu). Texty notifikací v jazyce add-onu.
- Časové pásmo při prázdné volbě z `GET http://supervisor/info` (`timezone`).
- Selhání HA (timeout, 5xx, 401): žádná výjimka do UI, hodnota „–“, další pokus nejdřív za 60 s, zápis do logu.
- Publikace entit (fáze 2), přednostně MQTT discovery: údaje brokeru z `GET http://supervisor/services/mqtt`. Konfigurace na `homeassistant/<component>/hissbook/<object_id>/config` (retain) s `unique_id`, zařízením „HissBook“, `state_topic` `hissbook/<object_id>/state`, `availability_topic` `hissbook/status` s LWT `offline`. Stav se publikuje při změně a každých 5 min.
- Bez MQTT brokeru fallback `POST /api/states/<entity_id>` po startu a každých 5 min (takto zapsané stavy HA po restartu zapomene, proto periodická obnova).
- Entity: `sensor.herpkeeper_feeding_due_today` (počet zvířat na řadě dnes, včetně po termínu a nikdy nekrmených), `sensor.herpkeeper_reminders_due` (počet připomínek na řadě), `sensor.herpkeeper_stock_<kód krmného druhu>_<kód velikosti>` (ks, jen druhy s kolonií), `sensor.herpkeeper_cricket_batch_age` (dny), `binary_sensor.herpkeeper_low_stock` (s atributem `sizes`), `sensor.herpkeeper_next_hatch` (dny do otevření okna, 0 = otevřené), `sensor.herpkeeper_last_backup` (timestamp). Velikost, která zmizí, se z HA odebere prázdnou retained konfigurací. Implementace `app/ha_export.py` (paho-mqtt 2, QoS 1, retain), zapíná volba `ha_entities`.

## 9. Úložiště a zálohy

- DB: `/data/herpkeeper.db`, pragmas `journal_mode=WAL`, `foreign_keys=ON`, `busy_timeout=5000`, `synchronous=NORMAL`. Migrace Alembic při startu; při chybě migrace add-on skončí s jasnou hláškou v logu. Migrace běží s `foreign_keys=OFF` (postup SQLite pro přestavbu tabulky, na kterou ukazují jiné) a před potvrzením `PRAGMA foreign_key_check`; vazba, která nikam nevede, migraci odmítne. Po migraci se kontrola cizích klíčů zase zapne.
- Záloha, export i návrat exportu zachovávají `sync_id` a `catalog_key` (oddíl 5, Příprava na synchronizaci).
- Média: `media_path/{uid}/{uuid}.webp`. Když share není připojený: UI funguje dál, obrázky zobrazí zástupný symbol, upload vrátí 503 s přeloženou hláškou.
- Export všech dat (§6 bod 22) je doplněk zálohy: čitelný a přenosný mezi instalacemi, ne její náhrada.
- Noční záloha 02:30 místního času: `sqlite3.backup` do dočasného souboru → `PRAGMA integrity_check` → atomické přejmenování na `herpkeeper-YYYYMMDD.db` → smazání starších než `backup_keep_days`. Výsledek (čas, chyba) se ukládá a zobrazuje na přehledu.

## 10. Ošetření chyb a hraniční stavy

- Globální handler: přeložená chybová stránka nebo HTMX fragment, plný traceback jen do logu.
- Formuláře: chyby validace vrací formulář s hláškami u polí, nic se neuloží.
- Genetika: `het`/`visual`/`poss_het` jen u recesivních genů, `single`/`super` jen u neúplně dominantních a dominantních; `poss_het` vyžaduje 1–99 %. Na jednom komplexu nejvýš dvě kopie (`super`/`visual` = 2, `single`/`het` = 1). Stažený gen (`deprecated`) výběr nenabízí, zvíře, které ho má, ho drží.
- Hlášení u genotypů pár ani výsledek neodmítnou: pár se samicí, u které se hlásí neplodnost, se po založení otevře na detailu a na přehledu sezóny má „!“.
- Linie: `line_id` musí patřit ke genu řádku; `line_verified` bez linie se odmítne. Pár s neznámou, neověřenou nebo neslučitelnou linií otevře po založení detail páru s výčtem pochybností; na přehledu sezóny je u něj „!“. Dva různé axanthické geny (VPI, TSK, MJ, Jolliff) u rodičů vypíšou informaci, že jde o různé lokusy.
- Průvodce líhnutím: počet mláďat ≤ oplozená vejce; snůška s 0 oplozenými se uzavře bez mláďat.
- Souběžná úprava zvířete ze dvou telefonů: nesouhlas `version` → 409 a výzva k obnovení.
- Mazání zvířete jen soft delete; události a potomci zůstávají.
- Neznámé datum líhnutí u koupených zvířat (`hatch_precision=unknown`).
- Letní/zimní čas: připomínky a noční záloha podle místního času.
- Chybějící překlad: zobrazí se anglický text, v logu jen jednou za řetězec.
- Krmení a pohyb zásoby v jedné transakci: selže-li zápis pohybu, neuloží se ani událost.
- Záporná zásoba po krmení: zápis proběhne, přehled ukáže nesoulad a nabídne inventuru.
- Vrh přechází mezi velikostními třídami automaticky podle věku; úhyn a utracení se zapisují pohybem vrhu.
- Vyčerpaný vrh z přehledu zmizí, vrh se zápornou zbývající hodnotou ne: to je nesoulad, který chce inventuru, a ta ho nespraví, když ho nikdo nevidí.
- Dávka cvrčků starší než `cricket_max_age_days` → varování; vyčerpaná dávka se uzavře tím, že jí dopočet nepřidělí žádný zbytek.
- Datum zapsané rukou (vrh, nákup, inventura) se ukládá jako okamžik v pravé poledne UTC. O půlnoci UTC by dnešní nákup vyšel v Praze na včerejšek.
- Druh kolonie musí odpovídat druhu krmiva: chovná skupina cvrčků se odmítne. Druh se po vzniku kolonie nemění vůbec.
- MQTT broker nedostupný: entity přejdou na `unavailable` (LWT), appka se připojuje znovu s rostoucím čekáním až do 5 min.

## 11. Vývoj, build, nasazení

- Základní image je v `Dockerfile` napevno `python:3.12-slim-bookworm`. Supervisor přebírá `build_from` z `build.yaml` jen z vlastních registrů, pro cizí obraz bez varování dosadí svůj Alpine základ, ve kterém není `apt-get`. Napevno zadaný základ drží lokální build, CI i Home Assistant na stejném obrazu.
- Lokálně: `docker-compose.dev.yml`, `HERPKEEPER_DEV_MODE=1` (volby add-onu jdou přebít proměnnými prostředí s prefixem `HERPKEEPER_`), volitelně `HA_URL` + `HA_TOKEN` (long-lived token) místo Supervisoru.
- Kvalita: `ruff` (lint + format), typové anotace, `pytest` pro genetiku, validace, migrace, zálohu a i18n.
- Testy (`tests/conftest.py`): databáze se migruje a naseeduje jednou za běh (šablona) a každý test dostane kopii; testy migrací a seedu začínají z prázdného souboru, první start appky nad prázdným souborem musí dát totéž co šablona. Celý běh má jeden engine (produkční `create_database_engine`, soubor se volí při připojení podle nastavení testu), protože SQLAlchemy si z každého enginu nechává dialekt na celý proces. Endpointy jsou modulové funkce, ne closures v `create_app`: FastAPI drží každý endpoint v cache celý proces, a s closure i šablony aplikace.
- Větve: práce přes větve `t01-…` a PR do `main`, commit zprávy anglicky. Ochrana `main` se zapne až po zveřejnění (u soukromého repa na GitHub Free není k dispozici), do té doby platí konvence.
- Kontrola tajemství: `pre-commit` s hooky `gitleaks`, `ruff` a `ruff-format`; stejné kontroly běží v CI na každém PR.
- CI: GitHub Actions při tagu `v*` ověří shodu s `version` v `config.yaml`, sestaví `amd64` image a nahraje do GHCR (`ghcr.io/johhn212-ai/amd64-addon-herpkeeper`). Balíček v GHCR nastavit jako veřejný. Až image projde, druhá úloha (`release`, jediná s právem zápisu do obsahu) sestaví balíček katalogu (§5a) a založí release tagu s textem z `hissbook/CHANGELOG.md`; release, který už existuje, jen dostane balíček (`--clobber`).
- Nasazení v HA po zveřejnění: *Settings → Apps → Install app → ⋮ → Repositories* (česky *Nastavení → Aplikace → Nainstalovat aplikaci → ⋮ → Úložiště*, kde „Úložiště“ je překlad slova Repositories) → `https://github.com/johhn212-ai/ha-addon-herpkeeper` → instalace → volby → start. Během soukromé fáze viz §14.

## 12. Příprava na straně NAS a HA (ručně)

1. NAS: sdílená složka `herpkeeper`, samostatný uživatel s právy jen k ní, SMB3.
2. HA: *Settings → System → Storage → Add network storage*: SMB share, použití **Share**, název `nas` (→ `/share/nas`); ve volbách add-onu pak `media_path: /share/nas/hissbook/media`, `backup_path: /share/nas/hissbook/backup`.
3. HA: druhé síťové úložiště s použitím **Backup** a nastavit ho jako cíl automatických záloh HA.
4. Pro skener QR mimo domácí síť používat HA přes HTTPS (bez něj prohlížeč kameru nepovolí).
6. Pro publikaci entit (fáze 2) nainstalovat add-on Mosquitto broker, pokud v HA ještě není.

## 13. Řízení prostředí v HA (mimo appku, doporučení)

- Topení řídí primárně hardwarový termostat, každý okruh má tepelnou pojistku. HA topení jen dohlíží a smí ho vypnout při přehřátí; výpadek HA, Zigbee nebo Wi-Fi nesmí nechat topení sepnuté.
- Relé dimenzovat na skutečnou zátěž (topné kabely, keramické zářiče, předrářky UVB) a definovat stav po obnovení napájení.
- Hlídání senzorů: stav `unavailable` nebo beze změny déle než 30 min = alarm, stejně jako teplota mimo rozsah.
- Kritické alarmy dvěma kanály: push notifikace + druhý nezávislý kanál (SMS nebo volání přes bránu), platí i v noci.
- UPS pro HA server, router a Zigbee koordinátor, aby alarm o výpadku proudu vůbec odešel.
- Fotoperiodu světel a UVB drží automatizace HA; appka jen eviduje výměnu UVB zdrojů a připomíná ji.

## 14. Soukromá fáze a zveřejnění

Repozitář je během vývoje soukromý. Vše se od začátku dělá tak, jako by byl veřejný, aby zveřejnění bylo jen přepnutí viditelnosti a pár kroků z checklistu.

**Pravidla od prvního commitu** (po zveřejnění bude vidět i celá historie, issues a PR):
- Žádné tokeny, hesla, IP adresy domácí sítě, názvy vlastních entit HA ani reálná data zvířat, kupců a cen. Vlastní data žijí jen v DB add-onu.
- Commity pod neveřejným e-mailem GitHubu (`<id>+<login>@users.noreply.github.com`), v nastavení GitHubu zapnuté *Keep my email addresses private*.
- Texty issues a PR psát tak, aby mohly být veřejné.

**Instalace do HA během soukromé fáze** (varianta A je výchozí):
- A) Repozitář v obchodě s aplikacemi (§11) přes URL s tokenem: `https://<login>:<token>@github.com/<login>/ha-addon-herpkeeper`. Token = fine-grained PAT jen pro tento repozitář, oprávnění *Contents: Read-only*, s expirací. Aktualizace add-onu fungují normálně přes zvýšení `version`.
- B) Záloha, pokud A nepůjde: lokální add-on, obsah složky `hissbook/` do `/addons/herpkeeper` přes add-on Samba nebo SSH, aktualizace ručně.
- `image` v `config.yaml` zůstává vypnutý, HA sestavuje image lokálně. Není tak potřeba přihlášení k soukromému GHCR.

**Checklist zveřejnění:**
1. `gitleaks detect` nad celou historií bez nálezu; kontrola issues a PR na osobní údaje.
2. GitHub: *Settings → Change visibility → Public*.
3. Zapnout ochranu `main` (ruleset: PR povinný, CI zelené), secret scanning s push protection, Dependabot alerts.
4. Release: zvýšit `version`, tag `v<version>`, CI sestaví image; balíček v GHCR přepnout na veřejný; v `config.yaml` zapnout `image`; další release.
6. HA: odebrat repozitář s tokenem, přidat ho bez tokenu, token na GitHubu zneplatnit (u varianty B přejít z lokálního add-onu na repozitář).
