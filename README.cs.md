# HerpKeeper

**[English](README.md)**

Doplněk (add-on) pro Home Assistant na evidenci chovu plazů, chovatelských projektů a krmných chovů.

> **Stav:** v rané fázi vývoje, zatím nejde nainstalovat. První použitelná verze (MVP) je plánovaná na konec listopadu 2026.

## Co umí

- **Zvířata:** krajty královské, agamy vousaté, želvy a další; genetika vizuál / het / possible het, fotky a doklady.
- **Rychlé záznamy z mobilu:** krmení, odmítnutí, svlékání, váhy, poznámky; QR štítky na boxech.
- **Chov:** páry, ovulace, pre-lay svlek, snůšky, odpočet inkubace, založení mláďat i s rodiči.
- **Krmné chovy:** mastomys po vrzích podle věku, šváb dubia, sklad cvrčků; krmení automaticky odečítá zásobu.
- **Genetický kalkulátor** (plánováno): očekávaní potomci z vlastních zvířat s varováním na wobble a komplexy.
- **Propojení s Home Assistantem:** zobrazí senzory boxů, posílá připomínky přes notify, publikuje zásoby a krmení zpět jako entity.

## Principy

- Home Assistant měří, řídí a hlídá. HerpKeeper vede evidenci.
- Běží jako add-on přes Ingress: přihlášení řeší Home Assistant, žádné otevřené porty.
- Databáze SQLite je součástí záloh Home Assistantu, navíc noční kopie na NAS.
- Vícejazyčný od prvního dne: angličtina a čeština, další jazyky vítány.

## Dokumentace

- [Dokumentace add-onu](herpkeeper/DOCS.md)
- [Specifikace](docs/SPEC.md) a [úkoly](docs/TASKS.md)

## Instalace

Zatím není k dispozici. Po první release: **Nastavení → Doplňky → Obchod s doplňky → ⋮ → Repozitáře** a přidat
`https://github.com/johhn212-ai/ha-addon-herpkeeper`.

## Bezpečnost

HerpKeeper je evidence, ne řídicí systém. Topení musí regulovat hardwarový termostat s tepelnou pojistkou, Home Assistant jen dohlíží. Nic v tomto projektu není veterinární rada.

## Licence

[Apache License 2.0](LICENSE)
