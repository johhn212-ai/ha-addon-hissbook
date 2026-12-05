# HissBook

**[English](README.md)**

Doplněk (add-on) pro Home Assistant na evidenci chovu plazů, chovatelských projektů a krmných chovů.

> **Stav:** první veřejná verze 0.1.0. Od podzimu 2026 v každodenním provozu v autorově chovu; chyby prosím hlas jako issue.

## Co umí

- **Zvířata:** druh, pohlaví, datum líhnutí, původ, genetika vizuál / het / possible het a čitelný název morfu, rodokmen na tři generace, fotky a doklady.
- **Rychlé záznamy z mobilu:** krmení (předvyplněné podle posledního podání), odmítnutí, nabídnuto s ranním potvrzením a částečným snědením, skupinové krmení terária nebo racku, svlékání s modrou fází a neúplným svlekem, váhy, délky (i SVL), poznámky; vrácení během pár vteřin.
- **Štítky NFC a QR přes Home Assistant:** sken samolepky nebo QR kódu fotoaparátem na Androidu i iPhonu otevře na telefonu, který skenoval, rychlé akce pro zvíře nebo místo.
- **Zdraví:** zdravotní případy s průběhem, léčebný plán s připomínkami dávek, karantény, karta zvířete v PDF pro veterináře.
- **Umístění v měřítku:** skříně s přihrádkami, racky jako mřížka van, průvodce, který skříň, rack nebo terárium založí z pár rozměrů, kontrola velikosti místa podle potřeb druhu.
- **Chov:** páry, ovulace, pre-lay svlek, snůšky, vyřazená vejce, fotky snůšky, odpočet inkubace s upozorněním 7 a 2 dny předem, založení mláďat i s rodiči.
- **Genetický kalkulátor:** očekávaní potomci z vlastních zvířat přes 217 genů krajty královské a jejich alelické komplexy, s tím, co chovatelé a studie hlásí u každého genotypu (letální, vady, wobble, plodnost), a odkud to je. Každý gen má kartu s komplexem, liniemi, dalšími jmény a zdroji. Formulář zvířete najde gen podle kteréhokoli jména, pod kterým se prodává.
- **Krmné chovy:** mastomys po vrzích podle věku, šváb dubia, sklad cvrčků; krmení odečítá zásobu; plán krmiva na dva týdny s výpadky.
- **Katalog:** 45 druhů včetně drobných savců chovaných v kleci s chovatelskou příručkou, cílovým klimatem a jídelníčkem, 81 rostlin s hodnocením podle druhu, podestýlky; každý údaj ověřený ze dvou zdrojů, fotky s licencemi. Katalog je samostatný verzovaný celek v [`hissbook/catalogue`](hissbook/catalogue/README.md), takže ho mohou použít i jiné aplikace.
- **Údržba a technika:** díly se značkou, modelem, příkonem, zárukou a náhradními kusy, celkové čištění s intervalem.
- **Připomínky:** krmení, vážení, údržba, líhnutí, konec karantény, dávky léků, nepotvrzené krmení, nízká zásoba i vlastní, jako notifikace Home Assistantu.
- **Prodej a hospodaření:** nabídky, rezervace se zálohou, inzerát ze záznamů, certifikát původu v PDF, příjmy proti výdajům za chovnou sezónu.
- **Tvoje data:** noční zálohy na NAS a export všech tabulek do CSV a JSON.
- **Propojení s Home Assistantem:** zobrazí senzory boxů na kartách i na přehledu, publikuje vlastní entity zpět do Home Assistantu.

## Principy

- Home Assistant měří, řídí a hlídá. HissBook vede evidenci.
- Běží jako add-on přes Ingress: přihlášení řeší Home Assistant, žádné otevřené porty.
- Databáze SQLite je součástí záloh Home Assistantu, navíc noční kopie na NAS.
- Vícejazyčný od prvního dne: angličtina a čeština, další jazyky vítány.

## Dokumentace

- [Dokumentace add-onu](hissbook/DOCS.md)
- [Specifikace](docs/SPEC.md) a [úkoly](docs/TASKS.md)

## Instalace

[![Otevřít Home Assistant a přidat repozitář aplikací](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fjohhn212-ai%2Fha-addon-herpkeeper)

Nebo ručně: **Nastavení → Aplikace → Obchod s aplikacemi → ⋮ → Repozitáře** a přidat
`https://github.com/johhn212-ai/ha-addon-herpkeeper`. Pak nainstalovat **HissBook**, spustit a zapnout **Zobrazit v postranním panelu**. Běží na **amd64** i **aarch64** (Raspberry Pi 4/5, Home Assistant Green a Yellow). Podrobnosti v [dokumentaci](hissbook/DOCS.md#installation).

## Bezpečnost

HissBook je evidence, ne řídicí systém. Topení musí regulovat hardwarový termostat s tepelnou pojistkou, Home Assistant jen dohlíží. Nic v tomto projektu není veterinární rada.

## Licence

HissBook má zveřejněný zdrojový kód pod licencí [Functional Source License 1.1, ALv2 Future License](LICENSE.md) (FSL-1.1-ALv2). Smíte ho používat, upravovat a šířit k čemukoli kromě konkurenčního komerčního produktu nebo služby, třeba placeného provozu HissBooku pro jiné. Doma, ve vlastní chovatelské stanici, ve výzkumu i ve výuce ho používat můžete. Každá verze se dva roky po vydání stává dostupnou i pod licencí Apache 2.0.

Katalog druhů v [`hissbook/catalogue`](hissbook/catalogue/README.md) zůstává pod [Apache License 2.0](hissbook/catalogue/LICENSE); fotografie mají své vlastní licence.

Název HissBook a logo nespadají pod žádnou z licencí. Verze do 0.2.0 vyšly pod Apache License 2.0.
