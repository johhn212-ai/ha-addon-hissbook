# Historie vývoje 0.0.1–0.0.115 (soukromá fáze)

Záznam vývoje před první veřejnou verzí, česky. Od 0.1.0 se změny píšou do `herpkeeper/CHANGELOG.md` (anglicky).

## 0.0.115

- **Krmení po částech dne**: ranní zelenina a večerní cvrčci jsou dvě krmení, každé ve svůj čas. Dlaždice *Naposledy krmeno* teď ukazuje celý den po částech – *Ráno:* zelenina, *Večer:* 8× cvrčci (i odmítnutí ze stejného dne). Část dne se bere z času krmení (ráno od 4:00, odpoledne od 12:00, večer od 17:00).
- Formulář krmení se předvyplní posledním krmením **ze stejné části dne** – ráno zelenina, večer cvrčci.
- **Historie zvířete** (tlačítko *Historie* na kartě, nebo ťuknutí na dlaždici *Naposledy krmeno*, *Váha*, *Délka*, *Poslední svlek*): záložky **Krmení** (30/90 dní, rok, vše – dnů s krmením, krmení a odmítnutí, podíl snědených, průměrný odstup; tabulka podle krmiva: kolikrát, snědl, odmítl, snědeno kusů z nabídnutých, naposledy; den po dni po částech dne s časy), **Váha** (graf a všechna vážení s rozdílem a dny od předchozího), **Délka** (graf a tabulka zvlášť pro celkovou délku, SVL…), **Svlékání**.
- Nová dlaždice **Délka** na kartě zvířete (poslední měření).
- **Katalog 3.5.0 – zelenina pro agamy**: polníček je teď v nabídce krmení agamy a najde se i jako „polní salát“; nové **pekingské zelí**, **radicchio**, **hrachové výhonky**, **koriandr**. Agamě přibylo hodnocení jitrocele, opuncie, morušovníku a violek. Do HA se dostane samo při aktualizaci (katalog se načte při startu).
- **Tlačítko Zpět** v horní liště na všech stránkách kromě hlavních (Přehled, Zvířata, Krmivo, Více, Nový záznam): vrátí tě tam, odkud jsi přišel (i se scrollem). Když by se jen točilo na stejné stránce (po zápisu krmení, přepínání záložek historie), jde o úroveň výš – z historie na kartu zvířete, z karty na seznam.
- Bez migrace.

## 0.0.114

- **Doklady** (v menu): všechny doklady všech zvířat na jednom místě – nahrané doklady o původu, faktury a další, s filtrem podle druhu a hledáním podle kódu, jména nebo souboru; nahrání dokladu ke zvolenému zvířeti.
- **Vystavit doklad**: certifikát původu a genetiky nebo karta zvířete ze záznamů (s logem a kontakty z Můj chov) – *Zobrazit PDF*, nebo *Vystavit a uložit* k dokladům zvířete s dnešním datem.
- Můj chov: odstranění bílého pozadí loga je ve výchozím stavu vypnuté.

## 0.0.113

- **Můj chov** (v menu): název chovu, podtitul, telefon, e-mail, web, obec a **logo**. Nahrání PNG/JPEG/WEBP/HEIC, volitelné odstranění bílého pozadí (od okrajů, bílá uvnitř kresby zůstane), oříznutí; logo je uložené v databázi (jde i do zálohy a exportu).
- Logo v menu místo značky HerpKeeperu, vpravo nahoře na potvrzení o původu a kartě zvířete (PDF), na štítcích zvířat, míst i klecí; název a kontakty v patičce PDF a na konci inzerátu.
- Prodej → Ceník: **Ceník k tisku** s logem, názvem a kontakty.
- Migrace 0035 (`breeder_profile`).

## 0.0.112

- Prodej: nová záložka **Zvířata** – celý prodej zvířat na jednom místě. Zvířata na prodej a rezervovaná s tlačítkem *Zapsat prodej* (cena, kupec, den), rezervace se zálohou, změna požadované ceny a místa nabídky, stažení z prodeje, zrušení rezervace. Pod tím *Nabídnout k prodeji* – zaškrtnutí více zvířat najednou (mláďata první), každé s vlastní cenou.
- Prodeje: objednávky krmiva a prodaná zvířata.

## 0.0.111

- **Nová sekce Prodej** (v menu): záložka *Prodat* – všechny velikosti ze všech klecí v jedné tabulce se stavem a cenou z ceníku, zadáš kolik, kupce a den; hlodavci se berou z vrhů dané velikosti od nejstaršího napříč klecemi. Záložka *Ceník* (cena za kus po velikostech), *Prodeje* – objednávky s možností vrátit celou objednávku, zvířata na prodej a prodaná zvířata.
- Panel Prodej na kartě kolonie nahrazen odkazem do sekce Prodej.
- Kolonie: panel **Náklady a tržby** – zápis nákupu (granule, gel, podestýlka) do Hospodaření jako *Krmné chovy*, bilance sezóny (utraceno / utrženo).
- Kolonie: **štítek na klec** (QR / NFC přes Home Assistant) – po načtení otevře péči o chov s tlačítky Hotovo.
- Migrace 0034 (`feeder_price`, `stock_movement.sale_ref`, `expense.colony_id`).

## 0.0.110

- **Péče o krmné chovy**: na kartě kolonie panel *Péče o chov* – úkony Krmení, Voda / gel, Čištění, Výměna podestýlky nebo vlastní, každý s intervalem. *Nastavit obvyklé* podle typu kolonie (myši: krmení a voda denně, podestýlka 7 dní, čištění 30 dní; cvrčci: krmení denně, gel 2 dny, čištění 7 dní). *Hotovo* zapíše teď nebo zpětně, s poznámkou (u krmení „Co dostali“ – příště se předvyplní). Historie s možností vrátit.
- Na stránce Krmivo nahoře *Dnes v krmných chovech* – co je dnes nebo po termínu, jedním ťuknutím. V Připomínkách nová skupina *Krmné chovy*.
- Migrace 0033 (`colony_chore`, `colony_chore_log`).

## 0.0.109

- Karta zvířete: nové pole **Přivezeno** (datum, kdy zvíře přibylo do chovu) vedle data vylíhnutí; ukazuje se pod jménem a v detailech. Nesmí být v budoucnu ani před vylíhnutím. Splněný plán „nákup“ ho vyplní dnem splnění. Migrace 0032.

## 0.0.108

- Katalog 3.4.0 – geny agamy vousaté: Hypo, Translucent (Trans), Leatherback, Recessive Leatherback, Dunner, Zero, Witblits, Silverback; páry Silkback (2× Leatherback, s upozorněním) a Wero (Witblits + Zero).
- Nový typ dědičnosti **Liniový znak (polygenní)**: Coral, Red, Orange, Citrus, White, Tan, Blue, Tiger, Genetic Stripe, German Giant. Zapisuje se jen jako vizuální, v názvu morfu je první (Coral Translucent); kalkulačka ho nekříží a u tabulky uvede, který rodič ho má.

## 0.0.107

- Rychlý zápis přestavěn do sekcí: **Krmení**, **Svlek**, **Váha a délka**, **Ostatní**.
- Krmení: formulář je vždy vidět a předvyplní se podle posledního krmení (potrava, krmivo i zdroj ze zásoby, počet, poprášení). Tlačítka Nakrmeno / Odmítl / Nabídnuto odesílají právě to, co je ve formuláři – záznam tak vždy říká, čím se krmilo. U nadpisu „Minule: …“.
- Dlaždice „Naposledy krmeno“ ukazuje i čím; hláška po zápisu říká, co se zapsalo.
- Jedno pole **Kdy** nahoře pro celý rychlý zápis (místo pole u každého řádku).
- Svlek: jeden formulář – zatržené části = neúplný svlek; tlačítka Svlek / Modré oči.

## 0.0.106

- Zpětný zápis: v podrobném formuláři krmení (Něco jiného) a u délky pole **Kdy (prázdné = teď)**. Záznam se uloží na zadaný den a čas; krmení ze zásoby se odečte z vrhu podle velikosti v ten den.
- Čas v budoucnu nebo víc než 5 let zpátky se odmítne.
- Po zpětném zápisu hláška „Zapsáno na …“ s možností vrátit (i mimo běžné okno pro vrácení).

## 0.0.105

- Prodej krmiva: na kartě kolonie panel **Prodej** – velikost (od holat výš), počet, utrženo, kupec, den. Hlodavci se odečtou z vrhů dané velikosti od nejstaršího (cena se rozdělí poměrně), ostatní z počtu velikosti. Prodej nad stav se odmítne.
- Hospodaření: tabulka *Prodané krmivo*, tržba se počítá do příjmů.
- Prodej jde opravit/smazat v historii kolonie (cena a kupec).

## 0.0.104

**Česky**

- **Mláďata bez zápisu** (koupená nebo přesazená dřív, než se zapsala) jdou
  přidat do odchovny i do chovné skupiny podle **velikosti, jakou mají
  teď** – datum narození se dopočítá ze středu věkového rozpětí velikosti a
  poznámka uvede, že jde o odhad. Tlačítko v odchovném boxu: „Přidat
  mláďata“.

**English**

- Young with no record can be added by the size they are now; the day of
  birth is estimated from the middle of the size's ages.

## 0.0.103

**Česky**

- **Přesazení mláďat do odchovny**: na kartě kolonie „Přesadit mláďata do
  jiné klece“ – vybereš vrh, cílovou kolonii stejného druhu (odchovný box)
  a počet. Mláďata si nesou datum narození, takže v odchovně dál rostou přes
  velikosti (skákavec → odstávče → dospělý); ve vrhu zůstane historie
  a záznam přesunu. Celková zásoba se nemění.
- Odchovný box hlodavců: sekce „Mláďata v této kleci“ a „Přidat koupená
  nebo přivezená mláďata“.
- Přesun mláďat ani ponechání do chovu nejde omylem smazat jako běžný
  záznam – přesazují se zpět.

**English**

- Move young of a litter into another colony of the same species (a
  grow-out box); they keep their day of birth and go on through the sizes.

## 0.0.102

**Česky**

- **Chovní dospělci** u chovné skupiny hlodavců a u kolonie švábů: samci,
  samice a neurčení (zápis `1.4.0`) od zvoleného dne, s historií. Nejsou
  zásoba a nenabízejí se jako krmivo. Dospělci ponechaní z vrhu se z něj
  odečtou.
- **Statistika chovu**: vrhy a mláďata za rok a za 3 měsíce, mláďat na vrh,
  mláďat na samici za měsíc, poslední vrh.
- **Poznámky** u kolonie.
- **Oprava a smazání vrhu** (den, počet, poznámka) – ✎ v řádku; spotřebované
  vrhy zvlášť.
- **Oprava a smazání záznamu** v historii kolonie (nákup, sklizeň,
  inventura, úhyn – počet, den, cena, dodavatel, poznámka). Záznam od
  krmení se mění u zvířete; roztřídění směsi se maže celé.
- **Smazání kolonie i se záznamy** po potvrzení v dialogu, který vypíše, co
  zmizí. Krmení zůstanou na kartách zvířat.
- Migrace 0031 (`colony.notes`, tabulka `colony_breeders`).

**English**

- Breeding adults of a rodent or roach colony (males, females, unsexed) with
  history and breeding figures; notes; correcting and removing litters and
  stock records; removing a colony with its records after a confirmation.
  Migration 0031.

## 0.0.101

**Česky**

- **Nabídky jako samostatná sekce Plánů** (záložka Nabídky): nabídka nemusí
  patřit k plánu – má vlastní druh, pohlaví, prodejce, cenu, odkaz, poznámky
  a fotky. Na kartě nabídky: připojit k plánu / odpojit / přesunout pod jiný
  plán, vybrat pro plán, odmítnout s důvodem, znovu zvažovat, **založit z ní
  plán** nákupu (s nabídkou vybranou). Na kartě plánu jen připojené nabídky
  a „Připojit nabídku z Nabídek“. Smazání plánu nabídky nemaže – zůstanou
  v Nabídkách bez plánu.
- **Fotky k nabídkám a plánům**: až 10 najednou, WebP + náhled na úložišti
  médií ve složce `plans/`, vlastní tabulka `wishlist_photo`.
- Migrace 0030: `wishlist_offer` přestavěna (plán nepovinný, druh doplněn
  z plánu), nová tabulka `wishlist_photo`.
- Starý zamítnutý kandidát jde převést i jen na samostatnou nabídku bez plánu.
- **Umístit zvíře z místa**: na kartě terária/boxu „Umístit sem zvíře“
  (nejdřív bez místa, pak druh místa, pak ostatní s aktuálním místem; důvod,
  poznámka; kontrola velikosti s potvrzením), na racku „Rozmístit zvířata do
  boxů“ – zvíře ke každému volnému boxu, jedním odesláním.

**English**

- Offers are a section of Plans of their own: an offer need not belong to a
  plan, has its species and pictures, and can be tied to a plan, taken off,
  turned down, or made into a plan. Pictures of offers and plans. Migration
  0030.
- Put an animal into a terrarium or box from its page, and fill the empty
  boxes of a rack in one go, with the same size check as a move.

## 0.0.100

**Česky**

Plány jako plnohodnotný doplněk: přehled, karta plánu, deník, nabídky,
uzavírání s potvrzením a provázání s Hospodařením, karanténou a
připomínkami. Migrace 0029.

- **Přehled:** nahoře sezóna v kostce – místa po druzích, peníze (rozpočet
  sezóny, ještě zaplatit, utraceno za plány, zbývá; eura zvlášť bez
  přepočtu) a termíny rozhodnutí. Záložky Zvířata / Nápady na páry /
  Vybavení / Archiv, skupiny Jde se do toho / Zatím nápady, karty s fotkou
  druhu, prioritou, termínem, morfy, cenou, počtem nabídek a záznamů a
  varováním genetiky. Hledání, filtr druhu, priority a sezóny. Plán se
  posune mezi nápady a plánovanými jedním tlačítkem na kartě.
- **Priorita** (musím mít / chci / jednou) a **Rozhodnout do** u plánu;
  termín do 3 dnů je v Připomínkách (Plány k rozhodnutí).
- **Karta plánu:** souhrn, varianty morfu (★ preferovaná), geny, požadavky,
  kontrola genetiky s partnerem, nabídky a deník.
- **Deník:** poznámka, kontakt s prodejcem, nabídka, rozhodnutí – s datem.
  Změny stavu, sezóny, ceny, nabídek a uzavření zapisuje HK sám a nejdou
  smazat.
- **Nabídky pod plánem:** co, prodejce, pohlaví, cena, měna, odkaz.
  Vybrat (cena a pohlaví přejdou do plánu, nápad se stane plánovaným),
  odmítnout s důvodem, znovu zvažovat, smazat.
- **Splněno** s potvrzením: zvíře (u nákupu s prodejcem z vybrané nabídky
  jako chovatelem), zaplacená částka jako výdaj v Hospodaření a nákupní
  cena zvířete, karanténa od dneška. Vybavení se splní s výdajem bez
  zvířete.
- **Odložit** o sezónu, **Uzavřít** jako zrušené (důvod povinný) nebo
  splněné, **Otevřít znovu**. **Smazat** jen uzavřený plán, i s deníkem a
  nabídkami.
- Staré **zamítnuté kandidáty** jde přesunout pod plán, ke kterému patří –
  stane se z nich odmítnutá nabídka i s cenou, důvodem a deníkem.
- Karta zvířete ukazuje plán, ze kterého zvíře vzniklo, a otevřené plány,
  kde je partnerem.
- Import plánů zná `priority` a `decide_by`.

**English**

Plans become a full part of the add-on: a board with the season at a glance
(room per species, money against a season budget, decisions due), tabs and
cards; a plan's card with offers and a dated log; priority and a day to
decide by (in Reminders); confirmed steps – it came true (animal, expense,
quarantine), postpone, close with a reason, open again, remove only when
closed; old passed-over candidates move under their plan as offers turned
down. Migration 0029.

## 0.0.99

**Česky**

- **Určeno pro druh:** u místa (Upravit místo) i hromadně u racku volba
  *Určeno pro druh*. Karta místa ukazuje druh jako čip.
- **Kapacita v Plánech po druzích:** jakmile má aspoň jedno místo druh,
  kapacita se počítá zvlášť pro každý druh (místa, chovná zvířata a holdbacky,
  plánované nákupy a holdbacky → kolik je volných nebo kolik chybí). Terárium
  agamy ani želvárium už nejsou volné místo pro krajty. Místo pro mláďata se
  nepočítá nikdy. Místa pro dospělé bez druhu a plány bez druhu se do
  kapacity nepočítají a obrazovka je vypíše zvlášť. Migrace 0028.

**English**

- **Meant for a species:** a place, and every box of a rack at once, can say
  which species it is meant for. Once any place does, the season's capacity
  in Plans is counted per species; places and plans with no species are listed
  apart and not counted. Migration 0028.

## 0.0.98

**Česky**

- **Určeno pro dospělé / mláďata:** u každého místa (Upravit místo) volba
  *Určeno pro*: neurčeno / dospělé / mláďata; na kartě racku jedním
  formulářem pro všechny boxy. Karta místa ukazuje čip „pro dospělé“ nebo
  „pro mláďata“.
- **Kapacita v Plánech** počítá jen místa určená pro dospělé. Dokud žádné
  označené není, počítá jako dosud všechna terária a boxy a upozorní na to.
  Migrace 0027.

**English**

- **Meant for adults / the young:** every place, and every box of a rack at
  once, can say who it is meant for. The season's capacity in Plans counts
  only places meant for adults once any is marked. Migration 0027.

## 0.0.97

**Česky**

- **Plány (wishlist):** nová sekce *Plány* v menu. Zvíře ke koupi, samice
  k ponechání ze snůšky (holdback), nápad na pár, zamítnutý kandidát s cenou
  a důvodem, vybavení. U plánu stav, sezóna (2027/28), druh, pohlaví,
  varianty morphu, požadavky, rozpočet nebo cena v CZK/EUR, partner, páry,
  ze kterých má holdback být, a geny se stejnou kontrolou jako u zvířete.
  Plány se nepočítají do zvířat, kapacity ani entit v Home Assistantu.
- **Kapacita sezóny:** místa pro dospělé (terária a boxy) proti chovným
  zvířatům a plánovaným nákupům a holdbackům sezóny, s varováním při
  přeplnění.
- **Kontrola genetiky:** plán s geny a partnerem se zkříží a ukáže, co
  katalog hlásí jako letální, vadu nebo wobble, s podílem snůšky
  (BP × BP, BP × Cinnamon…).
- **Holdbacky u páru**, akce **Splnit: založit zvíře** (předvyplní druh,
  pohlaví, geny, původ a rodiče z páru) a **import plánů ze souboru JSON**.
  Nová tabulka je i v exportu dat. Migrace 0026.

**English**

- **Plans (wishlist):** animals to buy or keep back, pairing ideas, passed-over
  candidates and equipment, with season, morph options, requirements, money,
  partner, pairings and genes checked as an animal's. Plans are never counted
  as animals.
- Season capacity, a genetics check against the partner from the catalogue's
  reports, holdbacks on the pairing, *Fulfil* that creates the animal, and
  import from a JSON file. Migration 0026.

## 0.0.96

**Česky**

- Arch štítků pro Home Assistant: ID štítku a tlačítka jsou na vlastním
  řádku pod etiketou, takže se nemačká jméno zvířete.
- README: popis nových funkcí 0.0.85–0.0.95.

**English**

- Home Assistant label sheet: the tag ID and its buttons sit on a line of
  their own under the label.
- README: the features of 0.0.85–0.0.95.

## 0.0.95

**Česky**

- **Štítky přes Home Assistant (NFC i iPhone):** na archu štítků zvířat
  i míst je volba *Kódy pro Home Assistant (NFC, iPhone)*. QR kód pak nese
  štítek Home Assistantu (`https://www.home-assistant.io/tag/hk-a-…`)
  a pod etiketou je jeho ID s tlačítkem *Zkopírovat ID štítku*. ID vychází
  z identity záznamu, takže přežije přejmenování, přesun i reinstalaci.
  - **Fotoaparát** iPhonu i Androidu otevře QR kód rovnou v aplikaci Home
    Assistant.
  - **NFC samolepka** se zapíše v aplikaci Home Assistant (NFC tagy → zapsat,
    vložit ID), v Chromu na Androidu i tlačítkem *Zapsat na NFC štítek*.
    iPhone XS a novější ji čte ze zamčené obrazovky.
- **Odezva na sken:** doplněk poslouchá událost `tag_scanned` (nová volba
  `tag_scans`, výchozí zapnuto) a pošle notifikaci **na telefon, který
  skenoval** (jeho `mobile_app_…`, jinak `notify_service`). Klepnutí otevře
  **rychlé akce**: nakrmeno / odmítl / nabídnuto, svlek, modré oči, stolice,
  váha, dávky léků na řadě; u místa obyvatelé s rychlým krmením a údržba.
  Přehled navíc 5 minut ukazuje „Právě naskenováno“ s odkazem na akce.
- Pole pro kód nahoře přijme i celou adresu štítku.
- Oprava: u přepínačů a zaškrtávacích čipů (období grafu krmení, kde svlek
  zůstal, vrácení zbytku do zásoby) je teď vidět, co je vybrané.

**English**

- **Tags through Home Assistant (NFC and iPhone):** label sheets can carry
  Home Assistant tags in their QR codes, with the tag ID printed and copyable.
  The phone camera opens them in the companion app; NFC stickers are written
  in the app or, in Chrome on Android, straight from the page.
- **Answering a scan:** the add-on listens for `tag_scanned` (new option
  `tag_scans`, on by default) and notifies the phone that scanned; the
  notification opens the quick actions for that animal or place. The overview
  offers the latest scan for five minutes.
- The code box accepts a whole tag address.
- Fix: selected toggle chips are now visibly selected.

## 0.0.94

**Česky**

- **Čím se krmilo:** na kartě zvířete vedle grafu hmotnosti nový prstencový
  graf podílu krmiv (hlodavci, hmyz, zelenina…) s legendou. Jde přepnout
  období (30 dní / 90 dní / rok / vše) a režim *podáno* (všechna krmení)
  nebo *snědeno* (jen přijatá). Krmení čekající na potvrzení se nepočítá.

**English**

- **What it was fed:** a ring chart of the share of each food next to the
  weight chart, for 30 days, 90 days, a year or all of it, counting every feed
  offered or only those eaten. Feeds waiting to be confirmed are left out.

## 0.0.93

**Česky**

- **Vyřazená vejce:** na stránce snůšky jde zapsat vejce vyřazená během
  inkubace – kolik, kdy, proč (neoplozené, slug, plíseň, uhynulo ve vejci,
  jiný důvod) a poznámka. Oplozená vejce, která se ztratila, snižují počet
  „ještě se líhne“; slugy a neoplozená ne, protože mezi oplozenými nebyla.
- **Fotky snůšky:** na stránce snůšky jde vyfotit vejce přímo z mobilu.
  Fotka se uloží k samici (je vidět i v její galerii) a ukazuje se u snůšky.
- **Upozornění před líhnutím:** připomínka teď chodí týden a znovu dva dny
  před prvním možným dnem líhnutí (dříve jednou, tři dny předem).
  Migrace 0025.

**English**

- **Eggs taken out:** the clutch page records eggs removed during incubation –
  how many, when, why (infertile, slug, mould, died in the egg, other) and a
  note. Lost fertile eggs lower what is still to hatch; slugs and infertile
  eggs do not.
- **Clutch photos:** photos taken from the clutch page are kept with the female
  and shown on the clutch.
- **Hatch warnings:** a week and again two days before the window opens.
  Migration 0025.

## 0.0.92

**Česky**

- **Díly jako kusy:** díl údržby má nově značku, model, příkon (W), konec
  záruky a počet náhradních kusů na skladě. Vyplní se při přidání dílu nebo
  přes nové *Upravit* u každého dílu v úpravě místa. Karta místa i stránka
  Údržba to ukazují („ReptiEye UV 50 W · 55 W · záruka do 22. 10. 2027 ·
  1 náhradní“); prošlou záruku i to, že díl brzy dosluhuje a náhradní není
  (*Bez náhradního kusu: objednat*).
- **Celkové čištění:** nový druh údržby s intervalem. Zápis *Vyčištěno*
  spustí odpočet znovu, takže čištění terária chodí do připomínek jako
  každý jiný díl. Migrace 0024.

**English**

- **Parts as pieces:** a part has a brand, a model, its power, a warranty end
  and how many spares are on the shelf, set when it is added or with the new
  *Change* on each part. The place card and the upkeep screen show it, flag an
  expired warranty, and ask to order one when a part is due soon with no spare.
- **Thorough cleaning:** a new kind of upkeep with an interval; recording it
  as cleaned starts the countdown over. Migration 0024.

## 0.0.91

**Česky**

- **Karta zvířete (PDF):** v záhlaví karty zvířete tlačítko *Karta (PDF)*.
  Na A4 vytiskne celý záznam pro veterináře nebo kupce: druh, morf, pohlaví,
  původ, rodiče, CITES, umístění, graf a poslední vážení, délky, svleky
  (i neúplné s místy), zdravotní případy s průběhem a léky, karantény,
  posledních 20 krmení a poznámky. Prázdná sekce to řekne jednou větou.

**English**

- **Animal record (PDF):** a *Record (PDF)* button on the animal's page prints
  the whole record for a vet or a buyer: species, morph, sex, origin, parents,
  CITES, place, the weight chart and weighings, lengths, sheds, health cases
  with their course and medication, quarantines, the last 20 feeds and notes.

## 0.0.90

**Česky**

- **Zdravotní případy:** na kartě zvířete panel *Zdravotní případy*. Případ
  se založí pár slovy (stomatitida, roztoči…) a sbírá průběh: pozorováno,
  u veterináře, ošetřeno, kontrola – každé s datem. Uzavírá se výsledkem
  (vyléčeno, chronické…). Otevřené případy ukazuje čip v záhlaví karty.
- **Léčebný plán:** k případu jde přidat lék – dávka, po kolika dnech, od
  kdy, na kolik dní. Panel ukazuje „podáno 2 z 4 · další 3. 12.“, tlačítko
  *Podáno* zapíše dávku do průběhu a posune další termín; *Ukončit* léčbu
  zastaví. Uzavřením případu se běžící léčba zastaví.
- **Připomínky:** dávka na řadě přijde v ranním souhrnu (skupina Péče):
  „Podat Baytril 0,1 ml – Pecka (dnes)“. Migrace 0023.

**English**

- **Health cases:** the animal's page has a *Health cases* panel. A case is
  opened with a few words and collects its course – seen, vet visit, treated,
  follow-up check – each dated, and is closed with an outcome. Open cases show
  as a chip in the header.
- **Medication:** a case takes medication courses – dose, every how many days,
  from when, for how many days. The panel shows "2 of 4 given · next 3 Dec";
  *Given* records a dose and moves the next one, *Stop* ends the course.
  Closing a case stops its courses.
- **Reminders:** a dose due is in the morning summary under Care. Migration
  0023.

## 0.0.89

**Česky**

- **Karanténa jako období:** na kartě zvířete je panel *Karantény* – od kdy,
  na kolik dní, proč (nové zvíře, výstava, roztoči…). Běžící karanténa má
  v záhlaví karty čip *V karanténě*, panel ukazuje, kolik dní běží a do kdy
  má trvat, a jde ji ukončit k datu. Předchozí karantény zůstávají v historii.
- **Připomínky – Péče:** nová skupina připomínek. Upozorní, když karanténě
  vyprší plánovaná délka, a na krmení, které čeká na potvrzení. Chodí
  v ranním souhrnu notifikací Home Assistantu. Migrace 0022.

**English**

- **Quarantine as a period:** the animal's page has a *Quarantine periods*
  panel – from when, for how many days, why. A running quarantine shows an
  *In quarantine* chip in the header and how long it has run and is planned to
  run; it ends on a chosen day and stays in the history.
- **Reminders – Care:** a new group that reports a quarantine past its planned
  length and feeds waiting to be confirmed, in the morning summary. Migration
  0022.

## 0.0.88

**Česky**

- **Nakrmit všechny:** na kartě terária s více obyvateli a na kartě racku je
  formulář, který jedním zápisem nakrmí všechny – každé zvíře dostane vlastní
  běžné krmení (počet je na kus, ze zásoby se odečte za každé zvíře).
  Výsledek: všemi snědeno / nechat v boxu a potvrdit později / nikým.
  Zvíře, jehož druh dané krmivo nežere, se přeskočí a ostatní se nakrmí;
  prodaná a uhynulá zvířata se vynechají.

**English**

- **Feed everyone:** a place with several residents and every rack has a form
  that feeds them all at once – each animal gets an ordinary feed of its own
  (the count is per animal, and the stock is reduced for each). Taken by
  everyone, left in to confirm later, or by nobody. An animal whose species
  does not eat it is left out and the rest are fed; sold and deceased animals
  are skipped.

## 0.0.87

**Česky**

- **Nabídnuto → potvrdit:** nové tlačítko *Nabídnuto* (v rychlém zápisu
  i v kolečku krmení na přehledu) zapíše kořist nechanou v boxu přes noc.
  Dokud se nepotvrdí, nepočítá se jako krmení ani jako odmítnutí a zvíře
  zmizí z „Ke krmení“ do bloku *Čeká na potvrzení*. Ráno jedním klepnutím
  *Snědl* / *Odmítl*. Den krmení zůstává den nabídnutí.
- **Částečně snědeno:** u počítaného krmiva (hmyz) jde zadat, kolik z
  nabídnutých snědl (*Částečně*, nebo v podrobném formuláři *Z toho snědl*).
  0 = odmítnutí, vše = celé krmení. Zbytek ze zásoby jde rovnou vrátit
  (*Zbytek zpět do zásoby*).
- Vrácení do zásoby nově umí i odmítnutý hmyz (dosud jen živí hlodavci).

**English**

- **Offered → confirm:** a new *Offered* button (quick log and the feeding
  round) records prey left in overnight. Until confirmed it is neither a meal
  nor a refusal, and the animal moves from "To feed" to *Waiting to be
  confirmed*; in the morning one tap says *Eaten* or *Refused*. The feed keeps
  the day it was offered.
- **Partly eaten:** counted food can record how many were eaten. None is a
  refusal, all a whole meal; what was left can go straight back to the stock.
- Refused insects can be put back as well, not only live rodents.

## 0.0.86

**Česky**

- **Svlek jako průběh:** nové tlačítko *Modré oči* zapíše začátek modré fáze.
  Karta zvířete pak ukazuje „Modrá fáze · n dní“, dokud se nezapíše svlek.
- **Neúplný svlek:** v *Něco jiného* jde zaškrtnout, kde svlek zůstal
  (oční štítky, špička ocasu, kusy na těle). Dlaždice posledního svleku pak
  svítí, vypíše místa a vedle ukáže aktuální vlhkost místa z Home Assistantu
  (a jestli je pod cílem), jinak radí vlhkost zkontrolovat.

**English**

- **Shed as a process:** a new *Blue eyes* button records the start of the
  blue phase; the animal's page shows "Blue phase · n days" until the shed.
- **Incomplete shed:** *Something else* records where the shed stayed on (eye
  caps, tail tip, patches). The last-shed tile is then highlighted, names the
  places and shows the place's humidity from Home Assistant, or asks to check
  it.

## 0.0.85

**Česky**

- **Délka těla (SVL):** u délky jde zvolit, jak se měřilo – celková délka,
  délka těla od čenichu ke kloace (SVL), u želv délka krunýře, nebo jiná.
  Velikost místa se dál počítá jen z celkové délky nebo krunýře; SVL ani
  „jiná“ ji nezmenší.

**English**

- **Snout-vent length:** a length says how it was measured – total length,
  snout-vent length (SVL), carapace length for chelonians, or other. The size
  of a place is still worked out only from a total or carapace length, so an
  SVL never shrinks it.

## 0.0.84

**Česky**

- **Mix velikostí:** cvrčci mají velikost *Mix*, takže 1 l mixu se zapíše
  jako jeden řádek (u cvrčka domácího ≈ 1500 ks/l, upravitelné v Kusů v litru).
- **Mix jako záloha:** velikost pod prahem si dobere z mixu, co jí chybí.
  Každý kus mixu se počítá jen jednou, od nejmenší velikosti. Když mix
  schodek pokryje, ukáže se „Kryje mix“ místo „Dochází“ a Home Assistant
  ani připomínky nehlásí nízký stav.
- **Roztřídit mix:** na kartě kolonie se zapíše, kolik se z mixu přebralo do
  jedné velikosti (kusy nebo litry té velikosti). Stejný počet odejde z mixu.

**English**

- **Mixed sizes:** crickets have a *Mixed sizes* size, so a litre of a mix is
  one line (≈ 1500 a litre for the house cricket, to be corrected under Pieces
  in a litre).
- **The mix as a backup:** a size under its threshold draws what it lacks from
  the mix, each animal counted once, smallest size first. Where the mix makes
  up the rest, the size reads "Covered by the mix" instead of "Running low",
  and neither Home Assistant nor the reminders report it.
- **Sorting the mix:** the colony card writes down how many were sorted out of
  the mix into one size, by count or by that size's litre; the same count
  leaves the mix.

## 0.0.83

**Česky**

- **Krmný hmyz na litry:** nákup, sklizeň, inventura i úhyn jdou zadat
  v litrech – u formuláře je volba *koupeno na litry / koupeno na kusy*.
  Při litrech se hned ukáže odhad počtu kusů a uloží se přepočtený počet
  i zadaný objem. Sklad, dávky a staré dávky ukazují vedle kusů i ≈ litry.
- **Kusů v litru:** na stránce zásob (Kusů v litru) jde u každé velikosti
  hmyzu nastavit, kolik kusů je v 1 l u tvého dodavatele. Katalog dodává
  výchozí hodnoty pro cvrčka domácího: dospělí ≈ 1000, střední ≈ 2000,
  malí ≈ 5000, mikro ≈ 15 000 ks/l.
- **Cena celkem:** nákup se zapisuje cenou za celou dávku. Cena za kus se
  ukládala na dvě desetinná místa, takže litr za 395 Kč by se v nákladech
  zaokrouhlil na 400 Kč.

**English**

- **Feeders by the litre:** purchases, harvests, counts and losses can be
  entered in litres, with a *bought by the litre / bought by the piece* choice
  on the form. A volume shows its estimated count at once, and both the count
  and the volume entered are stored. The stock, the batches and the old-batch
  warning show ≈ litres next to the count.
- **Pieces in a litre:** each insect size can be given how many fill a litre
  at your supplier, on the stock screen. The catalogue ships figures for the
  house cricket: adults ≈ 1000, mediums ≈ 2000, smalls ≈ 5000, hatchlings
  ≈ 15,000 a litre.
- **Total price:** a purchase is written down with what the whole batch cost.
  A price each was kept to two decimal places, so a litre at 395 came back in
  the costs as 400.

## 0.0.82

**Česky**

- **Den a noc podle světla:** když je k místu přiřazené světlo, měření se
  porovnává s denním pásmem, dokud světlo svítí, a s nočním, když je zhasnuté.
  Večer po zhasnutí tak HerpKeeper upozorní na teplotu, která by ve dne prošla.
  Bez světla (nebo když ho Home Assistant nezná) platí dál celý rozsah den + noc.
- **Úprava okruhů:** nová stránka Umístění → Okruhy. Okruh jde přejmenovat,
  přesunout ke skříni nebo racku, změnit příkon, jistič, bimetal, tepelnou
  pojistku a poznámku, přidat i odebrat. Popis umístění okruhy jen přidává,
  takže změny zapojení šly dřív zapsat jen ručně do databáze.

**English**

- **Day and night by the light:** when a light is attached to a place, readings
  are judged against the day range while it is on and the night range while it
  is off. Without a light, or one Home Assistant cannot read, the whole day and
  night range still applies.
- **Editing circuits:** a new Housing → Circuits page changes a circuit's code,
  label, kind, cabinet or rack, rated power, breaker, bimetal, thermal fuse and
  notes, and adds or removes circuits. The housing description only adds, so
  rewiring could not be recorded before.

## 0.0.81

**Česky**

- **Víc zvířat v jednom místě:** terárium, želvárium i box v racku ukazují
  všechny obyvatele, ne jen prvního. Karta místa vypíše každé zvíře zvlášť
  (s vlastní kontrolou velikosti místa), přehled skříně, výkres i rack
  vypíšou jména oddělená čárkou.

**English**

- **Several animals in one place:** a terrarium, a tortoise table or a rack box
  shows everyone living there, not only the first. The place card lists each
  animal with its own size check; the cabinet overview, the drawings and the
  rack join the names with commas.

## 0.0.80

**Česky**

- Adresy stylů a skriptů nesou číslo verze. Prohlížeč ani aplikace Home
  Assistant v telefonu už po aktualizaci nekreslí nové stránky se starým
  stylem a není potřeba mazat mezipaměť uživatelského rozhraní.

**English**

- Stylesheet and script addresses carry the version, so neither a browser nor
  the Home Assistant phone app draws new pages with an old stylesheet after an
  update, and the frontend cache no longer needs resetting.

## 0.0.79

**Česky**

- **Paleta Jarvis:** třetí paleta vzhledu, vždy tmavá, s azurovými akcenty,
  skleněnými kartami s azurovým okrajem a nadpisy v kapitálkách, jako
  dashboardy Home Assistantu v motivu Jarvis. Volí se v možnostech doplňku
  (`palette: jarvis`) nebo každý sám v Další → Vzhled.
- **Zpět na dashboard:** otevřený z Home Assistantu má panel na každé stránce
  vlevo nahoře tlačítko zpět a přehled začíná dlaždicí Home Assistant.
  Přepnou na dashboard bez nového načítání Home Assistantu. Kam vedou, určuje
  nová volba `dashboard_path`; prázdná = výchozí dashboard přihlášeného.

**English**

- **Jarvis palette:** a third palette, always dark, with cyan accents, glass
  cards with a cyan rim and headings in capitals, like dashboards in the
  Jarvis Home Assistant theme. Chosen in the add-on's options
  (`palette: jarvis`) or by each keeper under More → Look.
- **Back to the dashboard:** opened from Home Assistant, every page has a way
  back at the top left and the overview starts with a Home Assistant tile.
  They switch to the dashboard without reloading Home Assistant. The new
  option `dashboard_path` says where; empty = the signed-in user's default.

## 0.0.78

**Česky**

- **Katalog 3.1.2:** Desert Ghost, Cinnamon, Enchi a Trick mají druhý zdroj
  (World of Ball Pythons), takže na jejich kartě už nesvítí „Jediný zdroj“.
  Jednozdrojových genů je 86.

**English**

- **Catalogue 3.1.2:** Desert Ghost, Cinnamon, Enchi and Trick have a second
  source (World of Ball Pythons), so their cards no longer say "One source".
  86 genes stand on one source.

## 0.0.77

**Česky**

- Oprava češtiny u varování neověřené linie (z T44a). Místo „Desert Ghost
  samice není ověřený“ teď stojí „Linie Desert Ghost u samice není ověřená
  testem DNA ani papíry od chovatele“. Stejně je opravené varování u samce
  i u obou rodičů.

**English**

- The Czech wording of the unverified-line warnings (from T44a) is corrected.
  It now says that the line is what is not verified, in the line's gender.
  The male's and the both-parents warnings are fixed the same way.

## 0.0.76

**Česky**

- **Release hlídá katalog proti předchozímu vydání.** Úloha `release` stáhne
  balíček katalogu z releasu s nejvyšší verzí pod tagem a sestaví nový
  s `--previous`. Release se zastaví a jmenuje důvod, když:
  - zmizel klíč, který předchozí vydání zveřejnilo;
  - verze katalogu šla dolů nebo se změnil formát bez nové MAJOR;
  - se v balíčku cokoli změnilo pod stejnou verzí (data, obrázky, README,
    CHANGELOG nebo zápis JSON);
  - verze nemá oddíl v `catalogue/CHANGELOG.md`.

  Jméno balíčku tak vždy znamená jeden soubor.
- `scripts/build-catalogue-bundle.sh` bere volitelně cestu k předchozímu
  balíčku. Nový `scripts/previous-catalogue-bundle.sh` ho najde a stáhne.
- **Katalog 3.1.1:** jen README popisuje novou kontrolu. I to je změna souboru
  v balíčku, takže potřebuje novou verzi.

**English**

- **A release checks the catalogue against the previous edition.** The
  `release` job downloads the catalogue bundle of the release with the highest
  version below the tag and builds the new one with `--previous`. The release
  stops, naming the reason, when:
  - a key the previous edition published is gone;
  - the catalogue's version went back, or its format changed without a new
    MAJOR;
  - anything in the bundle changed under the same version (data, pictures,
    README, changelog or the way the JSON is written);
  - the version has no section in `catalogue/CHANGELOG.md`.

  A bundle's name therefore always means one file.
- `scripts/build-catalogue-bundle.sh` takes an optional path to the previous
  bundle; the new `scripts/previous-catalogue-bundle.sh` finds and downloads
  it.
- **Catalogue 3.1.1:** only the README, describing the new check. That too is
  a change to a file in the bundle, so it needs a new version.

## 0.0.75

**Česky**

- **Karta genu** (Katalog → Geny): dědičnost, komplex a jeho ostatní alely,
  pojmenované kombinace a hlášení u genotypů s jistotou a zdroji. Dál linie
  a jejich slučitelnost, geny prodávané pod stejným jménem (axanthic), kdo gen
  poprvé vyprodukoval a kdy, další jména a zdroje. Gen s jediným zdrojem to
  má vidět. Karta ukáže i tvoje zvířata, která gen nesou, a odkaz do Morphpedie
  (texty ani obrázky se nekopírují). Seznam genů druhu hledá ve jménu, zkratce,
  linii i aliasu.
- **Sporná genetika Desert Ghostu** je na kartě jako sporná: Eagle Reptiles
  (DGa + DGb) proti RGI (DgC), se zdroji. Kalkulátor ho dál kříží jako jeden
  recesivní gen.
- **Aliasy:** gen najdeš i podle jména, pod kterým se prodává. Black Axanthic
  je Axanthic (TSK), Axanthic (NERD) je Axanthic (VPI) a Bell Line DG je Desert
  Ghost, linie Bell. Celkem 63 jmen. Samotné „NERD“ alias není, je to i linie
  Desert Ghostu.
- **Našeptávač ve formuláři zvířete:** nad každým genem je pole, které při psaní
  nabízí geny podle jména, zkratky, linie i aliasu. Výběr linie nebo aliasu
  s linií vyplní i linii. Stažené geny nenabízí. Bez JavaScriptu zůstává výběr
  ze seznamu.
- Gen na kartě zvířete odkazuje na svou kartu a karta druhu má odkaz na jeho
  geny.
- **Katalog 3.1.0:** aliasy jako záznamy s klíčem a nové pole genu `dispute`.
  Alias, který by ukazoval na dva geny, katalog odmítne.
- Schéma: migrace 0020 (tabulka `gene_alias`, u genu `dispute_i18n`
  a `dispute_sources`). Jde vrátit.

**English**

- **A card for every gene** (Catalogue → Genes): its inheritance, its complex
  and the other alleles of it, the pairs the hobby names, and what is reported
  for genotypes with it, with how firmly and the sources. Then its lines and
  which of them are compatible, the genes sold under the same name (the
  axanthics), who first produced it and when, its other names and its sources.
  A gene with a single source shows it. The card also lists your animals that
  carry the gene and links to its Morphpedia page (no text or picture is
  copied). A species' list of genes finds a gene by name, abbreviation, line
  or alias.
- **The disputed genetics of Desert Ghost** shows as disputed on its card:
  Eagle Reptiles (DGa + DGb) against RGI (DgC), with sources. The calculator
  still crosses it as one recessive gene.
- **Aliases:** a gene is also found by the name it is sold under. Black
  Axanthic is Axanthic (TSK), Axanthic (NERD) is Axanthic (VPI), and Bell Line
  DG is Desert Ghost of the Bell line. 63 names in all. NERD alone is not an
  alias, because it is also a line of Desert Ghost.
- **Suggestions on the animal form:** above each gene is a field that offers
  genes as you type, by name, abbreviation, line or alias. Picking a line, or
  an alias that names one, fills in the line too. Withdrawn genes are not
  offered. Without JavaScript the select works as before.
- A gene on an animal's card links to its card, and a species' card links to
  its genes.
- **Catalogue 3.1.0:** aliases as keyed records and a new gene field,
  `dispute`. A catalogue in which an alias could mean two genes is refused.
- Schema: migration 0020 (the `gene_alias` table; `dispute_i18n` and
  `dispute_sources` on a gene). It can be reverted.

## 0.0.74

**Česky**

- **Genetika krajty královské v plné šíři: 217 genů** z Morphpedie, u každého
  dědičnost, kdo ho poprvé vyprodukoval a kdy, a zdroje. Kde dědičnost
  potvrzuje i World of Ball Pythons, má gen dva zdroje; 90 genů má zatím jen
  jeden a je to u nich vidět ve zdrojích. Vynechané jsou věci, které nejsou
  jeden gen (Normal, Paradox, polygenní linie, lokalita Volta, pohlavně vázaný
  RECO), a duplicity (Black Axanthic = Axanthic (TSK), Enhancer je linie Desert
  Ghostu).
- **Alelické komplexy jako záznamy katalogu:** BEL, 8 Ball, Super Stripe
  (EDNRB2), Spider, Fire (BlkEL), Albino (TYR), Clown, Mahogany, Ultramel
  (TYRP1) a Monsoon. Kalkulátor kříží alely jednoho komplexu jako jeden lokus:
  Spider Woma × normál dá 50 % Spider a 50 % Woma, nikdy oboje ani nic.
  Libovolné dvě alely BEL dají **BEL** (Lesser × Phantom), pojmenovaná dvojice
  vyhrává (Mojave × Mystic = Mystic Potion). Dvě recesivní alely jednoho
  komplexu jsou vizuál (Albino × Candy = Candino).
- **Opravy:** Spider, Champagne a Woma jsou neúplně dominantní alely spider
  komplexu, Woma a Hidden Gene Woma do něj patří. **Powerball není gen**, je to
  Super Spotnose: gen je stažený a zvíře zapsané jako Powerball se migrací
  zapíše jako Super Spotnose. Cinnamon s Black Pastelem je **8 Ball**, ne Super
  Cinnamon. 45 pojmenovaných kombinací se zdroji.
- **Co se hlásí u genotypů (30 záznamů):** hlášeno jako letální (Super Spider,
  Super Champagne, Spider × Champagne, Pearl, Spider × Sable), vady (8 Ball
  a jeho supery, oči Super Lesser a Lesser Piebald…), wobble, plodnost (samice
  Desert, Caramel Albino) a poznámky. Každý záznam má jistotu a zdroje.
  **Kalkulátor nic neodebírá:** výsledky označí, pod tabulkou vypíše, kolik
  procent snůšky se kterého hlášení týká, s textem a odkazy. Samice Desert se
  ukáže už na páru i v kalkulátoru; pár s ní se po založení otevře na detailu
  a na přehledu sezóny má „!“.
- Karta zvířete ukáže, co se hlásí u jeho genotypu. Výběr genu je abecedně
  a stažené geny nenabízí. Název morfu má v každé části abecední pořadí, takže
  vypadá stejně v každé instalaci.
- Formulář zvířete hlídá nejvýš dvě kopie na komplex i u recesivů (vizuál
  a het dvou alel téhož komplexu se odmítne).
- **Katalog 3.0.0** (formát 3): nové soubory `gene_complexes.yaml`
  a `combo_warnings.yaml`, gen odkazuje na komplex kódem. Sloupce `wobble`,
  `super_wobble` a `warning` u genu nahradily hlášení u genotypů.
- Schéma: migrace 0019 (tabulky `gene_complex` a `combo_warning`, u genu
  `complex_id`, původce, rok, zdroje a stažení, u kombinace zdroje). Komplexy
  z textového sloupce převede na záznamy, varování vlastních genů zachová
  a jde vrátit.

**English**

- **Ball python genetics in full: 217 genes** from Morphpedia, each with its
  inheritance, who first produced it and when, and its sources. Where World of
  Ball Pythons gives the same inheritance, the gene has two sources; 90 genes
  have only one so far, and their sources show it. Left out are things that
  are not one gene (Normal, Paradox, polygenic lines, the Volta locality, the
  sex-linked RECO) and duplicates (Black Axanthic is Axanthic (TSK), Enhancer
  is a line of Desert Ghost).
- **Allelic complexes as catalogue records:** BEL, 8 Ball, Super Stripe
  (EDNRB2), Spider, Fire (BlkEL), Albino (TYR), Clown, Mahogany, Ultramel
  (TYRP1) and Monsoon. The calculator crosses the alleles of one complex as one
  locus: Spider Woma by a normal gives 50 % Spider and 50 % Woma, never both or
  neither. Any two BEL alleles make a **BEL** (Lesser by Phantom), and a named
  pair wins (Mojave by Mystic is a Mystic Potion). Two recessive alleles of one
  complex are a visual (Albino by Candy is a Candino).
- **Corrections:** Spider, Champagne and Woma are incomplete dominant alleles
  of the spider complex, and Woma and Hidden Gene Woma belong to it.
  **Powerball is not a gene**, it is Super Spotnose: the gene is withdrawn and
  an animal recorded as Powerball is recorded as Super Spotnose by the
  migration. Cinnamon with Black Pastel is the **8 Ball**, not Super Cinnamon.
  45 named combinations with their sources.
- **What is reported about genotypes (30 records):** reported lethal (Super
  Spider, Super Champagne, Spider by Champagne, Pearl, Spider by Sable),
  defects (the 8 Ball and its supers, the eyes of Super Lesser and Lesser
  Piebald…), wobble, fertility (Desert and Caramel Albino females) and notes.
  Each has its confidence and sources. **The calculator removes nothing:** it
  marks the outcomes and, below the table, lists what share of the clutch each
  report concerns, with its text and links. A Desert female is flagged on the
  pairing and in the calculator; a pairing with one opens on its detail when
  created and has a "!" on the season screen.
- The animal page shows what is reported for its genotype. The gene picker is
  alphabetical and does not offer withdrawn genes. Each part of a morph name
  is in alphabetical order, so it reads the same in every install.
- The animal form allows at most two copies per complex for recessives too (a
  visual and a het of two alleles of one complex are refused).
- **Catalogue 3.0.0** (format 3): new files `gene_complexes.yaml` and
  `combo_warnings.yaml`, and a gene names its complex by code. The `wobble`,
  `super_wobble` and `warning` fields of a gene are replaced by the reports on
  genotypes.
- Schema: migration 0019 (tables `gene_complex` and `combo_warning`; on a gene
  `complex_id`, producer, year, sources and withdrawal; on a combination its
  sources). It turns the free-text complexes into records, keeps the warnings
  of your own genes, and can be undone.

## 0.0.73

**Česky**

- **Příprava na synchronizaci s webem a mobilem.** Nic se zatím nesynchronizuje
  a na obrazovkách se nic nemění. Každý záznam, který jednou poputuje mezi
  zařízeními, ale dostal identitu, která platí i mimo tuhle databázi:
  - Řádky katalogu mají **klíč** (`python_regius.desert_ghost`), stejný
    v každé instalaci. Seed podle něj řádky hledá. Pořadí v souborech katalogu
    nehraje roli a přejmenování genu nebo linie v katalogu už nevytvoří
    duplikát.
  - Všechno, co zapíšeš ty, i řádky katalogu mají **`sync_id`** (UUID). Nemění
    se, přežije zálohu, export i jeho návrat a nikde ho neuvidíš.
- Každá tabulka je zařazená jako katalog, synchronizovaná, nebo jen místní.
  Test hlídá, aby žádná nová nezůstala nezařazená.
- **Katalog 2.0.0** (formát 2): geny a linie mají kód a odkazuje se na ně
  kódem, ne jménem. Údaje se nezměnily. Katalog s chybějícím, zdvojeným nebo
  chybně zapsaným klíčem nebo s odkazem nikam se nenačte a chyba jmenuje
  soubor i záznam.
- Opakovaný seed při startu je asi osmkrát rychlejší, protože každou tabulku
  katalogu přečte jednou.
- Schéma: migrace 0018 doplní klíče a `sync_id` stávajícím řádkům, data
  zůstávají. Migrace teď běží s vypnutou kontrolou cizích klíčů a na konci
  `foreign_key_check` odmítne jakoukoli vazbu, která nikam nevede. Zpět jde
  migrace vrátit.

**English**

- **Groundwork for syncing with a web and a phone app.** Nothing is synced yet
  and no screen changes. Every record that will one day travel between devices
  now has an identity that holds beyond this database:
  - Catalogue rows have a **key** (`python_regius.desert_ghost`), the same in
    every install. The seed finds rows by it. The order of the catalogue files
    no longer matters, and renaming a gene or a line in the catalogue no
    longer makes a duplicate.
  - Everything you record, and the catalogue's rows, have a **`sync_id`** (a
    UUID). It never changes, survives a backup, an export and bringing it
    back, and is never shown.
- Every table is placed as catalogue, synced or local only, and a test makes
  sure no new table is left unplaced.
- **Catalogue 2.0.0** (format 2): genes and lines have a code and are referred
  to by it, not by name. The data itself is unchanged. A catalogue with a key
  that is missing, repeated, malformed or pointing nowhere is not loaded, and
  the error names the file and the record.
- Seeding again at start is about eight times faster: each catalogue table is
  read once.
- Schema: migration 0018 gives existing rows their keys and sync ids, and
  keeps the data. Migrations now run with foreign keys unchecked and finish
  with `foreign_key_check`, which refuses any link that leads nowhere. The
  migration can be undone.

## 0.0.72

**Česky**

- **Linie genu: Desert Ghost a axanthic.** Pod jedním jménem se prodává víc
  kmenů. U genu zvířete je nově políčko **Linie** (Bell, Enhancer, NERD) a
  **Linie ověřená** (test DNA nebo papíry od chovatele). Katalog 1.2.0 zná,
  které dvojice linií chovatelé uvádějí jako jeden gen; dvojice, která
  v katalogu není, se bere jako neznámo, že jsou slučitelné.
- **Kalkulátor.** Dvě linie, o nichž není známo, že jsou jeden gen, počítá
  jako dva geny: dvě vizuální zvířata různých linií dají dvojité hety a žádný
  vizuál. Nezapsaná linie lokus nerozdělí, výpočet zůstává jako dřív a
  kalkulátor k tomu napíše varování. Totéž je vidět na stránce páru; pár,
  u něhož je něco sporné, se po založení otevře na výčtu pochybností a na
  přehledu sezóny má „!“.
- **Axanthic.** VPI, TSK, MJ a Jolliff jsou čtyři samostatné geny (přibyly MJ
  a Jolliff). Když rodiče nesou dva různé, pár se o tom dozví.
- Poctivě k důkazům: genetika Desert Ghost je mezi chovateli sporná a žádná
  dvojice linií není prokázaná testem; kalkulátor proto při nezapsané nebo
  neověřené linii varuje, místo aby tvrdil jistotu.
- Schéma: migrace 0017 (`gene_line`, `gene_line_compatible`,
  `gene.line_group`, `animal_gene.line_id` a `line_verified`). Data zvířat
  zůstávají, zpět jde migrace vrátit.

**English**

- **Lines of a gene: Desert Ghost and axanthic.** One name is sold for more
  than one strain. An animal's gene now has a **Line** (Bell, Enhancer,
  NERD) and **Line verified** (a DNA test or the breeder's paperwork). The
  1.2.0 catalogue knows which pairs of lines breeders report as one gene; a
  pair that is not in the catalogue is taken as not known to be compatible.
- **The calculator.** Two lines that are not known to be one gene are
  counted as two genes: two visual animals of different lines give double
  hets and no visual. A line that is not recorded does not split the locus,
  so the result stays as before, and the calculator says so in a warning.
  The same shows on a pair's page; a pair with something in doubt opens on
  the list of what is in doubt after it is created and is marked "!" in the
  season.
- **Axanthic.** VPI, TSK, MJ and Jolliff are four separate genes (MJ and
  Jolliff are new). When the parents carry two different ones, the pair is
  told so.
- Honest about the evidence: the genetics of Desert Ghost is disputed among
  breeders and no pair of lines is proved by a test, so the calculator
  warns about an unrecorded or unverified line instead of claiming certainty.
- Schema: migration 0017 (`gene_line`, `gene_line_compatible`,
  `gene.line_group`, `animal_gene.line_id` and `line_verified`). Animal data
  stays, and the migration can be taken back.

## 0.0.71

**Česky**

- **Balíček katalogu u každého vydání.** Při každém tagu `v*` GitHub nově
  založí vydání (release) a přiloží k němu `herpkeeper-catalogue-<verze>.zip`:
  katalog jako jeden JSON, původní YAML a obrázky, pro aplikace mimo doplněk.
  Verze v názvu je verze katalogu, ne doplňku. Zip se sestavuje ve stejném
  obrazu, v jakém běží doplněk, aby z téhož katalogu vyšel vždy tentýž
  soubor; kontrolní součet SHA-256 je v textu vydání. Text vydání je
  záznam změn doplňku.
- Pro chovatele se nic nemění.

**English**

- **The catalogue bundle with every release.** Each tag `v*` now creates a
  GitHub release and attaches `herpkeeper-catalogue-<version>.zip` to it:
  the catalogue as one JSON file, the original YAML and the pictures, for
  apps other than the add-on. The version in the name is the catalogue's,
  not the add-on's. The zip is built in the same image the add-on runs in,
  so the same catalogue always gives the same file; its SHA-256 is in the
  release text. The release text is the add-on's changelog entry.
- Nothing changes for the keeper.

## 0.0.70

**Česky**

- **Když panel nevidí člověk, který není správce.** Home Assistant si
  panel zaregistruje jednou a drží ho takový, jaký byl. Komu po
  instalaci nebo aktualizaci HerpKeeper v bočním panelu chybí, tomu
  pomůže na stránce doplňku vypnout a zapnout **Zobrazit v postranním
  panelu** a restartovat Home Assistant Core. Postup je v dokumentaci.
- Jinak se pro chovatele nic nemění. Testy doplňku doběhnou zhruba za
  třetinu času a s desetinou paměti, takže další vydání půjdou rychleji.

**English**

- **When someone who is not an administrator cannot see the panel.**
  Home Assistant registers the panel once and keeps it as it was. If
  HerpKeeper is missing from someone's sidebar after an install or an
  update, turn **Show in sidebar** off and on again on the add-on's page
  and restart Home Assistant Core. The documentation says so.
- Nothing else changes for the keeper. The add-on's tests run in about
  a third of the time and a tenth of the memory, so the next releases
  come sooner.

## 0.0.69

**Česky**

- **24 nových druhů v katalogu, celkem 45.** Hadi: heterodon nosatý,
  Lampropeltis triangulum campbelli, hroznýšovec duhový, krajta
  kobercová a krajta Childrenova. Ještěři: gekončík africký, Phelsuma
  grandis, chameleon pardálí, varan ostnoocasý a Uromastyx geyri. Želva
  klapavka obecná, žáby kuňka východní a Dendrobates tinctorius.
  Bezobratlí: Brachypelma hamorii, sklípkan barvoměnný, veleštír
  obrovský, achatina žravá a strašilka australská. Každý druh má
  chovatelský list v obou jazycích, cílové teplo a vlhkost, podlahu,
  jídelníček, podklady a zdroje.
- **Drobní savci chovaní v kleci.** Nová skupina **Drobný savec**:
  pískomil mongolský, křeček zlatý, osmák degu, činčila vlnatá, morče
  a ježek bělobřichý. Psi, kočky ani ptáci v katalogu nejsou. Savec se
  na kartě neptá, jestli se svléká. Jídelníček má novou skupinu potravy
  **Semena a zrní**.
- **Vitamin C pro morče.** Doplňky mají nové téma **Vitamin C**. Morče
  ho dostává každý den, s dávkou pro mláďata, dospělce a březí samice.
  Karta doplňku Vitamin C pro morčata k němu teď patří a ukazuje ho jen
  morčeti, protože ostatní savci si ho vytvoří sami.
- **Právní status podle úředních zdrojů.** Sklípkan barvoměnný je
  v příloze III CITES a v příloze C EU. U činčily katalog vysvětluje, že
  domestikovaná forma pod nařízení nespadá. Ježek, strašilka a achatina
  nejsou zapsaní nikde.
- Katalog má verzi 1.1.0.
- **Fotky nových druhů.** 23 druhů má fotku z pozorování na
  iNaturalistu, volnou pod CC0 nebo CC BY 4.0; licenci jsme ověřili
  u každé fotky v GBIF. Lampropeltis triangulum campbelli fotku mít
  nebude: žádná volná z jeho areálu neexistuje.

**English**

- **24 more species in the catalogue, 45 in all.** Snakes: western
  hognose, Pueblan milk snake, Brazilian rainbow boa, carpet python and
  Children's python. Lizards: African fat-tailed gecko, giant day gecko,
  panther chameleon, ackie monitor and Geyr's spiny-tailed lizard. The
  common musk turtle, the oriental fire-bellied toad and the dyeing
  poison frog. Invertebrates: Mexican red-knee tarantula, Antilles
  pinktoe tarantula, emperor scorpion, giant African land snail and
  giant prickly stick insect. Each has a care sheet in both languages,
  target warmth and humidity, a floor size, a menu, rated substrates and
  its sources.
- **Small mammals kept in a cage.** A new group, **Small mammal**:
  Mongolian gerbil, Syrian hamster, degu, chinchilla, guinea pig and
  African pygmy hedgehog. No dogs, cats or birds. A mammal's card does
  not ask whether it sheds. Menus have a new food group, **Seeds and
  grain**.
- **Vitamin C for the guinea pig.** Supplements have a new topic,
  **Vitamin C**. The guinea pig is given it every day, with doses for
  the young, adults and pregnant sows. The Vitamin C for guinea pigs
  card now belongs to it and is shown to the guinea pig alone, since the
  other mammals make their own.
- **Legal status from official sources.** The Antilles pinktoe is in
  CITES Appendix III and EU Annex C. For the chinchilla, the catalogue
  explains that the domesticated form is not subject to the Regulation.
  The hedgehog, the stick insect and the snail are not listed anywhere.
- The catalogue is at version 1.1.0.
- **Photographs of the new species.** 23 of them have a photograph from
  an iNaturalist observation, free under CC0 or CC BY 4.0; the licence
  was checked on each picture in GBIF. The Pueblan milk snake will have
  none: no free picture from its range exists.

## 0.0.68

**Česky**

- **Katalog jako samostatný verzovaný balíček.** Druhy, krmná zvířata,
  rostliny, substráty, směsi, karty doplňků a všechny fotky a kresby
  jsou teď v samostatné složce `herpkeeper/catalogue` s vlastním
  manifestem, verzí a změnovým logem. Katalog má verzi 1.0.0 a licenci
  Apache-2.0; fotky si nechávají vlastní licence. Stejný katalog tak
  mohou používat i jiné aplikace, například budoucí web nebo mobil.
- **Kontrola při startu.** Add-on katalog před načtením zkontroluje
  podle manifestu: neznámý formát, chybějící soubor nebo soubor navíc
  zastaví seed dřív, než se cokoli zapíše.
- **Balíček pro jiné aplikace.** Příkaz `python -m app.catalogue_bundle`
  vytvoří `herpkeeper-catalogue-<verze>.zip`: celý katalog v jednom
  `catalogue.json`, původní YAML a obrázky. Ze stejného katalogu vznikne
  vždy bajtově stejný soubor.
- **Verze katalogu na obrazovce.** Verzi ukazuje stránka Katalog i Tvoje
  data a export si ji zapíše do svého manifestu.

**English**

- **The catalogue as a versioned package of its own.** Species, feeder
  animals, plants, substrates, mixes, supplement cards and all
  photographs and drawings now live in their own folder,
  `herpkeeper/catalogue`, with a manifest, a version and a changelog.
  The catalogue is at version 1.0.0 under the Apache-2.0 licence; the
  photographs keep their own licences. Other apps, such as a future web
  or phone app, can use the same catalogue.
- **Checked at start.** The add-on checks the catalogue against its
  manifest before loading it: an unknown format, a missing file or an
  extra one stops the seed before anything is written.
- **A bundle for other apps.** `python -m app.catalogue_bundle` writes
  `herpkeeper-catalogue-<version>.zip`: the whole catalogue in one
  `catalogue.json`, with the original YAML and the pictures. The same
  catalogue always gives the same bytes.
- **The catalogue version on screen.** The Catalogue page and Your data
  show the version, and an export writes it into its manifest.

## 0.0.67

**Česky**

- **Panel vidí celá domácnost.** HerpKeeper se v bočním panelu Home
  Assistantu ukáže každému uživateli, ne jen správcům. Rodinný chov
  krmí, váží a uklízí víc lidí. Každý může v panelu všechno a u toho,
  co zapíše, je jeho jméno: krmení, vážení nebo svlek na časové ose
  zvířete a pohyb zásob u chovu krmiva. Návrat exportu přijme jen
  instalace bez vlastních záznamů, takže evidenci tak nikdo nepřepíše.

**English**

- **The whole household sees the panel.** HerpKeeper shows up in the
  Home Assistant sidebar for every user, not only for administrators: a
  family collection is fed, weighed and cleaned by more than one person.
  Everyone can do everything in the panel, and what each person records
  carries their name: a feeding, a weighing or a shed on the animal's
  timeline, a stock movement on the colony. Bringing an export back is
  accepted only into an installation with no records of its own, so
  nobody can overwrite the collection that way.

## 0.0.66

**Česky**

- **Přehled jako nástěnka.** Nahoře je řada dlaždic s tím, co
  kontroluješ každý den, a každá vede tam, kde se to řeší: **Nakrmeno**
  s kroužkem dnešního krmení (nakrmeno z toho, co je dnes na řadě, kolik
  zbývá a kolik je po termínu), **Měření** z Home Assistantu,
  **Údržba**, **Krmivo** (jen když chováš krmná zvířata), **V inkubaci**
  s nejbližším líhnutím a **Záloha**. Barva horního proužku říká, jak na
  tom dlaždice je: v pořádku, chce to pohled, něco je špatně.
- **Krmení jako první.** Pod dlaždicemi je hned seznam Ke krmení
  s tlačítky Nakrmeno a Odmítl, vedle něj to, co čeká na tebe (tvoje
  připomínky, měření mimo rozsah, údržba, přerostlá místa), a pod tím
  krmivo, umístění, sezóna a záloha vedle sebe. Odmítnuté krmení zvíře
  v seznamu nechá, nabídnuté není snědené.
- **Počty v menu.** U Připomínek a Údržby je v menu počet toho, co čeká,
  stejný jako na jejich stránce. V úzkém menu je počet v rohu ikony, na
  telefonu má tečku tlačítko Další a počty jsou i na jeho dlaždicích.
  Počty se přepočítají po každém zápisu a nejpozději za minutu.

**English**

- **The overview as a board.** A row of tiles at the top holds what you
  check every day, each a link to where it is dealt with: **Fed today**
  with a ring for today's round (fed against what is due today, how many
  are left and how many are late), **Readings** from Home Assistant,
  **Upkeep**, **Feeders** (only when you keep feeder animals),
  **Incubating** with the nearest hatch, and **Backup**. The band on top
  of a tile says how it stands: fine, worth a look, or wrong.
- **Feeding first.** Right under the tiles comes the To feed list with
  its Fed and Refused buttons, beside it what waits for you (your
  reminders, readings out of range, upkeep, outgrown places), and below
  them feeders, housing, the season and the backup side by side. A
  refused feed leaves the animal on the list: offered is not eaten.
- **Counts in the menu.** Reminders and Upkeep carry a count of what
  waits, the same as on their pages. In the narrow menu the count sits
  on the corner of the icon; on a phone the More button carries a dot,
  and its tiles carry the counts. The counts are worked out again after
  every change and at least once a minute.

## 0.0.65

**Česky**

- **Druh na jednom listu.** Karta druhu má nové tlačítko **Na jednom
  listu**. Otevře souhrn pro chovatele u terária: cílové teplo
  a vlhkost, interval krmení mláďat i dospělých, jídelníček podle rolí
  (základ, občas, výjimečně, nikdy), doplňky s tím, co koupit, na čem se
  dá chovat (vrstva substrátu a doporučené i zakázané podklady), kolik
  podlahy chce a jak je druh veden. List je složený ze stejných řádků
  jako karta, takže si nikdy neodporují, a vejde se na jednu tištěnou
  stránku.
- **Péče o konkrétní zvíře.** Na kartě zvířete je nový panel **Jak se
  o něj starat**. Je to list druhu přečtený pro to jedno zvíře:
  - mládě se krmí v intervalu mláďat a doplňky dostává podle rad pro
    mláďata, chovná samice podle rad pro chovné samice; kde zdroje nic
    přesnějšího neříkají, platí rada pro dospělce,
  - doplňky, které druh nepotřebuje, se nezobrazují,
  - teplota a vlhkost jsou vlastní cíle místa, kde je místo má, jinak
    cíle druhu,
  - místo ukazuje, jestli je dost velké, a substrát, který v něm leží,
    s hodnocením pro tento druh; podklad, na kterém se druh chovat
    nesmí, je zvýrazněný.
- **List k tisku.** Péči o zvíře si můžeš vytisknout a pověsit k jeho
  místu. Tištěný list je bez odkazů a navigace, se dnem, kdy vznikl. Na
  papír jde vždy ve světlých barvách, i když máš tmavý motiv.

**English**

- **A species on one sheet.** A species card has a new **On one sheet**
  button. It opens a summary for a keeper standing at the terrarium:
  target warmth and humidity, the feeding interval for the young and the
  grown, the menu by role (staple, now and then, as a treat, never), the
  supplements with what to buy, what it can be kept on (the substrate
  layer and the recommended and forbidden floors), how much floor it
  wants and how it is listed. The sheet is made from the same rows as
  the card, so the two never disagree, and it fits one printed page.
- **The care of one animal.** An animal's page has a new **How to look
  after it** panel. It is the species' sheet read for that one animal:
  - a juvenile is fed on the juvenile interval and given supplements as
    the sources say for the young, a breeding female as they say for
    breeding females; where the sources say nothing more exact, the
    adult's advice stands,
  - supplements the species does not need are left off,
  - warmth and humidity are the place's own targets where it has them,
    the species' otherwise,
  - the place shows whether it is big enough and the substrate lying in
    it, rated for this species; a floor the species must never be kept
    on is marked.
- **A sheet to print.** The care of an animal can be printed and hung on
  its place. The printed sheet has no links or navigation and carries
  the day it was made. It always goes to paper in the light colours,
  even with the dark theme on.

## 0.0.64

**Česky**

- **Doplňky jako karty.** Na stránce Potrava a doplňky je nová část
  **Co koupit** s dvanácti kartami doplňků, jak se kupují, každá
  s vlastní kresbou:
  - vápník: čistý uhličitan vápenatý, vápník s fosforem, sépiová kost,
    vápníkové bloky a vápencová moučka pro želvy,
  - vitamin D3: vápník s D3 a tekutý D3 v kapkách,
  - multivitaminy: s hotovým vitaminem A (retinolem) a jen
    s beta-karotenem,
  - thiamin (B1) pro rybožravce, krmivo na dokrmení hmyzu,
    elektrolyty a vitaminy do vody a vitamin C pro morčata.
  Karta říká, co to je, pro koho, jak se podává, jak ho skladovat, co
  číst na etiketě a na co si dát pozor, například že D3 v misce
  k volnému lízání nemá co dělat. Každý text stojí aspoň na dvou
  nezávislých zdrojích. Včelí pyl kartu nemá, protože o něm píšou jen
  výrobce a blogy.
- **Z doporučení rovnou na doplněk.** U každého doplňku na kartě druhu
  je řádek **Co koupit** s kartami, které k tématu patří a hodí se pro
  skupinu druhu: agama dostane odkaz na čistý vápník, želva i na
  sépiovou kost a vápencový blok. Doplněk, který druh nepotřebuje,
  odkaz nemá. Tekuté D3, vápník s fosforem a kapky do vody zdroje
  k běžnému používání nedoporučují, takže je žádná karta druhu
  nenabízí.
- **Kdo ho má dostávat.** Karta doplňku ukazuje druhy, kterým se podle
  jejich doporučení dává, i jak často u dospělce, a další karty ke
  stejnému tématu.
- **Vlastní karty.** Kartu si můžeš přidat nebo upravit (texty v jazyce,
  ve kterém právě jsi, varování, zdroje, téma a skupiny druhů). Upravená
  dodaná karta je tvoje a smazaná se nevrátí.

**English**

- **Supplements as cards.** The Food and supplements page has a new
  **What to buy** part with twelve cards for supplements as they are
  bought, each with its own drawing:
  - calcium: plain calcium carbonate, calcium with phosphorus,
    cuttlebone, calcium blocks and limestone flour for chelonians,
  - vitamin D3: calcium with D3 and liquid D3 drops,
  - multivitamins: with preformed vitamin A (retinol) and with
    beta-carotene only,
  - thiamine (B1) for fish-eaters, a gut-load diet for feeder insects,
    electrolyte and vitamin drops for water, and vitamin C for guinea
    pigs.
  A card says what it is, for whom, how it is given, how it keeps, what
  to read on the label and what to watch out for, such as D3 having no
  place in a free-access dish. Every text rests on at least two
  independent sources. Bee pollen has no card: only makers and blogs
  write about it.
- **From the advice straight to the supplement.** Each supplement on a
  species card has a **What to buy** line with the cards of that topic
  that suit the species' group: a bearded dragon is pointed to plain
  calcium, a tortoise to a cuttlebone and a limestone block as well. A
  supplement the species does not need has no line. Liquid D3, calcium
  with phosphorus and water drops are kept off routine use by the
  sources, so no species card suggests them.
- **Who is told to have it.** A supplement card lists the species whose
  advice is to give it, with how often for an adult, and the other cards
  on the same topic.
- **Your own cards.** You can add or change a card (texts in the
  language you are in, warnings, sources, the topic and the groups of
  species). A shipped card you change is yours, and one you remove
  stays removed.

## 0.0.63

**Česky**

- **Substráty s obrázkem.** Každý dodaný substrát má na kartě i v seznamu
  vlastní kresbu materiálu zblízka: osikové a borové hobliny, kokosové
  vlákno a štěpka, kůra, cypřišový mulč, písek, zeminová směs, rašeliník,
  seno, papír, bioaktivní vrstva i holé dno. Na první pohled je vidět,
  o co jde, i když název nic neřekne. Substrát, který si zapíšeš sám,
  má místo kresby počáteční písmeno.
- **Směsi substrátů.** Na stránce Substráty přibyla část **Směsi** se
  šesti recepty na dno:
  - suchá směs zemina + písek (s jílem) pro pouštní ještěry,
  - želví směs zemina + písek,
  - tropická směs zemina + kokos + písek,
  - směs zemina + kokos pro pagekony, rohatky a sklípkany,
  - ABG směs pro osázená tropická terária,
  - lesní hrabanka pro mnohonožky.
  Každý recept má podíly složek jako rozpětí, které uvádějí zdroje, výšku
  vrstvy, jak směs připravit, drenáž, pro koho se hodí a co do ní
  nedávat. Každá část receptu stojí aspoň na dvou zdrojích a zdroje jsou
  pod kartou.
- **Kalkulačka „Kolik čeho koupit“** na kartě směsi. Zadáš délku a šířku
  dna (nebo vybereš místo, kde je rozměr dna zapsaný) a výšku vrstvy
  a kalkulačka spočítá objem vrstvy v litrech a kolik litrů které
  složky. Když zadáš velikost balení, spočítá i počet balení. Začíná
  uprostřed rozpětí podílů. Vlastní podíl, který z rozpětí vybočí,
  nebo výšku mimo zdroje označí, ale spočítá. Podíly, které nedávají
  sto, přepočítá.
- **Vrstva substrátu u druhu.** Karta druhu má v části „Na čem se dá
  chovat“ novou vrstvu: směs, na které se druh chová, jak vysoká má
  vrstva být, poznámku a zdroje. Vrstvu má 18 druhů, například agama
  vousatá (suchá směs, 10–15 cm), želva ostruhatá (želví směs, 15–60 cm)
  nebo axolotl (holé dno nebo jemný písek do 3 cm). Z karty druhu vede
  odkaz rovnou do kalkulačky s výškou vrstvy pro ten druh. Hroznýš
  královský, tilikva obrovská a želva nádherná vrstvu nemají, protože se k nim nenašel druhý
  nezávislý zdroj.
- **Vlastní směsi a úpravy.** Směs si můžeš přidat nebo upravit
  (složky s rozpětím podílů, výška, texty, zdroje) a u druhu změnit
  vrstvu. Upravený dodaný recept je tvůj a nová verze katalogu ho
  nepřepíše. Smazaná dodaná směs nebo vrstva se nevrátí. Směs, kterou
  má některý druh ve vrstvě, se smazat nedá.

**English**

- **Substrates with a picture.** Every shipped substrate has its own
  close-up drawing of the material on its card and in the list: aspen
  and pine shavings, coco fibre and chips, bark, cypress mulch, sand,
  soil mix, sphagnum, hay, paper, a bioactive layer and a bare floor.
  You can tell what it is at a glance, even when the name says nothing.
  A substrate you write down yourself shows its initial instead.
- **Substrate mixes.** The Substrates page has a new **Mixes** part with
  six recipes for the floor:
  - a dry topsoil and sand mix (with clay) for desert lizards,
  - a tortoise topsoil and sand mix,
  - a tropical topsoil, coir and sand mix,
  - a topsoil and coir mix for crested geckos, horned frogs and
    tarantulas,
  - ABG mix for planted tropical vivaria,
  - a forest-floor mix for millipedes.
  Each recipe gives the share of each component as the range the sources
  give, the depth of the layer, how to prepare it, the drainage, what it
  suits and what to keep out of it. Every part of a recipe rests on at
  least two sources, listed below the card.
- **A "How much to buy" calculator** on the mix card. Give the floor's
  length and width (or pick a place whose floor is on record) and the
  depth of the layer, and it works out the volume of the layer in litres
  and the litres of each component. Give a pack size and it counts the
  packs too. It starts in the middle of each share's range. A share of
  your own outside the range, or a depth outside the sources, is marked
  but still worked out. Shares that do not add up to a hundred are
  scaled to it.
- **The layer of a species.** The species card has a new layer under
  "What it can be kept on": the mix it is kept on, how deep the layer
  should be, a note and the sources. 18 species have one, for example
  the bearded dragon (the dry mix, 10–15 cm), the sulcata (the tortoise
  mix, 15–60 cm) or the axolotl (a bare floor or fine sand up to 3 cm).
  A link on the species card opens the calculator with that species'
  depth. The common boa, the blue-tongued skink and the red-eared slider
  have no layer: no second independent source was found for them.
- **Your own mixes and changes.** You can add or change a mix
  (components with their share ranges, depth, texts, sources) and change
  the layer of a species. A shipped recipe you change is yours, and a
  new edition of the catalogue leaves it alone. A shipped mix or layer
  you remove stays removed. A mix that a species' layer names cannot be
  removed.

## 0.0.62

**Česky**

- **Katalog krmných zvířat.** Místo tří druhů jich je 28 a každý má
  kartu, vyhledanou a ověřenou ve zdrojích:
  - **hlodavci:** myš, mastomyš, potkan a králík,
  - **cvrčci a sarančata:** cvrček domácí, banánový, dvouskvrnný
    a krátkokřídlý a saranče stěhovavá a všežravá,
  - **švábi:** argentinský (dubia), turkistánský, šedý a madagaskarský,
  - **larvy:** moučný červ, zofobas, buffalo, zavíječ voskový, BSFL,
    bourec morušový a hornworm,
  - **drobotina:** obě octomilky, chvostoskok, stínky, kompostové žížaly
    a žížala obecná.
- **Co je na kartě.** Karta se čte jako chovatelský list:
  - co je to za zvíře, jak se chová a množí, čím ho vykrmit, než ho
    zkrmíš, a pro koho se hodí,
  - tipy a na co si dát pozor, například že živý hlodavec umí hada
    zranit nebo že zofobas kouše,
  - co obsahuje 100 g: voda, bílkoviny, tuk, vápník, fosfor a Ca:P,
  - velikosti s věkem, délkou a váhou.
  Každý údaj stojí nejméně na dvou zdrojích, které od sebe neopisují,
  a zdroje jsou pod kartou. Co uvedl jen jeden zdroj, na kartě není.
- **Fotky.** 26 druhů má fotku z iNaturalist nebo z Natural History
  Museum (přes GBIF) s licencí CC0 nebo CC BY a s autorem. Licenci jsem
  ověřil u každé fotky zvlášť. U larev, kde je na fotce dospělý brouk,
  a u chvostoskoka, kde jde o konzervovaný exemplář, to karta napíše.
  Bourec morušový fotku nemá, protože jsem nenašel žádnou volnou fotku
  živého zvířete.
- **Seznam krmných zvířat** je rozdělený podle skupin potravy
  (hlodavci, larvy a červi, cvrčci, švábi a sarančata) a má fotky.
  Místo „Hlodavec / Šváb / Cvrček“ karta říká, jak se počítá zásoba:
  odchov ve vrzích, chov v kolonii, nebo nákup po várkách.
- **Změnit** na kartě teď upraví i texty karty, tipy, varování a zdroje,
  a to v jazyce, ve kterém právě jsi.
- **Přidat kolonii** z karty otevře formulář kolonie rovnou s tímto
  druhem. Druhy jsou ve výběru seřazené podle jména.
- **Zásoba krmiva** ukazuje jen druhy, které chováš v kolonii (a ty,
  u kterých záznamy něco počítají). Ostatní najdeš v katalogu.
- Mastomyš je dospělá od 55. dne, ne od 43. (pohlavní dospělost je
  v 54–77 dnech). Velikosti myši a potkana na sebe navazují bez mezer,
  takže každý den života vrhu patří právě do jedné velikosti.

**English**

- **A catalogue of feeder animals.** Three species became 28, each
  with a card researched and checked against sources:
  - **rodents:** the mouse, the mastomys, the rat and the rabbit,
  - **crickets and locusts:** the house, Jamaican field, two-spotted
    and banded crickets, and the migratory and desert locusts,
  - **roaches:** dubia, red runner, lobster and Madagascar hissing,
  - **larvae:** mealworm, superworm, buffalo worm, waxworm, black
    soldier fly larva, silkworm and hornworm,
  - **small feeders:** both fruit flies, springtails, woodlice, compost
    worms and the nightcrawler.
- **What a card holds.** A card reads like a care sheet:
  - what the animal is, how it is kept and bred, how to feed it up
    before it is fed on, and who it suits,
  - tips and what to watch out for, such as a live rodent injuring a
    snake or a superworm biting,
  - what 100 g holds: water, protein, fat, calcium, phosphorus and Ca:P,
  - the sizes with their age, length and weight.
  Every figure rests on at least two sources that did not copy each
  other, and the sources are listed below the card. What only one
  source said is not on the card.
- **Photographs.** 26 species have one, from iNaturalist or the Natural
  History Museum (via GBIF), CC0 or CC BY, with the author. The licence
  was checked on each picture. The card says so where a larva's picture
  shows the adult beetle, and where the springtail's is a preserved
  specimen. The silkworm has none: no free picture of a live one was
  found.
- **The list of feeder animals** is shelved by food group (rodents,
  larvae and worms, crickets, roaches and locusts) and has
  photographs. Instead of "Rodent / Roach / Cricket" a card says how
  the stock is counted: bred in litters, kept as a colony, or bought
  in batches.
- **Change** on a card now edits the card texts, tips, cautions and
  sources too, in the language you are in.
- **Add a colony** on a card opens the colony form on that species.
  The species are listed by name in the choice.
- **The feeder stock** shows only the species a colony keeps (and any
  whose records count to something). The rest are in the catalogue.
- The mastomys is adult from day 55, not day 43 (puberty comes at
  54-77 days). The mouse and rat sizes follow each other without gaps,
  so every day of a litter's life belongs to exactly one size.

## 0.0.61

**Česky**

- **Doplňky stravy u každého druhu.** Na kartě druhu je nový panel
  **Doplňky** s bloky Vápník, Vitamin D3, Multivitamin, Vitamin B1
  (thiamin) a Vykrmení krmného hmyzu. U každého je:
  - odpověď: **dávat**, **není potřeba**, nebo **podle podmínek**
    (většinou podle UVB),
  - jak se podává a jak často u mláďat, dospělců a chovných samic,
  - na co si dát pozor, například předávkování D3 nebo vitamin A
    v injekci,
  - zdroje, ze kterých řádek vychází, ve sbaleném seznamu.
- V katalogu je 64 řádků pro 20 druhů. Každý stojí nejméně na dvou
  zdrojích, které od sebe neopisují, a kde se zdroje neshodly, zůstala
  opatrnější varianta. U stonožky zdroje chyběly, proto nemá nic.
  Chybějící téma znamená „nezapsáno“, ne „není potřeba“.
- **Změnit doplňky** upraví řádky v jazyce, ve kterém právě jsi.
  Upravený řádek je tvůj, nová verze katalogu ho nepřepíše, zdroje mu
  zůstanou a karta ukazuje, že jde o tvoji úpravu. Odebraný řádek se
  po aktualizaci nevrátí.
- Záložka **Potrava** je teď **Potrava a doplňky**. Nahoře je tabulka
  všech druhů proti vápníku, D3, multivitaminu, thiaminu a vykrmení
  s tím, jak často je dostává dospělec, pod ní skupiny potravy jako
  dosud.
- Chovatelské listy jsou opravené podle rešerše doplňků:
  - **gekon levhartí:** pryč je neopřená rada omezit misku s vápníkem
    při UVB. Miska s vápníkem bez D3 smí stát v teráriu a samice, které
    kladou vejce, ji mají mít vždy. Multivitamin s retinolem dostávají
    mláďata jednou týdně a dospělci jednou za dva týdny.
  - **pagekon řasnatý:** pryč je „trvalý přístup k vápníku“ pro chovné
    samice, který tvrdil jen výrobce krmiva.
  - **scink:** multivitamin dvakrát měsíčně.
  - **želva zelenavá:** posypává se uhličitan vápenatý, sépiová kost je
    k okusování.
  - **želva ostruhatá:** D3 v potravě jen tam, kde chybí slunce nebo
    UVB.
  - **rosnice siná:** jeden posyp s vápníkem, multivitaminem a D3,
    mláďatům zhruba dvakrát týdně a dospělcům jednou týdně.
- Opravený odkaz na návod RSPCA pro agamu vousatou.

**English**

- **Supplements for every species.** The species card has a new
  **Supplements** panel with blocks for Calcium, Vitamin D3,
  Multivitamin, Vitamin B1 (thiamine) and Gut-loading feeders. Each
  block holds:
  - the answer: **give**, **not needed**, or **depends** (on UVB,
    mostly),
  - how it is given and how often for young animals, adults and
    breeding females,
  - what to watch out for, such as a D3 overdose or injected
    vitamin A,
  - the sources the line was read in, folded away.
- The catalogue ships 64 lines for 20 species. Each rests on at least
  two sources that did not copy each other, and where the sources
  disagreed the cautious reading is kept. The centipede has nothing,
  because no such sources were found. A missing topic means "not
  written down", not "not needed".
- **Change the supplements** edits the lines in the language you are
  in. A changed line is yours: a new edition of the catalogue leaves it
  alone, it keeps its sources, and the card shows it as your change. A
  line taken off stays off after an update.
- The **Food** tab is now **Food and supplements**. It opens with a
  table of every species against calcium, D3, a multivitamin, thiamine
  and gut-loading, with how often an adult gets each. The food groups
  follow as before.
- Care sheets corrected from the supplement research:
  - **Leopard gecko:** the unsourced advice to restrict the calcium
    dish under UVB is gone. A dish of calcium without D3 may stay in,
    and egg-laying females should always have one. A retinol
    multivitamin goes weekly to juveniles and every other week to
    adults.
  - **Crested gecko:** "continuous access to calcium" for breeding
    females is gone, because only a food maker claimed it.
  - **Blue-tongued skink:** a multivitamin twice a month.
  - **Hermann's tortoise:** calcium carbonate is sprinkled, and the
    cuttlebone is for gnawing.
  - **Sulcata:** D3 in the food only where sun or UVB is lacking.
  - **White's tree frog:** one calcium, multivitamin and D3 dust,
    about twice a week for juveniles and weekly for adults.
- Fixed the link to the RSPCA bearded dragon care sheet.

## 0.0.60

**Česky**

- **Katalog po částech.** Nahoře je řada záložek **Chované druhy · Krmná
  zvířata · Rostliny · Substráty · Potrava**. Záložky jsou na každém
  seznamu i kartě katalogu a na telefonu se posouvají do strany. Na
  stránce Další jsou nové části i jako dlaždice.
- **Krmná zvířata** mají vlastní seznam s tím, co je na skladě, a kartu
  druhu. Karta ukazuje:
  - velikosti s věkem ve dnech nebo váhou kusu, hranici upozornění
    a aktuální zásobu každé velikosti,
  - kolonie, které druh chovají,
  - které chované druhy jedí jeho skupinu potravy: jako základ, občas,
    výjimečně, nebo nikdy.
- **Substráty** mají vlastní seznam s tím, kolik druhů je hodnotí jak,
  a kartu. Karta ukazuje druhy podle hodnocení i s důvodem, druhy bez
  hodnocení a místa, kde substrát právě leží.
- **Potrava** ukazuje všech 12 skupin potravy. U každé je vidět, které
  druhy ji jedí a jak velká část jejich potravy to má být, jaká krmná
  zvířata a kolik rostlin do ní patří. Nahoře jsou druhy, které zatím
  nemají jídelníček.
- Po uložení nebo smazání krmného druhu či substrátu se vracíš na jeho
  kartu nebo seznam, ne na začátek katalogu.
- Odznak „Málo“ na jantarové ploše má ve Velínu kontrast 4,5 : 1 i pro
  malé písmo.

**English**

- **The catalogue in parts.** A row of tabs at the top: **Kept species ·
  Feeder animals · Plants · Substrates · Food**, on every list and card
  of the catalogue, scrolling sideways on a phone. The new parts are
  tiles on the More page too.
- **Feeder animals** have a list of their own with what is in stock,
  and a card per species showing:
  - the sizes with their age in days or the weight of one, the warning
    threshold and the stock of each size now,
  - the colonies that keep it,
  - which kept species eat its food group: as a staple, now and then,
    as a treat or never.
- **Substrates** have a list with how many species rate each which way,
  and a card with the species by rating and their reason, the species
  nobody has rated it for, and the places it lies in now.
- **Food** shows all 12 food groups: which species eat each and how
  much of their food it should be, and the feeder animals and plants
  that belong to it. The species with no menu yet are listed at the top.
- Saving or taking away a feeder species or a substrate returns to its
  card or its list, not to the start of the catalogue.
- The "Running low" badge on amber has 4.5:1 contrast in Velín too, small
  type included.

## 0.0.59

**Česky**

- **Vzhled podle sebe.** Tři nezávislé přepínače, které jde libovolně
  kombinovat:
  - **Paleta:** Terárium (teplá, pískové akcenty, nadpisy Space Grotesk)
    nebo nová Velín (chladnější a tmavší, zelené akcenty, nadpisy Sora).
  - **Motiv:** automaticky podle telefonu nebo počítače, vždy světlý, nebo
    vždy tmavý.
  - **Hustota:** běžná, nebo kompaktní s trochu menším písmem a menšími
    mezerami.
- Výchozí vzhled pro všechny nastavíš ve volbách doplňku (`palette`,
  `theme`, `density`). Každý si pak může v **Další → Vzhled** vybrat
  vlastní. Volba se uloží jen v jeho prohlížeči a jedním tlačítkem se vrátí
  k volbám doplňku.
- Obě palety ve světlém i tmavém motivu splňují kontrast 4,5 : 1 pro
  tlumený text, odkazy a barvy stavů na každém podkladu. Hlídá to test.
  Odkazy v paletě Terárium jsou proto o odstín tmavší.
- Ve Velínu má to, co brzy potřebuje pozornost (docházející krmivo,
  obsazený box ve výkresu, svlékání), vlastní jantarovou barvu, aby
  nesplynulo se zelenou.
- Motiv „Vždy světlý“ kreslí světle i ovládací prvky prohlížeče
  (přepínače, rozbalovací seznamy, posuvníky), i když je telefon v tmavém
  režimu.
- Pole pro psaní mají vždy aspoň 16 px, takže telefon při klepnutí do
  nich nepřibližuje stránku. Platí to i pro pole hledání nahoře.
- Volby `theme` a `housing_file` mají konečně popis v češtině i angličtině.

**English**

- **A look of your own.** Three independent switches, combined any way:
  - **Palette:** Terárium (warm, sandy accents, Space Grotesk headings) or
    the new Velín (cooler and darker, green accents, Sora headings).
  - **Theme:** automatic by the phone or the computer, always light, or
    always dark.
  - **Density:** comfortable, or compact with a little smaller type and
    tighter spacing.
- The add-on options set the look for everyone (`palette`, `theme`,
  `density`). Each keeper can then pick their own under **More → Look**. It
  is kept in their browser only, and one button goes back to the options.
- Both palettes, light and dark, give muted text, links and state colours
  4.5:1 contrast on every ground, and a test keeps it so. Links in the
  Terárium palette are a shade darker for it.
- In Velín, what needs attention soon (stock running low, a box in use in
  the drawing, a shed) keeps an amber of its own instead of blending into
  the green.
- "Always light" draws the browser's own controls light too (radios,
  select lists, scroll bars), even on a phone in dark mode.
- Fields you type into are never under 16 px, so a phone does not zoom the
  page in when one is tapped, the search box at the top included.
- The `theme` and `housing_file` options finally have a description in
  Czech and English.

## 0.0.58

**Česky**

- **Čeština jedním hlasem: tykání všude.** Obrazovky, chybové hlášky, popisy
  voleb doplňku i chovatelské listy v katalogu teď tykají. Dřív se tykání
  a vykání střídalo podle toho, kdo text kdy psal. Obsah textů se nezměnil,
  jen oslovení. Test hlídá, že se vykání nevrátí.

**English**

- **Czech speaks with one voice, informally.** The screens, error messages,
  option descriptions and the catalogue's care sheets now all address the
  keeper as "ty"; before, formal and informal address alternated depending on
  who wrote a text and when. Only the address changed, not what the texts
  say. A test keeps the formal form from creeping back.

## 0.0.57

**Česky**

Opravy z druhé revize:

- Prázdná volba časového pásma teď opravdu znamená pásmo Home Assistantu,
  jak slibuje její popis. Dřív se počítalo v UTC.
- Celá aplikace počítá dny v jednom kalendáři, v nastaveném pásmu:
  přehled, karta zvířete, připomínky, plán krmení, chov (inkubace,
  sezóna), údržba, zásoba krmiva i formuláře (datum „dnes“). Mezi půlnocí
  a druhou ráno se obrazovky už neliší o den.
- Po této změně může u zvířete krmeného pozdě večer jednou dorazit
  připomínka krmení podruhé: připomínka počítá den splatnosti v novém
  kalendáři.
- Pole nahoře i hledání v seznamu zvířat berou velká a malá písmena
  s háčky a čárkami jako stejná („šárka“ najde Šárku). Znak % v hledání je
  obyčejný znak, ne zástupný.
- Pruh zásoby krmiva s nulovou nebo zápornou zásobou má podbarvenou dráhu,
  takže varování je vidět i bez výplně.
- Záhlaví karty zvířete ukazuje datum líhnutí jen s přesností, se kterou
  je známé: rok, měsíc a rok, nebo celé datum.

**English**

Fixes from a second review:

- An empty time zone option now means Home Assistant's time zone, as its
  description says. It used to mean UTC.
- The whole add-on counts days in one calendar, in the configured zone: the
  overview, an animal's page, reminders, the feed plan, breeding
  (incubation, season), upkeep, feeder stock and the forms' "today".
  Between midnight and two in the morning the screens no longer differ by a
  day.
- After this change an animal fed late in the evening may get its feeding
  reminder a second time, once: the reminder counts its due day in the new
  calendar.
- The box at the top and the animal list's search treat upper and lower
  case of accented letters alike ("šárka" finds Šárka). A % in a search is
  a plain character, not a wildcard.
- A feeder bar with no or negative stock has a tinted track, so the warning
  shows without a fill.
- The head of an animal's page shows the hatch date only as precisely as it
  is known: the year, the month and year, or the full date.

## 0.0.56

**Česky**

Přístupnost podle automatické kontroly (axe-core) všech obrazovek
ve světlém i tmavém motivu a sjednocená políčka formulářů:

- Tlumený text (štítky, popisky polí) má ve světlém motivu kontrast aspoň
  4,5 : 1 na každém podkladu, dřív 4,47 : 1.
- Drobečková navigace je podtržená, nepozná se jen podle barvy.
- Výkres skříně nebo racku s odkazy na boxy je pro čtečku skupina odkazů,
  ne obrázek, který by je schoval.
- QR kódy na štítcích čtečka přeskočí, protože vedle nich je to samé
  napsané slovy.
- Pole nahoře má pro čtečku vlastní název. Tabulky, které se posouvají do
  strany, jdou vybrat klávesnicí. Výběr druhu na archu štítků má popisek.
- Políčka ve formulářích párů, snůšek, kalkulátoru a zásoby krmiva mají
  stejnou podobu jako rychlý zápis: popisek nahoře, hodnota přes celou
  šířku rámečku. Dřív byl uvnitř rámečku malý neupravený prvek.

**English**

Accessibility, from an automated check (axe-core) of every screen in both
themes, and form fields made alike:

- Muted text (chips, field labels) has at least 4.5:1 contrast on every
  ground in the light theme, up from 4.47:1.
- The breadcrumb is underlined instead of told apart by colour alone.
- A drawing of a cabinet or rack with links to its boxes is a group of links
  for a screen reader, not a picture that hides them.
- Screen readers skip the QR codes on labels, since the words beside them
  say the same.
- The box at the top has its own name for screen readers, tables that
  scroll sideways can be reached with the keyboard, and the species choice
  on the label sheet has a label.
- The fields of the pairing, clutch, calculator and feeder stock forms look
  like the quick log's: the label on top, the value across the whole frame,
  where a small unstyled control used to sit inside it.

## 0.0.55

**Česky**

- Karta rostliny má stejné rozvržení jako karta druhu: fotka vlevo, vedle
  ní název, zařazení a co se z rostliny krmí (nebo co je na ní jedovaté).

**English**

- A plant's page is laid out like a species' page: the photograph on the
  left, beside it the name, the group and what of the plant is fed (or what
  of it is poisonous).

## 0.0.54

**Česky**

- **Zásoba krmiva jako přehled.** Každý krmný druh má kartu a každá
  velikost na ní pruh. Pruhy jednoho druhu mají společné měřítko, takže se
  velikosti dají porovnat jedním pohledem. Značka na pruhu ukazuje hranici,
  pod kterou chcete upozornit, a velikost pod ní zežloutne (zčervená, když
  záznamy počítají méně než nic). Hranice se mění pod „Změnit, kdy
  upozornit“ na kartě a nezabírají místo, dokud je nepotřebujete.

**English**

- **Feeder stock at a glance.** Every feeder species has a card with a bar
  for each size. The bars of one species share a scale, so one glance
  compares the sizes. A mark on a bar shows the threshold you want to be
  warned below, and a size under it turns amber (red when the records count
  to less than nothing). The thresholds are changed under "Change when to
  warn" on each card and take no room until you need them.

## 0.0.53

**Česky**

Opravy z revize nočních změn:

- Zvíře, které odmítlo víc než dvacetkrát za sebou (had v zimním půstu),
  mělo na kartě „Naposledy krmeno: Neuvedeno“. Teď se najde poslední
  skutečné krmení, ať je odmítnutí kolik chce.
- Dny krmení se na přehledu, v připomínkách i na kartě zvířete počítají
  v časovém pásmu z nastavení, ne v UTC. Krmení v půl první v noci patří
  k novému dni.
- Když se zvíře a místo jmenují stejně, pole nahoře otevře zvíře. Štítek
  místa (s `HK:`) dál otevře místo.
- Na archu štítků míst se boxy dvou racků už nemíchají: skříň po skříni,
  rack po racku.
- Tlačítko + ve spodní liště na mobilu už není nahoře oříznuté.
- Záhlaví karty zvířete u data líhnutí ukazuje, jak přesně je známé.
  Ilustrační foto druhu má autora, licenci i zdroj.
- Menu rozlišuje „tahle stránka“ a „tahle část aplikace“ i pro čtečky
  obrazovky.
- Plynulejší čeština v několika popiscích.

**English**

Fixes from the review of the night's changes:

- An animal that refused more than twenty times in a row (a snake fasting
  through winter) showed "Last fed: Not recorded". The last meal it
  actually took is now found, however many refusals came after.
- Feeding days on the overview, in reminders and on an animal's page are
  counted in the time zone from the options, not in UTC. A feed at half
  past midnight belongs to the new day.
- When an animal and a place share a name, the box at the top opens the
  animal. The place's label (with `HK:`) still opens the place.
- The boxes of two racks no longer mix on the sheet of place labels:
  cabinet by cabinet, rack by rack.
- The + button in the phone's bottom bar is no longer clipped at the top.
- The head of an animal's page says how well the hatch date is known, and
  the species' picture carries its author, licence and source.
- The menu tells "this page" from "this part of the panel" for screen
  readers too.
- Smoother Czech in a few captions.

## 0.0.52

**Česky**

- Seznam zvířat už nemá vlastní políčko pro kód. Naskenovaný nebo napsaný
  kód čte políčko nahoře na každé stránce. Tlačítko Štítky je v záhlaví
  seznamu vedle „Přidat zvíře“. Texty na archu štítků odkazují na to horní
  políčko.

**English**

- The animal list no longer has a code box of its own. A scanned or typed
  code goes into the box at the top of every page. The Labels button sits
  in the list's heading beside "Add animal", and the label sheets point to
  that box.

## 0.0.51

**Česky**

- **Karta zvířete začíná tím, co hledáte.** Nahoře je fotka zvířete (nebo
  ilustrační foto druhu), jméno, morf, druh a stav. Pod nimi dlaždice:
  - kdy naposledy žralo a kdy je další krmení (za X dní, dnes, nebo X dní po
    termínu, zvýrazněné),
  - poslední váha se změnou od předchozího vážení,
  - poslední svlek,
  - umístění s „Přesunout“.

  Hned pod dlaždicemi je rychlý zápis. Genetika a údaje jsou níž.
- Políčka rychlého zápisu (váha, poznámka) jsou přes celou šířku, dřív z nich
  byla vidět jen pár znaků.
- Oprava: všechny potvrzovací dotazy („Smazat tuto připomínku?“ a další) se
  předávají skriptu jako řetězec, takže je nerozbije žádný znak v překladu.

**English**

- **An animal's page starts with what you open it for.** At the top are the
  animal's photograph (or the species' picture, marked as such), name,
  morph, species and status. Under them, tiles show:
  - when it last ate and when the next feed is due (in X days, today, or X
    days late, marked),
  - the last weight with the change since the weighing before,
  - the last shed,
  - where it lives, with Move.

  The quick log comes right after the tiles; genetics and details are lower
  down.
- The quick-log boxes (weight, note) take the whole width; before, only a few
  characters of them showed.
- Fix: every confirmation question ("Delete this reminder?" and the rest)
  reaches the script as a string, so no character in a translation can
  break it.

## 0.0.50

**Česky**

- **Karta druhu jako chovatelský list.** Fotka je vedle dlaždic s údaji
  o zvířeti (délka, hmotnost, dožití, aktivita, UV, zimování, svlékání)
  a ochrana druhu (CITES, příloha EU) je vidět rovnou v záhlaví. Pod nimi je
  řada odkazů na jednotlivé části stránky. Chovatelský list je na širokém
  displeji ve dvou sloupcích; následují tabulky, krátké po dvou vedle sebe.
  Na mobilu se řada odkazů posouvá do strany.
- Oprava: potvrzovací dotaz při odebrání druhu se předává skriptu jako
  řetězec, takže ho nerozbije žádný znak v překladu.

**English**

- **A species' page as a care sheet.** The photograph sits beside tiles
  with the animal's figures (length, weight, lifespan, when it is awake,
  ultraviolet, winter rest, shedding), and its protection (CITES, EU annex)
  shows in the heading. A row of links below leads to every part of the
  page. The care sheet runs in two columns on a wide screen; the tables
  follow, the short ones two to a row. On a phone the links scroll sideways.
- Fix: the question asked before a species is taken away reaches the script
  as a string, so no character in a translation can break it.

## 0.0.49

**Česky**

- **Vlastní písma v doplňku.** Panel má svá písma: IBM Plex Sans na text,
  IBM Plex Mono na čísla a kódy a Space Grotesk na nadpisy. Všechna jsou
  přibalená, nic se nestahuje z internetu. Každý řez je rozdělený na
  základní latinku a rozšířenou (česká písmena), takže prohlížeč stáhne jen
  to, co stránka potřebuje. Licence SIL OFL 1.1 leží vedle písem.

**English**

- **Typefaces shipped with the add-on.** The panel now has its own faces:
  IBM Plex Sans for text, IBM Plex Mono for figures and codes, Space Grotesk
  for headings. All are bundled, nothing is fetched from the internet. Each
  weight is split into basic and extended Latin (the Czech letters), so a
  browser downloads only what a page needs. The SIL OFL 1.1 licences sit
  beside the files.

## 0.0.48

**Česky**

- **Nová navigace.** Na počítači je menu po levé straně, rozdělené na denní
  práci, sbírku a záznamy. Když je místa míň (třeba s otevřeným bočním
  panelem Home Assistantu), sbalí se na sloupec ikon. Na mobilu ho nahrazuje
  lišta dole: Přehled, Zvířata, **+**, Krmivo a Další. Obě vždy ukazují, kde
  právě jste.
- **Pole nahoře** otevře, co do něj napíšete nebo naskenujete: kód nebo
  identifikátor zvířete, název místa, nebo jméno. Když ho má jediné zvíře,
  otevře ho, jinak ukáže seznam zúžený na shody.
- **Nový zápis** (+) na jednom místě: nové zvíře, pár, zásoba krmiva,
  kolonie, výdaj, připomínka, umístění, druh.
- **Další:** všechny části HerpKeeperu jako dlaždice s popisem.

**English**

- **New navigation.** On a wide screen the menu runs down the left side, in
  three groups: the daily round, the collection and the records. With less
  room, for instance beside Home Assistant's open sidebar, it folds to a
  column of icons. On a phone a bar along the bottom takes its place:
  Overview, Animals, **+**, Feeders and More. Both always show where you are.
- **The box at the top** opens what you type or scan into it: an animal's
  code or identifier, a place's name, or a name – one animal with it opens
  that animal, more open the list narrowed to them.
- **New entry** (+) in one place: a new animal, a pair, feeder stock, a
  colony, an expense, a reminder, housing, a species.
- **More:** every part of HerpKeeper as a tile with a line on what it holds.

## 0.0.47

**Česky**

- **Štítky míst.** Tlačítko „Štítky míst“ v přehledu ustájení, u skříně a
  u racku vytiskne štítek pro každý box, terárium a inkubátor v pořadí, jak stojí:
  od spodního patra, po policích zleva doprava. Kód na štítku je název místa
  (`HK:T1`), takže ho políčko vedle seznamu zvířat přečte a otevře kartu
  místa s tím, kdo v něm bydlí. Políčko pro kód nově přijme i delší název.

**English**

- **Labels of places.** "Labels of places" on the housing list, on a cabinet
  and on a rack prints a label for every box, terrarium and incubator in the
  order they stand: bottom level first, shelf by shelf, left to right. The
  code on the label is the place's name (`HK:T1`), so the box beside the
  animal list reads it back and opens the place's card with whoever lives
  there. The code box now takes a longer name too.

## 0.0.46

**Česky**

- **Krmení po kolečku z přehledu.** V seznamu „Ke krmení“ má každé zvíře
  tlačítka Nakrmeno a Odmítl. Po klepnutí zůstanete na přehledu, nahoře je
  poslední záznam s „Vrátit zpět“ a nakrmené zvíře ze seznamu zmizí – celé
  kolečko bez přecházení na karty zvířat. Z karty zvířete se po zápisu dál
  vracíte na kartu.

**English**

- **Feeding a round from the overview.** Every animal on the "To feed" list
  has Fed and Refused buttons. A tap keeps you on the overview with the entry
  you just made and "Take it back" above the list, and the fed animal drops
  off it – the whole round without opening each animal's page. Recording from
  the animal's page still returns you there.

## 0.0.45

**Česky**

- Oprava: číslo v adrese nebo ve formuláři se čte jen z číslic 0–9. Horní
  index nebo číslice jiného písma (třeba `?species_id=²`) dřív vedly
  na chybovou stránku serveru; teď se berou jako nevyplněné.

**English**

- Fix: a number in an address or a form is read only from the digits 0 to 9.
  A superscript or a digit of another script (such as `?species_id=²`) used to
  end on a server error page; it is now treated as not given.

## 0.0.44

**Česky**

- **Katalog jako karty s fotkami.** Každý druh má kartu s fotkou, skupinou,
  potřebnou zkušeností a ochranou (CITES, příloha EU); odznak ukazuje, kolik
  jich chováte. Filtr podle skupiny, „Jen co chovám“ (živá, neprodaná zvířata)
  a hledání podle českého i anglického názvu, latinského názvu nebo kódu –
  s diakritikou i bez ní („zelva“ najde želvy). Filtry jsou obyčejné odkazy,
  dají se uložit do záložek.
- **Rostliny jako karty**, jedovaté s výrazným označením. U každé fotky je
  autor s odkazem a licence.
- Na telefonu dvě karty vedle sebe, filtry se posouvají do strany.

**English**

- **The catalogue as photo cards.** Every species has a card with its photo,
  group, the experience it asks for and its protection (CITES, EU annex); a
  badge shows how many you keep. Filter by group, by "Only what I keep" (living
  animals, not sold ones), and search by the Czech or English name, the Latin
  name or the code, with or without accents. The filters are plain links and
  can be bookmarked.
- **Plants as cards**, the poisonous ones clearly marked. Every photo carries
  its author, linked, and its licence.
- On a phone two cards sit side by side and the filters scroll sideways.

## 0.0.43

**Česky**

- **Hospodaření** (nová položka v nabídce): příjmy, výdaje a výsledek za
  chovnou sezónu červenec–červen (2026/27), s přepínáním sezón. Příjmy jsou
  ceny uzavřených prodejů ke dni prodeje. Výdaje jsou vaše zapsané výdaje
  podle účelu (krmivo a potrava, energie, vybavení, veterinář, nákup zvířat,
  jiné) a krmivo koupené v dávkách s cenou na obrazovce krmiva (počet × cena
  za kus). Nic se neodhaduje: dávka bez ceny nic nestojí a nabídnuté,
  neprodané zvíře zatím nic nevydělalo.
- Výdaj se zapíše i odebere na stejné obrazovce a ukáže se v sezóně, do
  které patří.

**English**

- **Money** (new in the menu): what came in, what was spent and the result for
  a breeding season from July to June (2026/27), one season at a time. Income
  is the price of the sales closed in it, on the day they were closed.
  Spending is your own expenses by category (food and feeders, energy,
  equipment, vet, animals bought, other) plus feeders bought in batches with a
  price on the feeder screen (count times price per piece). Nothing is
  estimated: a batch without a price costs nothing, and an animal offered but
  not sold has earned nothing yet.
- An expense is written down and taken out on the same screen and shows in
  the season it belongs to.

## 0.0.42

**Česky**

- **Prodej zvířete** v panelu Prodej na kartě zvířete, krok za krokem:
  nabídnout (požadovaná cena, kde se nabízí) → rezervovat (kupující, kontakt,
  záloha) → zapsat prodej (zaplacená cena, den). Prodané zvíře opustí své
  místo a přesun se zapíše jako prodej. Po uzavření jde jméno a kontakt
  kupujícího nevratně zapomenout; cena, den a kanál zůstanou. Stažení
  z prodeje vrátí zvíře do chovu jako holdback.
- **Inzerát** se napíše sám ze záznamů v jazyce obrazovky: druh, morf,
  pohlaví, datum líhnutí, poslední váha, jak zvíře žere (kolik z posledních
  krmení přijalo, jak se podává, kdy naposledy), rodiče, cena v nastavené
  měně a kód. Co v záznamech není, v inzerátu není.
- **Certifikát původu a genetiky v PDF** s českou diakritikou: zvíře, geny,
  rodiče a prarodiče; neznámý předek je „není známo“. Nová volba
  `breeder_name` se tiskne jako chovatel.

**English**

- **Selling an animal** from the Sale panel on its card, one step at a time:
  offer (asking price, where it is offered) → reserve (buyer, contact,
  deposit) → record the sale (price paid, day). A sold animal leaves its place
  and the move is written down as a sale. Once the sale is closed, the buyer's
  name and contact can be forgotten for good; the price, the day and the
  channel stay. Taking it off sale returns the animal to the collection as a
  holdback.
- **An advert** writes itself from the records in the language of the screen:
  species, morph, sex, hatch date, last weight, how it is eating (how many of
  its latest feeds it took, how it is fed, when it last ate), parents, the
  price in your currency and its code. Nothing that is not on record is in it.
- **A certificate of origin and genetics as a PDF**: the animal, its genes,
  its parents and grandparents; an unknown ancestor is printed as unknown. The
  new option `breeder_name` is printed as the breeder.

## 0.0.41

**Česky**

- **Export všech dat** (Přehled → Záloha → Exportovat všechna data). Jeden ZIP
  s každou tabulkou dvakrát – jako CSV pro tabulkový procesor a jako JSON pro
  návrat zpět – a s manifestem, která verze ho vytvořila a kolik má každá
  tabulka řádků. Hodnoty jsou přesně ty, které drží databáze: časy v UTC,
  částky se dvěma desetinnými místy, volby jako uložené hodnoty.
- **Návrat exportu do nové instalace** na stejné obrazovce. Jen do instalace,
  která ještě nemá nic vlastního; nahradí všechny tabulky včetně katalogu
  najednou a vazby mezi záznamy zkontroluje dřív, než cokoli uloží. Export
  jiné verze schématu nebo s nenavazujícími záznamy se odmítne a nic se
  nezmění. Fotky a doklady jsou soubory ve složce médií; export nese jejich
  záznamy, složku při stěhování zkopírujte zvlášť.

**English**

- **Export all data** (Overview → Backup → Export all data). One ZIP with every
  table twice – as CSV for a spreadsheet and as JSON for bringing it back – and
  a manifest saying which version made it and how many rows each table has.
  The values are exactly the ones the database holds: times in UTC, amounts
  with two decimals, choices as their stored values.
- **Bringing an export back into a new install** on the same screen. Only into
  an install with nothing of its own yet; it replaces every table, the
  catalogue included, in one step, and checks the links between records before
  anything is kept. An export of another schema version, or one whose records
  do not hold together, is refused and nothing changes. Photos and documents
  are files in the media folder; the export carries their records, so copy
  that folder separately when moving.

## 0.0.40

**Česky**

- **Průvodce stavbou umístění** (Umístění → Nové umístění). Skříň, rack nebo
  samostatné terárium se založí z pár čísel, která změříte metrem, a výkres
  v měřítku vedle formuláře sleduje každé číslo. Nic se neuloží, dokud
  nestisknete Založit.
- **Skříň po patrech odspodu**: vnější rozměry, bočnice, sokl a pak patra – co
  obsahují a jak jsou vysoká. Patro s rackem se samo rozdělí deskami skříně na
  police a sloupce a všechny boxy dostanou kód (`S2-1-3B`). Zadaná vnitřní
  hloubka se stane podlahou terárií a inkubátorů; bez ní zůstane podlaha
  nezměřená, nic se nedomýšlí.
- **Samostatný rack** s vanou z katalogu nebo vlastními rozměry a
  **samostatné terárium, inkubátor nebo karanténa** s podlahou. Kódování boxů
  1A, A1 nebo 1-1, místnost ze seznamu nebo rovnou nová.
- **Co se nevejde, se ukáže a nezaloží**: patra vyšší než vnitřek i o kolik,
  vana širší než sloupec nebo vyšší než police. Název nebo kód boxu, který už
  existuje, odmítne celý plán, takže nikdy nezůstane nic napůl.
- Náhled je skutečné sestavení stejnými funkcemi jako import popisu, jen se
  neuloží – co vidíte, přesně to se založí.

**English**

- **A guide for new housing** (Housing → New housing). A cabinet, a rack or a
  single terrarium is built from the few figures you take with a tape measure,
  and a drawing to scale beside the form follows every figure. Nothing is
  saved until you press Create.
- **A cabinet level by level from the bottom**: outer size, panel, plinth, then
  the levels – what each holds and how tall it is. A rack level divides itself
  into shelves and columns with the cabinet's boards, and every box gets its
  code (`S2-1-3B`). An inner depth, when given, becomes the floor of the
  terrariums and incubators; without it the floor stays unmeasured, nothing is
  guessed.
- **A rack on its own** with a tub from the catalogue or of its own size, and
  **a terrarium, incubator or quarantine box on its own** with its floor. Box
  codes 1A, A1 or 1-1, a room from the list or a new one.
- **What does not fit is shown and not created**: levels taller than the inside
  and by how much, a tub wider than its column or taller than its shelf. A name
  or box code that already exists refuses the whole plan, so nothing is ever
  left half built.
- The preview is the real build, made with the same functions as the housing
  import and then not kept: what you see is exactly what is created.
## 0.0.39

**Česky**

- **Entity v Home Assistantu pro automatizace a nástěnky**, všechny pod jedním
  zařízením „HerpKeeper“: kolik zvířat je dnes na řadě ke krmení, kolik
  připomínek je na řadě, zásoba každé velikosti krmiva, nízká zásoba (se
  seznamem velikostí), stáří nejstarší dávky cvrčků, dny do příštího líhnutí
  a čas poslední zálohy.
- **S MQTT brokerem (doplněk Mosquitto) přes MQTT discovery**: entity mají
  stálé id, a když se HerpKeeper zastaví, hned přejdou na „nedostupné“. Změna
  se pošle do minuty, všechno znovu každých pět minut; broker, který spadne,
  se připojuje znovu s čekáním až pět minut. **Bez brokeru přes REST API**
  každých pět minut (takové entity HA po svém restartu do dalšího kola
  zapomene a nemají zařízení).
- Velikost krmiva, kterou už nechováte, z Home Assistantu zmizí.
- Nová volba `ha_entities` (výchozí zapnuto).
- Plán krmiva teď řekne, kolik zvířat nemá určenou velikost kořisti a do
  součtů se proto nepočítá.

**English**

- **Entities in Home Assistant for automations and dashboards**, all under one
  device, "HerpKeeper": animals due to be fed today, reminders due, the stock
  of every feeder size, low stock (with the sizes listed), the age of the
  oldest cricket batch, days to the next hatch, and when the last backup ran.
- **With an MQTT broker (the Mosquitto add-on), through MQTT discovery**: the
  entities keep their ids, and they go unavailable the moment HerpKeeper stops.
  A change is sent within a minute, everything again every five minutes; a
  broker that goes down is reconnected with a wait of up to five minutes.
  **Without a broker, through the REST API** every five minutes (Home
  Assistant forgets those at its own restart until the next round, and they
  have no device).
- A feeder size you no longer keep disappears from Home Assistant.
- New option `ha_entities` (on by default).
- The feed plan now says how many animals have no prey size worked out and so
  are not counted in the totals.

## 0.0.38

**Česky**

- **Plán krmiva na dva týdny** (Krmivo → Plán krmiva na dva týdny). U každého
  zvířete, jehož základem jsou hlodavci, spočítá krmení v intervalu druhu od
  posledního přijatého krmení a velikost kořisti podle jeho poslední váhy.
  Pro každou velikost ukáže potřebu na 7 a 14 dní, kolik je jich dnes ve
  vrzích a první den, kdy krmivo chybí, i s počtem krmení, na která nezbude.
- **Vrhy v plánu rostou.** Plán jde den po dni, vrhy stárnou a přecházejí do
  dalších velikostí a každé krmení se bere z nejstaršího vrhu správné
  velikosti. Nenarozené vrhy a koupené mražené hlodavce plán nepočítá.
- **Výpadek do 14 dní je připomínka** na obrazovce Připomínky i v ranní
  notifikaci.
- Nová volba `prey_percent`: vaše pravidlo pro velikost kořisti v procentech
  váhy zvířete (výchozí 10). Plán vybere velikost, jejíž typická váha je
  nejblíž; při shodě menší. Zvíře bez vážení nebo velikosti bez typické váhy
  plán vypíše zvlášť, nic si nedomýšlí.

**English**

- **A feed plan for two weeks** (Feeders → Feed plan for two weeks). For every
  animal whose staple is rodents it counts the feeds on the species' interval
  from the last accepted feed, and the prey size from its last weighing. For
  each size it shows what is wanted in 7 and 14 days, how many are in the
  litters today, and the first day a feed goes uncovered, with how many feeds
  go short.
- **The litters grow in the plan.** It walks the fortnight day by day, ages the
  litters into their next sizes, and takes each feed from the oldest litter of
  the right size. Litters not yet born and rodents bought frozen are not
  counted.
- **A shortfall within 14 days is a reminder**, on the Reminders screen and in
  the morning notification.
- New option `prey_percent`: your rule for prey size as a percentage of the
  animal's weight (default 10). The plan picks the size whose typical weight is
  nearest, the smaller on a tie. An animal never weighed, or sizes without a
  typical weight, are listed apart; nothing is guessed.

## 0.0.37

**Česky**

- **Připomínky a notifikace do telefonu přes Home Assistant.** Nová obrazovka
  Připomínky ukazuje, co je na řadě: zvířata ke krmení, zvířata dlouho
  nevážená, údržbu, snůšky tři dny před oknem líhnutí, velikosti krmiva pod
  hranicí nebo v nesouladu a starou dávku cvrčků. To všechno se počítá ze
  záznamů, nic z toho se neukládá.
- **Vlastní připomínky**: veterinář ve čtvrtek, zářivka k objednání. Jednou,
  nebo opakovaně po zadaném počtu dní, ke zvířeti, nebo k ničemu konkrétnímu.
  Opakovaná se po odškrtnutí posune o celé kroky od svého termínu. Připomínky,
  které už jsou na řadě, se ukazují i na přehledu.
- **Notifikace**: s vyplněnou volbou `notify_service` odejde každé ráno
  v `notify_time` (výchozí 08:00) jedna zpráva se vším novým; vlastní
  připomínky přijdou ve svůj čas. Každá věc odejde jednou – totéž zvíře se
  stejným termínem podruhé ne, nový termín ano. Velikost krmiva, která dojde
  znovu po doplnění, je znovu zpráva. Klepnutí otevře panel. Tlačítko „Poslat
  zkušební notifikaci“ hned ukáže, jestli služba funguje. Bez služby se nic
  neposílá a vše je vidět jen v panelu.
- Nové volby `notify_time` a `weigh_every_days` (výchozí 30 dní, 0 připomínky
  vážení vypne). Název služby jde zadat s `notify.` i bez něj.
- Karta zvířete byla na telefonu širší než obrazovka (430 px na 390 px) už
  od dřívějších verzí; stránka teď drží šířku displeje.
- Migrace 0012: připomínka nemusí patřit zvířeti ani místu, nová tabulka
  odeslaných notifikací.

**English**

- **Reminders and notifications to your phone through Home Assistant.** A new
  Reminders screen shows what is due: animals to feed, animals not weighed for
  a while, upkeep, clutches three days before their hatching window, feeder
  sizes below their threshold or counting below zero, and an old batch of
  crickets. All of it is worked out from the records; none of it is stored.
- **Your own reminders**: the vet on Thursday, a tube to order. Once, or every
  so many days, about an animal or about nothing in particular. A repeating one
  moves on by whole steps from its due date when you tick it off. Reminders
  already due show on the overview too.
- **Notifications**: with `notify_service` set, one message with everything new
  goes out every morning at `notify_time` (default 08:00); your own reminders
  go at their own time. Each thing goes out once – the same animal on the same
  due date not twice, a new due date again. A feeder size that runs low again
  after it was topped up is news again. A tap opens the panel. "Send a test
  notification" shows at once whether the service works. Without a service
  nothing is sent and everything is shown in the panel only.
- New options `notify_time` and `weigh_every_days` (default 30 days, 0 turns
  weighing reminders off). The service name works with or without `notify.`.
- The animal card was wider than a phone (430 px on a 390 px screen) since
  earlier versions; the page now keeps to the width of the display.
- Migration 0012: a reminder need not belong to an animal or a place, and a
  new table records the notifications sent.

## 0.0.36

**Česky**

- **Rodokmen na kartě zvířete, tři generace zpět.** Rodiče, prarodiče
  a praprarodiče: u každého kód, jméno a morf, s odkazem na jeho kartu. Místo,
  které nikdo nezapsal, je vidět jako „není známo“, nic nechybí a nic nespadne.
  Zvíře bez zapsaných rodičů rodokmen nemá, stejně jako dosud.
- **Zvíře, které je v rodokmenu víckrát, je označené** („2× v rodokmenu“)
  s vysvětlivkou: jde o liniovou plemenitbu, nebo o chybně zapsaného rodiče.
- Předek odebraný ze seznamu zvířat v rodokmenu zůstává, jen bez odkazu.
- Rodokmen se načte třemi dotazy do databáze, po jednom na generaci, ne
  čtrnácti. Chybný záznam, ve kterém je zvíře vlastním předkem, nezpůsobí
  zacyklení.

**English**

- **A pedigree on the animal card, three generations back.** Parents,
  grandparents and great-grandparents, each with identifier, name and morph and
  a link to its card. A place nobody recorded shows as "unknown"; nothing is
  missing and nothing fails. An animal with no recorded parents has no pedigree,
  as before.
- **An animal that appears more than once is marked** ("2× in this pedigree")
  with a note: that is line breeding, or a parent recorded wrongly.
- An ancestor removed from the animal list stays in the pedigree, without a
  link.
- The pedigree is read in three queries, one per generation, not fourteen. A
  record that makes an animal its own ancestor cannot make it loop.

## 0.0.35

**Česky**

- **Rychlý zápis si pamatuje, jak zvíře krmíte.** „Nakrmeno“ jedním klepnutím
  dřív u hada vždy zapsalo rozmraženou kořist. Teď zapíše způsob z posledního
  krmení toho zvířete (živá, usmrcená, rozmražená) a stejně je předvyplněný
  i výběr v podrobném zápisu. Kdo krmí živými, řekne to jednou. U zvířete bez
  takového záznamu se nic nepředpokládá a pole zůstane prázdné.
- Pozor na starší záznamy: krmení zapsaná jedním klepnutím do verze 0.0.34 nesou
  „rozmražená“. Pokud krmíte jinak, zvolte jednou správný způsob v podrobném
  zápisu a dál už se drží.
- **Krajta královská a užovka červená: „usmrcené či rozmražené“, ne jen
  „rozmražené“.** Všech pět dohledaných zdrojů (ReptiFiles, RSPCA, LafeberVet,
  Chicago Exotics Animal Hospital, PetMD) doporučuje usmrcenou nebo rozmraženou
  kořist, protože živý hlodavec může hada vážně pokousat. Tahle věta je teď
  v příručce i v jídelníčku krajty. Že by živá kořist byla vhodnější, netvrdí
  žádný z nich; aplikace ale krmení živou kořistí plně eviduje.
- Svislá fotka druhu nebo rostliny už nezabere dvě obrazovky; výška je omezená.

**English**

- **The quick log remembers how the animal is fed.** One tap on "Fed" used to
  record every snake's prey as frozen and thawed. It now records the way the
  animal was last fed (live, prekilled, frozen and thawed), and the detailed
  form starts on the same choice. A keeper who feeds live says so once. An
  animal with nothing on record gets no guess; the field stays empty.
- Mind older records: feeds recorded by one tap up to 0.0.34 say "frozen and
  thawed". If that is not how you feed, pick the right way once in the detailed
  form and it sticks.
- **Ball python and corn snake: "pre-killed or thawed", not "thawed" alone.**
  All five sources found (ReptiFiles, RSPCA, LafeberVet, Chicago Exotics Animal
  Hospital, PetMD) recommend pre-killed or thawed prey, because a live rodent
  can bite the snake badly. That sentence is now in the care sheet and the ball
  python's menu. None of them says live prey is better; the add-on records live
  feeding in full all the same.
- A portrait photo of a species or a plant no longer fills two screens; its
  height is capped.

## 0.0.34

**Česky**

- **Každá rostlina má fotku.** 81 fotografií z Wikimedia Commons, jen s volnými
  licencemi, u každé ověřený autor a licence. Krmná rostlina je vyfocená tak, jak
  se trhá nebo kupuje; jedovatá tak, jak roste, aby se podle ní dala poznat ve
  výběhu. Seznam rostlin má u každé náhled, karta rostliny velkou fotku
  s autorem, licencí a zdrojem.
- **Želva zelenavá a želva žlutohnědá ovoce nedostávají.** Rešerše 20 zdrojů:
  britské organizace specializované na želvy a Royal Veterinary College
  doporučují ovoce nepodávat vůbec, české chovatelské weby a veterináři ho občas
  jako pamlsek připouštějí. Obě strany mají dva a více zdrojů, a tak platí
  přísnější - v jídelníčku, u všech jedenácti druhů ovoce i v chovatelské
  příručce, a text uvádí, že se zdroje rozcházejí.
- **Z příručky želvy zelenavé zmizelo, že ovoce způsobuje pyramidování krunýře
  a poškození ledvin.** Ani jeden zdroj to netvrdí. Zůstalo, co zdroje uvádějí:
  hodně cukru, zažívací potíže, průjem a přemnožení střevních parazitů.
- Nezměněný dodaný řádek převezme opravu při startu; co chovatel upravil,
  zůstane.

**English**

- **Every plant has a photograph.** 81 pictures from Wikimedia Commons, free
  licences only, each checked for its author and licence. A plant to feed is
  shown as it is picked or bought; a poisonous one as it grows, so it can be
  told apart in a pen. The plant list has a thumbnail beside each, the plant
  card the picture with its author, licence and source.
- **No fruit for Hermann's and spur-thighed tortoises.** Twenty sources were
  read: the UK tortoise organisations and the Royal Veterinary College advise
  against fruit altogether, Czech keeper sites and vets allow it as a rare
  treat. Both sides have two sources or more, so the stricter one holds - on the
  menu, on all eleven fruits and in the care sheet - and the text says the
  sources disagree.
- **The Hermann's care sheet no longer blames fruit for pyramiding and kidney
  damage.** No source says so. What the sources do say stays: a lot of sugar,
  digestive upset, diarrhoea and an overgrowth of gut parasites.
- An untouched shipped row takes the correction at the next start; one the
  keeper has edited is left alone.

## 0.0.33

**Česky**

- **Každý dodaný druh má fotku.** 21 fotografií z Wikimedia Commons, jen s
  volnými licencemi (CC0, public domain, CC BY, CC BY-SA). U každé je ověřený
  autor, licence a to, že na ní je opravdu daný druh; u druhů s barevnými
  morfami je to přírodní zbarvení.
- **Katalog** ukazuje u každého druhu náhled s autorem, **karta druhu** velkou
  fotku s autorem, licencí a odkazem na zdroj, jak to licence vyžadují. Autor,
  který si přál vlastní řádek kreditu, ho dostal přesně.
- **Zvíře bez vlastní fotky** ukazuje v seznamu fotku svého druhu, označenou
  jako ilustrační. Vlastní nahraná fotka má vždy přednost.
- Fotky jsou zmenšené na 800 px, bez metadat, celkem asi 2,5 MB; seznam autorů
  a licencí je v `static/species/ATTRIBUTION.md`.

**English**

- **Every shipped species has a photograph.** 21 pictures from Wikimedia
  Commons, free licences only (CC0, public domain, CC BY, CC BY-SA). Each was
  checked for its author, its licence and that it shows the species; where a
  species comes in colour morphs, the picture shows the wild colouring.
- **The catalogue** shows a thumbnail with the author beside each species, and
  **the species card** the picture with its author, licence and source, as the
  licences ask. An author who asked for a credit line of their own gets exactly
  that line.
- **An animal with no photograph of its own** shows its species' picture in
  the list, marked as a picture of the species. A photograph of the animal
  itself always comes first.
- The pictures are 800 px wide, stripped of metadata, about 2.5 MB together;
  the authors and licences are listed in `static/species/ATTRIBUTION.md`.

## 0.0.32

**Česky**

- **Katalog rostlin.** Dodává se 81 rostlin: 54, kterými lze krmit želvu nebo
  agamu - pampeliška, jitrocel, sléz, ibišek, opuncie, zelenina a ovoce z
  obchodu - a 27 jedovatých, které nesmí růst tam, kde zvíře žije: pryskyřník,
  náprstník, konvalinka, tis, břečťan, oleandr, starček a další. Každá rostlina
  má kartu s tím, co se zkrmuje nebo co je jedovaté, proč, a se zdroji; české
  názvy jsou ověřené ve dvou botanických zdrojích.
- **Každý druh má u každé rostliny hodnocení** na škále rostlinných databází:
  volně, s mírou, střídmě, nikdy. Dodává se 303 hodnocení pro želvu
  zelenavou, želvu žlutohnědou, želvu ostruhatou, želvu pardálí a agamu
  vousatou, každé ze dvou nezávislých zdrojů; kde se zdroje rozešly dva proti
  dvěma, platí přísnější varianta. Rostlina, kterou hodnotil jen jeden zdroj -
  kopřiva, lichořeřišnice, sedmikráska, řebříček a dalších devět - v katalogu
  není, místo aby se hádalo.
- **Karta druhu ukazuje rostliny podle hodnocení** a hodnocení se tam dá
  změnit. Karta hada panel rostlin nemá.
- **Jedovaté rostliny mají vlastní seznam** pro kontrolu venkovního výběhu nebo
  osázeného terária. Jedovatá rostlina není potravou pro nic.
- **Formulář krmení našeptává rostliny** v poli „Co přesně“: jen ty, které má
  druh hodnocené jinak než „nikdy“, a jen ve skupinách, které nabízí jeho
  jídelníček. Cokoli jiného jde pořád napsat. Druh bez jakéhokoli hodnocení
  dostane nabídku všech rostlin, které nejsou jedovaté.
- **Želva pardálí ovoce nedostává vůbec.** Zdroje se dělí dva proti dvěma, zda
  snese trochu; jídelníček teď drží přísnější stranu, stejně jako hodnocení
  rostlin a chovatelská příručka.
- Rostliny i hodnocení může chovatel měnit; odebraná dodaná rostlina se už
  nevrátí.
- Changelog se od této verze píše česky i anglicky.

**English**

- **A catalogue of plants.** 81 plants ship: 54 a tortoise or a bearded dragon
  can be fed - dandelion, plantain, mallow, hibiscus, opuntia, the shop greens
  and fruit - and 27 poisonous ones that must not grow where it lives:
  buttercup, foxglove, lily of the valley, yew, ivy, oleander, ragwort and the
  rest. Each plant has a card with what is fed or what is poisonous, why, and
  the sources behind it; the Czech names were checked in two botanical sources
  each.
- **Each species says what it makes of each plant**, on the scale the plant
  databases use: feed freely, in moderation, sparingly, never. 303 verdicts ship
  for the two Mediterranean tortoises, the sulcata, the leopard tortoise and
  the bearded dragon, each read in at least two independent sources; where two
  levels each had two sources behind them, the stricter one is kept. A plant
  only one source graded - nettle, nasturtium, daisy, yarrow and nine more - is
  left out rather than guessed at.
- **The species card lists its plants by verdict**, and the verdicts can be
  changed there. A snake's card has no plant panel.
- **Poisonous plants have a list of their own**, for checking an outdoor pen
  or a planted terrarium. A poisonous plant is never food for anything.
- **The feed form suggests plants** in "What exactly": only the ones the
  species is rated for, short of never, in the food groups its menu offers.
  Anything else can still be typed. A species nobody has rated any plant for
  is offered every plant that is not poisonous.
- **Fruit is never for a leopard tortoise.** The sources split two against two
  on whether a little is tolerable; the menu now keeps the stricter side, as the
  plant verdicts and the care sheet already did.
- Plants and verdicts are the keeper's to change; a shipped one taken away
  stays away.
- From this version on the changelog is written in Czech and in English.

## 0.0.31

**Česky**

- **Řebříček už není u želvy zelenavé uvedený jako základní luční bylina.** The
  Tortoise Table ho hodnotí jako „nekrmit“ - obsahuje furokumariny, které mohou
  pod UVB poškodit oči - a druhý zdroj, který by to rozhodl jedním nebo druhým
  směrem, chybí, takže ho jídelníček ani chovatelská příručka neuvádějí, místo
  aby ho doporučovaly.
- **Jídelníček uvádí, který důvod patří ke které zelenině.** Špenát a mangold
  se omezují kvůli šťavelanům, brukvovitá zelenina kvůli goitrogenům;
  poznámka dřív přisuzovala oba důvody všem třem.
- Pokud dodaný řádek jídelníčku nebo chovatelskou příručku nikdo nezměnil,
  oprava se do nich propíše při příštím startu; co chovatel upravil, zůstane,
  jak je.

**English**

- **Yarrow is no longer named as a staple weed for Hermann's tortoise.** The
  Tortoise Table rates it "do not feed" - it carries furocoumarins, which can
  hurt the eyes under UVB - and no second source settles it either way, so it
  is left out of the menu and the care sheet rather than recommended.
- **The menu says which reason goes with which vegetable.** Spinach and chard
  are limited for their oxalates and brassicas for their goitrogens; the note
  used to put the two reasons on all three.
- A shipped menu line or care sheet nobody has changed takes the correction at
  the next start; one the keeper has edited is left as it is.

## 0.0.30

**Česky**

- **Katalog ví, čím se dá vystlat dno boxu.** Dodává se čtrnáct substrátů - od
  osikových hoblin a kokosové štěpky přes zeminovou směs a rašeliník až po holé
  dno - a karta každého druhu uvádí, na kterém z nich ho chovat nejlépe, který
  postačí a na kterém ho nechovat nikdy, i s důvodem. Pro 21 dodaných druhů je
  připraveno 89 takových hodnocení ze stejných zdrojů jako zbytek katalogu;
  hodnocení, které nepotvrdil druhý zdroj, tam není.
- **Cedr a borovice se nehodí pro žádný druh.** Jsou to jediné dva substráty
  hodnocené pro všechny druhy najednou, protože je každý chovatelský zdroj
  uvádí mezi substráty, kterým je třeba se vyhnout. Vlastní hodnocení druhu na
  jeho kartě má přednost před hodnocením pro všechny druhy.
- **Neohodnocený neznamená nevhodný.** Substrát, pro který druh nemá hodnocení,
  na jeho kartě chybí a karta to uvádí, místo aby se hádalo jedním nebo druhým
  směrem.
- **Díl „Substrát“ říká, o jaký substrát jde.** Díl druhu „Substrát“ může
  u místa odkazovat na substrát z katalogu. Formulář řadí nahoru substráty
  nejlépe hodnocené pro toho, kdo tam bydlí, a nevhodné až na konec; místo se
  substrátem, na kterém některý z jeho obyvatel nesmí nikdy být, to ukáže na
  své kartě i s důvodem. Uložení se neodmítne - změnit to je na chovateli,
  který vanu připravil.
- **Substráty i hodnocení může chovatel měnit.** Nové substráty jde přidávat,
  hodnocení druhu měnit na jeho kartě a odebraný dodaný substrát se už nevrátí.
  Substrát, který ještě některé místo používá, odebrat nejde.

**English**

- **The catalogue knows what a box can be floored with.** Fourteen substrates
  ship - from aspen and coconut husk chips to a soil mix, sphagnum and a bare
  floor - and each species card says which of them it is best kept on, which
  will do and which it should never be kept on, with the reason. The 21
  shipped species come with 89 such ratings, read in the same sources as the
  rest of the catalogue; a rating no second source backed is not there.
- **Cedar and pine are wrong for everything.** They are the only two substrates
  rated for every species at once, because every care source lists them among
  the substrates to avoid. A species' own rating on its card overrides the one
  for every species.
- **Not rated is not unsuitable.** A substrate a species has no rating for is
  left off its card, which says so, instead of being guessed at either way.
- **A substrate part says what it is.** A part of the substrate kind in a place
  can name the substrate from the catalogue. The form lists the ones rated best
  for whoever lives there first and the wrong ones last, and a place holding a
  substrate that one of its occupants should never be on shows it on its card,
  with the reason. Saving it is not refused - the keeper who put the tub
  together is the one to change it.
- **Substrates and ratings are the keeper's to change.** New substrates can be
  added, the ratings of a species changed on its card, and a shipped substrate
  taken away stays away. One that a place still uses cannot be taken away.

## 0.0.29

**Česky**

- **Krmení odepíše zkrmené ze zásoby.** Formulář krmení má jedinou volbu pro
  to, co se zkrmilo a odkud to je: vrh myší v odchovném boxu, velikost švábů
  v jednom boxu nebo velikost odjinud, která se neodepisuje odnikud - třeba
  sáček mražených myší z obchodu. Nabízí se jen to, co ještě zbývá, a jen to,
  co druh žere, takže krajta královská vidí vrhy a agama vousatá box se šváby.
  Krmení i pohyb se zapisují v jedné transakci: pokud se pohyb zapsat nepodaří,
  neuloží se ani krmení.
- **Myš se vždy odepisuje z vrhu.** Velikost určí vrh - tu, kterou má v den
  krmení - a pohyb ji zaznamená, takže šest osrstěných myší zkrmených v březnu
  se v červnu pořád ukazuje jako osrstěné. Samotná velikost se z kolonie
  hlodavců nikdy neodepisuje, protože by pak žádnému vrhu kus neubyl.
- **Když dochází zásoba, krmení se stejně zapíše.** Počet, který klesne pod
  nulu, je nesoulad; přehled ho teď ukáže i s velikostí, které se týká, a vyzve
  k přepočítání boxu. Jsou tam vypsané i velikosti pod nastavenou hranicí,
  vedle počtu chovaných kusů každého krmného druhu.
- **Odmítnutou živou kořist jde vrátit do zásoby.** Jedno klepnutí na časové
  ose ji zapíše zpět do vrhu nebo boxu, ze kterého pochází - a to jen jednou.
  Odmítnutá rozmražená kořist se vyhazuje, takže se u ní vrácení nenabízí,
  stejně jako u kořisti, která byla sežrána.
- **Krmení vzaté zpět vrátí zásobu.** Vrácení krmení tlačítkem „Vrátit“ i jeho
  pozdější smazání z časové osy odstraní také pohyb, který krmení zapsalo,
  takže vrh nebo box má zase tolik, kolik měl předtím.

**English**

- **A feed takes what it fed off the stock.** The feed form has one choice for
  what was fed and where it came from: a litter of mice in a grow-out box, a
  size of roaches in one bin, or a size from elsewhere - a bag of frozen mice
  from the shop - which takes nothing off anything. Only what is left and only
  what the species eats is offered, so a ball python sees the litters and a
  bearded dragon the roach bin. The feed and the movement are written in one
  transaction: if the movement cannot be written, the feed is not stored
  either.
- **A mouse always comes off a litter.** The litter decides the size - the size
  it is on the day of the feed - and the movement records it, so six fuzzies fed
  in March still read as fuzzies in June. A size on its own is never taken off a
  rodent colony, because no litter would count one fewer.
- **Running short does not stop a feed from being recorded.** A count that goes
  below nothing is a mismatch, and the overview now says so with the size it is
  in and asks for the bin to be counted. Sizes below the threshold set for them
  are listed there as well, next to how many of each feeder species are kept.
- **Refused live prey can be put back.** One tap on the timeline writes it back
  into the litter or bin it came out of - once. Thawed prey that was refused is
  thrown away and is not offered; neither is prey that was eaten.
- **Taking a feed back gives the stock back.** Undoing a feed, or removing it
  from the timeline later, removes the movement it wrote as well, so the litter
  or bin counts what it held before.

## 0.0.28

**Česky**

- **Každý druh má jídelníček a formulář krmení se z něj skládá.** Jídelníček
  tvoří hodnocení jednotlivých skupin potravy - základ, občas, výjimečně,
  nikdy - s poznámkou, o co se opírá. Dodané druhy ho mají připravený: 83 řádků
  ze stejných zdrojů jako zbytek katalogu. Zapsaný jídelníček je uzavřený
  seznam: želvě zelenavé se nabídne listová zelenina a luční byliny, květy,
  seno a všechno ostatní, co žere, ale nikdy myš, ať už někdo zapsal „hlodavci:
  nikdy“, nebo ne. Druhu, kterému jídelníček nikdo nezapsal, se nabízí všechno,
  protože co žere, ví chovatel, a ne add-on.
- **Krmení zaznamená, co se zkrmilo, a jen to, co k němu patří.** Jedno
  klepnutí na „Nakrmeno“ zapíše základ jídelníčku. Delší formulář se ptá na
  skupinu, velikost z krmných chovů, počet - nejvýš 20 kusů celé kořisti nebo
  200 kusů hmyzu - a také na to, jestli byla kořist živá a čím byl hmyz
  poprášený. Želvy se formulář neptá na počet, stav kořisti ani svlek a délka
  se u ní měří po krunýři. Salát se už neukládá jako „1 ×, rozmražená“.
- **Krmení, které jídelníček vylučuje, se odmítne** a jedna věta vysvětlí
  proč - myš pro želvu, velikost švábů jako „listová zelenina“, padesát myší
  naráz. Kontrola běží na serveru, takže stará záložka prohlížeče i ručně
  poskládaný požadavek dostanou stejnou odpověď.
- **Jídelníček jde upravit na kartě druhu.** Řádek, který chovatel změní, je od
  té chvíle jeho a seed ho nechá být; řádky, na které nesáhl, dál dostávají
  opravy. Krmný druh teď uvádí svou skupinu potravy a takový, který nikdo
  nezařadil, se nabízí jen tam, kde není zapsaný žádný jídelníček.
- **Odebraný dodaný druh se už nevrátí.** Dosud ho seed při příštím startu
  vrátil i s klimatem, ustájením a jídelníčkem. Totéž platilo pro krmný druh
  a platilo by i pro odebraný řádek jídelníčku. Add-on si teď pamatuje, co
  chovatel odebral.
- **Kód dodaného druhu už nejde změnit.** Seed hledá druh podle kódu;
  přejmenovaný druh by se dodal znovu vedle sebe sama a oba by se přetahovaly
  o značku, až by add-on odmítl nastartovat. Kdyby nové vydání katalogu někdy
  chtělo značku, kterou už má vlastní druh chovatele, dodaný druh teď počká
  a add-on nastartuje.
- **Druhy se řadí podle názvu** v jazyce čtenáře ve formuláři zvířete i na
  archu štítků a nové zvíře má předvybraný druh, kterého je v chovu nejvíc.

**English**

- **Each species has a menu, and the feed form is built from it.** A diet is a
  verdict per group of food - staple, now and then, as a treat, never - with a
  note on what it rests on. The shipped species come with theirs, 83 lines read
  in the same sources as the rest of the catalogue. A written menu is a closed
  list: a Hermann's tortoise is offered leafy greens and weeds, flowers, hay
  and the rest of what it eats, and never a mouse, whether or not anyone wrote
  "rodents: never" down. A species nobody has written a menu for is offered
  everything, because the keeper knows what it eats and the add-on does not.
- **A feeding says what was fed, and only what fits it.** One tap on "Fed"
  records the staple of the menu. The longer form asks for the group, the size
  from the feeder room, how many - up to 20 whole prey or 200 insects - whether
  it was alive, and what the insects were dusted with. A tortoise is not asked
  for a count, a prey state or a shed, and its length is taken along the shell.
  A salad is no longer stored as "1 ×, frozen and thawed".
- **A feed the menu rules out is refused**, with a sentence saying so - a mouse
  for a tortoise, a roach size under "greens", fifty mice at once. The check
  runs on the server, so an old tab or a hand-made post gets the same answer.
- **The menu can be changed from the species card.** A line the keeper changes
  becomes theirs and the seed leaves it alone; the lines they did not touch
  keep receiving corrections. A feeder species now says what it is eaten as,
  and one nobody has placed is offered only where no menu is written.
- **A shipped species taken away stays away.** Until now the seed put a removed
  species back at the next start, with its climate, housing and menu. The same
  was true of a feeder species, and would have been of a removed menu line. The
  add-on now remembers what the keeper took away.
- **The code of a shipped species can no longer be changed.** The seed finds a
  species by its code; one renamed would have been shipped again next to
  itself, and the two would have fought over the prefix until the add-on
  refused to start. Should a new edition of the catalogue ever want a prefix a
  keeper's own species already has, the shipped species now waits and the
  add-on starts.
- **Species are listed by name** in the reader's language on the animal form and
  the label sheet, and a new animal starts on the species kept most.

## 0.0.27

**Česky**

- **V katalogu je dvacet jedna druhů** místo tří. Hadi: krajta královská,
  užovka červená, korálovka kalifornská, hroznýš královský, užovka proužkovaná.
  Ještěři: agama vousatá, gekončík noční, pagekon řasnatý, chameleon jemenský,
  tilikva obrovská. Suchozemské želvy a jedna vodní: želva zelenavá,
  žlutohnědá, pardálí a ostruhatá, želva nádherná. Obojživelníci: axolotl
  mexický, rohatka ozdobná, rosnička siná. Bezobratlí: sklípkan kadeřavý,
  mnohonožka obrovská, stonožka rodu *Scolopendra*. Ke každému druhu je
  chovatelská příručka v obou jazycích a zdroje, ze kterých vznikla - šest až
  sedmnáct na druh.
- **Každý údaj pochází nejméně ze dvou nezávislých zdrojů a tam, kde se dva
  najít nepodařilo, je pole prázdné.** Zůstávají tak skutečné mezery: u žádného
  z hadů není hmotnost dospělce, u korálovky chybí údaje o inkubaci
  a u hroznýše index UV záření. Mezera se zobrazí jako „neuvedeno“; číslo by
  vypadalo jako fakt.
- **Cílové teplo a vlhkost** se dodávají s druhem, podle role a části roku -
  želva zelenavá dostane i zimování. Seed vždy jen doplní chybějící cíl, takže
  chovatel, který si zapsal vlastní, si ho ponechá a oprava dodaného rozsahu se
  dostane do čerstvé instalace, místo aby posunula číslo, na které se už někdo
  může spoléhat.
- **Velikostní pásma pro osm z nových druhů.** Pásmo, které neříkalo, pro která
  zvířata platí - podlaha pro „dospělce“ bez udané hmotnosti -, se vynechalo,
  místo aby se použilo i na čerstvě vylíhlé mládě, což by pásmo bez hranic
  udělalo. V chovatelské příručce ta podlaha zůstává; panel podle ní jen
  neposuzuje box. Mezera mezi dvěma pásmy je velikost, kterou nikdo nepotvrdil,
  a panel u ní uvede „neznámé“, místo aby si vypůjčil nejbližší pásmo.
- **Každý chráněný druh uvádí své zařazení.** Všechny druhy v příloze A nebo B
  mají krátké, neutrální vysvětlení, co zařazení znamená v České republice,
  i se zdrojem, ze kterého pochází. Želva nádherná uvádí, že je na unijním
  seznamu invazních nepůvodních druhů, což je jiný režim než přílohy a pro ni
  ten podstatný.
- **Čeština prošla korekturou řádek po řádku.** Změnilo se 224 z 324 řetězců
  a několik změn bylo víc než typografie: stonožka *kouše*, ne *bodá*; had má
  brýle, ne víčka; larva prodávaná jako krmivo je bráněnka hnědá, ne bzučivka;
  a chameleon vylučuje uráty, ne močovinu. Kde čeština říkala něco, co
  angličtina ne, říká teď totéž co angličtina.
- **Vyřešilo se pět míst, kde si rešerše sama odporovala**: údaj o výhřevném
  místě, který uváděl jen dolní mez vlastního rozsahu, věta o délce života,
  která si protiřečila, mnohonožka, které v jednom oddílu přibývá při svlékání
  jeden článek a v jiném několik, noční „pokles“, který žádným poklesem nebyl,
  a období snášení, které trvalo „do července a dál do léta“. Kadeřávek nemá
  vysoký obsah šťavelanů - to má špenát - a u obou afrických želv je to
  opravené v obou jazycích.
- Čtyři druhy nemají interval krmení, na kterém by se shodly dva zdroje, ať už
  pro mláďata, nebo vůbec. Pole je povinné, protože určuje rozestup připomínek,
  takže obsahuje interval pro dospělce nebo sedm dní a chovatelská příručka to
  výslovně uvádí.

**English**

- **Twenty-one species in the catalogue** instead of three. Snakes: ball python,
  corn snake, California kingsnake, common boa, common garter snake. Lizards:
  bearded dragon, leopard gecko, crested gecko, veiled chameleon, blue-tongued
  skink. Tortoises and a turtle: Hermann's, spur-thighed, leopard and African
  spurred tortoise, red-eared slider. Amphibians: axolotl, Argentine horned
  frog, White's tree frog. Invertebrates: curly hair tarantula, giant African
  millipede, a *Scolopendra* centipede. Each has a care sheet in both languages
  and the sources it was written from - between six and seventeen per species.
- **Every figure was read in at least two independent sources, and where two
  could not be found the field is empty.** That leaves real holes: no grown-up
  weight for any of the snakes, no incubation figures for the kingsnake, no
  ultraviolet index for the boa. A hole reads as "not written down"; a number
  would have read as a fact.
- **Targets for warmth and humidity** come with the species, by role and by part
  of the year - a Hermann's tortoise gets its winter. The seed only ever adds a
  target that is missing, so a keeper who has written their own keeps it, and a
  correction to a shipped range reaches a fresh install rather than moving a
  number someone may be relying on.
- **Size bands for eight of the new species.** A band that did not say which
  animals it was for - an "adult" floor with no weight - was left out rather
  than applied to a hatchling, which is what an unbounded band would have done.
  The floor is still in the care sheet; the panel simply does not judge a box
  by it. A gap between two bands is a size nobody corroborated, and the panel
  says "not known" for it rather than borrowing the nearest band.
- **Each protected species says what its listing is.** Every species in Annex A
  or B carries a short, neutral statement of what the listing means in the
  Czech Republic, with the source it came from. The red-eared slider says it is
  on the EU list of invasive alien species, which is a different regime from
  the annexes and the one that matters for it.
- **The Czech was proofread line by line.** 224 of 324 strings changed, and a
  few of the changes were more than typography: a centipede *bites* and does not
  *sting*, a snake has eye caps and no eyelids, the larva sold as feed is the
  black soldier fly and not a blowfly, and a chameleon passes urates rather than
  urea. Wherever the Czech had said something the English did not, it now says
  what the English says.
- **Five places where the research disagreed with itself were resolved**: a
  basking figure that named only the bottom of its own range, a lifespan
  sentence that contradicted itself, a millipede that gains one segment per
  moult in one section and several in another, a night "drop" that was not one,
  and a laying season that ran "to July, and into the summer". Kale is not high
  in oxalate - spinach is - and that is corrected in both languages for both
  African tortoises.
- Four species have no feeding interval two sources agreed on, for juveniles or
  at all. The field is required, because it is the spacing of a reminder, so it
  takes the adult interval or seven days, and the care sheet says so in as many
  words.

## 0.0.26

**Česky**

- **Druh jde zapsat.** Add-on dosud znal přesně tři druhy a ty přicházely
  v souboru: většina chovatelů - ti, kdo chovají užovku červenou, gekončíka
  nočního nebo želvu zelenavou - ho nemohla používat vůbec. Teď je tu katalog
  a k němu formulář, pro chované druhy i pro ty, které se chovají jako krmivo.
- **Seed už nepřepisuje, co zapíšete.** `species`, `gene`, `named_combo`,
  `housing_rule`, `feeder_species` a `feeder_item` teď nesou, komu patří
  a jestli byly upravené. Seed zapíše, co chybí, dodaný řádek, na který nikdo
  nesáhl, srovná se souborem a všechno ostatní nechá být. Soubory výslovně
  říkají, ať si čísla upravíte podle vlastní praxe; dosud však další restart
  vrátil všechna zpátky a výjimkou byl jen `feeder_item.min_stock` - tentýž
  problém, jen tenkrát odhalený na jediném místě.
- **Druh má profil.** Do jaké velikosti dorůstá, jak dlouho žije, kdy je
  aktivní, kolik ultrafialového světla potřebuje a při jakém indexu, zda se
  svléká, zda se zimuje, jaké má nároky na chovatele, do které přílohy CITES
  a které přílohy EU patří, chovatelská příručka o osmi oddílech v obou
  jazycích a zdroje, ze kterých pochází každý údaj. Všechno je nepovinné: údaj,
  který nikdo nedokázal ověřit, zůstane prázdný a karta ukáže „neuvedeno“, což
  je pravda, místo čísla, které pravda být nemusí.
- **Zařazení se zapisuje jako fakt, nikdy jako rada.** Karta uvede přílohu
  CITES i přílohu EU, doplní, co přesně platí právě pro tento druh, a pak
  vyzve, ať si to ověříte u úřadu, který u vás vydává doklady.
- Tři dodané druhy prošly novou rešerší od nuly. Každý údaj, který je teď na
  jejich kartách, pochází nejméně ze dvou nezávislých zdrojů a tam, kde se dva
  najít nepodařilo, je pole prázdné. Inkubační okno krajty královské se mění
  z 52-60 dní na **58-62 dní při 31 °C**: starý údaj byl ve specifikaci bez
  jakéhokoli zdroje, nový stojí na dvou. Intervaly krmení zůstaly záměrně tak,
  jak byly dodány, protože jsou to rozestupy připomínek, ne tvrzení o zvířeti,
  a posunout interval chovateli pod rukama, když už ho používá, nic nepřinese.
- Do `species` se nepřidala žádná omezení CHECK. Přidat je do existující
  tabulky SQLite znamená tabulku přestavět a na tuhle tabulku ukazují `animal`,
  `gene`, `housing_rule`, `climate_target` i `named_combo` - ze stejného důvodu
  je nemá ani `enclosure`. Že minimum není vyšší než maximum, se místo toho
  kontroluje ve formuláři a při načítání seedu a obojí pokrývají testy.
- Chovatelská příručka se upravuje v jazyce, ve kterém je panel právě
  zobrazený, a druhý jazyk zůstane přesně tak, jak byl. Český chovatel, který
  opravuje český odstavec, tím o anglickém nic neřekl.
- Druh jde smazat, jen když na něj nic neukazuje: žádná zvířata včetně
  archivovaných a žádné geny. Krmný druh jde smazat, jen když ho nechová žádná
  kolonie, a zmizí s ním i jeho velikosti.
- **Šesté slovo se dvěma významy, zachycené testem, a ne snímkem obrazovky.**
  `Warmth and humidity` byl nadpisem oddílu chovatelské příručky i tabulky
  cílových rozsahů; tabulka teď nese nadpis `Target warmth and humidity`.
  `Name` už je jméno osoby a `Size` už je rozměr boxu, takže katalog se ptá na
  `Species name` a `Life stage`.

**English**

- **A species can be written down.** Until now the add-on knew exactly three,
  and they arrived in a file: anyone keeping a corn snake, a leopard gecko or a
  Hermann's tortoise - which is most keepers - could not use it at all. There is
  now a catalogue, and a form behind it, for the kept species and for the ones
  kept as food.
- **The seed stops undoing what you type.** `species`, `gene`, `named_combo`,
  `housing_rule`, `feeder_species` and `feeder_item` each carry who they belong
  to and whether they have been edited. The seed writes what is missing, brings
  a shipped row nobody has touched back in line with the file, and leaves
  everything else alone. The files say in as many words to adjust the numbers to
  your own practice; until now the next restart put every one of them back, and
  only `feeder_item.min_stock` was spared - the same problem, noticed once.
- **The species carries a profile.** How big it gets, how long it lives, when it
  is awake, how much ultraviolet it needs and at what index, whether it sheds,
  whether it is cooled over winter, what it asks of the keeper, which CITES
  appendix and which EU annex it falls under, a care sheet in eight sections in
  both languages, and the sources every figure was read in. All of it optional:
  a figure nobody could corroborate is left empty, and the card says "not
  written down", which is true, rather than a number, which might not be.
- **The listing is recorded as fact and never as advice.** The card names the
  appendix and the annex, adds whatever is precisely true of that species, and
  then says to check it with the authority that issues the papers where you live.
- The three shipped species were researched again from scratch. Every figure now
  on their cards was read in at least two independent sources, and where two
  could not be found the field is empty. The ball python's incubation window
  moves from 52-60 days to **58-62 days at 31 °C**: the old figure was in the
  specification with no source behind it, the new one is in two. The feeding
  intervals are deliberately left as they shipped, because they are the spacing
  of a reminder rather than a claim about the animal, and moving one under a
  keeper who is already using it buys nothing.
- No check constraints were added to `species`. Adding one to an existing SQLite
  table means rebuilding it, and `animal`, `gene`, `housing_rule`,
  `climate_target` and `named_combo` all point at it - which is the same reason
  `enclosure` has none. That a minimum is not above its maximum is checked in the
  form and in the seed loader instead, and both are covered by tests.
- The care sheet is edited in the language the panel is being read in, and the
  other language is left exactly as it was. A Czech keeper correcting a Czech
  paragraph has not said anything about the English one.
- A species goes only when nothing points at it: no animals, archived ones
  included, and no genes. A feeder species goes only when no colony keeps it,
  and its sizes go with it.
- **A sixth word carrying two meanings, caught by the test rather than by a
  screenshot.** `Warmth and humidity` was the heading of a care sheet section
  and of the table of targets; the table now reads `Target warmth and humidity`.
  `Name` is already a person's name and `Size` is already a box's dimension, so
  the catalogue asks for a `Species name` and a `Life stage`.

## 0.0.25

**Česky**

- Kolonii, ke které se nikdy nic nezapsalo, jde smazat. Jakmile na ni ukazuje
  vrh nebo pohyb, čísla na obrazovce Krmivo se už z těchto řádků počítala,
  takže se kolonie ukončí, a ne smaže - stejný rozdíl, jaký evidence už dělá
  mezi archivací a smazáním zvířete. Karta nabízí tlačítko, jen dokud je
  kolonie prázdná, ale nabídka není pojistka: vrh zapsaný z jiného telefonu
  mezi načtením stránky a stisknutím tlačítka se tady odmítne, místo aby se
  předpokládalo, že žádný není, a karta se vrátí s vysvětlením.

**English**

- A colony nothing has ever been written against can be taken away. The moment a
  litter or a movement points at it, the numbers on the stock screen were counted
  from those rows, so the colony is closed rather than removed - the same
  distinction the collection already makes between archiving an animal and
  deleting one. The card offers the button only while the colony is empty, but
  the offer is not the guard: a litter written from another phone between the
  page loading and the button being pressed is refused here rather than assumed
  away, and the card comes back saying so.

## 0.0.24

**Česky**

- Krmné kolonie. Obrazovka se vším, čím se dá krmit, a karta pro každou chovnou
  skupinu, odchovný box a box nakoupeného krmiva. Mastomysi, švábi argentinští
  i sklad cvrčků dostávají záznamy, které každý z nich skutečně potřebuje,
  místo jedné šablony natažené na všechny tři.
- Zásoba se počítá dvojím způsobem, protože jsou dva druhy zásoby. Kolonie
  hlodavců se počítá po vrzích: zbývá počet narozených plus pohyby zapsané
  k vrhu; do které velikosti to patří, se dopočítá z dnešního věku vrhu.
  Z holých, které se narodily před třemi týdny, jsou teď skokani a nikdo je
  nemusel přesouvat z jednoho řádku seznamu na jiný. Box se šváby a box
  s cvrčky se počítají jako součet pohybů, protože z pohledu záznamů v nich nic
  do jiné velikosti nedoroste.
- Pro vrh se nezapisuje pohyb `birth`. Specifikace chtěla oba vzorce najednou -
  součet pohybů i počet narozených plus pohyby - a oba zároveň platit nemůžou:
  pohyb narození by každé zvíře započítal dvakrát. Specifikace teď říká, který
  vzorec platí kde.
- Dávka cvrčků není tabulka. Nákup je pohyb s datem a cenou a to, kolik z něj
  v boxu ještě zbývá, se dopočítává: nejstarší se zkrmují první, takže co
  zbývá, patří k nejnovějším nákupům. Dávka starší než `cricket_max_age_days`,
  ve které ještě něco zbývá, se ukáže na první obrazovce. Když se cvrček zkrmí,
  nemusí se nic zapisovat, což je jediný způsob, jak udržet počet cvrčků
  pravdivý.
- Inventura boxu zapíše rozdíl a nic jiného. Inventura, která souhlasí se
  záznamy, nezapíše žádný pohyb, protože nulový pohyb je řádek historie, který
  říká, že se nic nestalo.
- Hranice pro každou velikost, nastavená na obrazovce Krmivo. Pod ní se
  velikost hlásí jako nízká; pod nulou jako chybná a nápravou je inventura.
  Nulová hranice nikdy nic neoznačí jako nízké a právě s ní se nová instalace
  dodává - varování před velikostí, kterou chovatel nepoužívá, je jen šum.
- Krmné druhy mají vlastní tabulku. Chovaný druh nese značku zvířat, dva
  intervaly krmení a inkubační okno, všechno povinné, a myš nemá nic z toho.
  Společná tabulka by znamenala vymýšlet pro každý krmný druh čtyři hodnoty
  a na každé obrazovce, která nabízí druh, pamatovat na vyřazení krmiva ze
  seznamu; stačí jeden zapomenutý filtr a šváb se nabízí jako druh nového hada.
- Velikosti nesou pořadí, ve kterém se zobrazují. Holé, osrstěné, skokan,
  odrostlé, dospělé není abecední pořadí a řadit podle věku jde jen u hlodavců.
- Druh kolonie nejde po jejím založení změnit. Každý pohyb a každý vrh, který
  se k ní zapsal, ukazuje na velikosti tohoto druhu, takže by to nebyla úprava,
  ale jiná kolonie.
- Názvy uložené v databázi - druhy, geny, pravidla ustájení, velikosti krmiva -
  se čtou přes jednu pomocnou funkci, a ne přes stejný fallback opsaný v osmi
  šablonách.

**English**

- Feeder colonies. A screen for what there is to feed with, and a card for every
  breeding group, grow-out box and bin of bought food. Mastomys, dubia and a
  store of crickets each get the records they actually need rather than one
  shape stretched over all three.
- The stock is counted two ways, because there are two kinds of stock. A rodent
  colony is counted by the litter: what is left is the number born plus the
  movements written against it, and which size that belongs to is worked out
  from the litter's age today. The pinkies born three weeks ago are hoppers now
  and nobody had to move them from one line of the list to another. A roach bin
  and a box of crickets are counted by the sum of their movements, because
  nothing in them grows into a different size as far as the records go.
- No `birth` movement is written for a litter. The specification asked for both
  formulas at once - the sum of the movements, and the number born plus the
  movements - and those cannot both hold: a birth movement would count every
  animal twice. The specification now says which applies where.
- A batch of crickets is not a table. A purchase is a movement with a date and a
  price, and how much of it is still in the box is worked out: the oldest are fed
  off first, so what is left belongs to the newest purchases. A batch past
  `cricket_max_age_days` with anything left in it is named on the first screen.
  Nothing has to be written down when a cricket is fed off, which is the only
  way a count of crickets stays true.
- Counting a bin writes the difference and nothing else. A count that agrees
  with the records writes no movement, because a movement of zero is a line of
  history that says nothing happened.
- A threshold per size, set on the stock screen. Below it the size reads as low;
  below nothing it reads as wrong, with the count as the way to fix it. A
  threshold of zero never calls anything low, which is what a fresh install
  ships with - a warning about a size the keeper does not use is noise.
- Feeder species live in a table of their own. A kept species carries a UID
  prefix, two feeding intervals and an incubation window, all required, and a
  mouse has none of them. Sharing the table would have meant inventing four
  values per feeder and remembering, in every screen that offers a species, to
  leave the food out of the list; one forgotten filter and a cockroach is on
  offer as the species of a new snake.
- The sizes carry the order they are shown in. Pinky, fuzzy, hopper, weaned,
  adult is not alphabetical order, and only the rodents have ages to sort by.
- A colony's species cannot be changed after it exists. Every movement and every
  litter written against it points at the sizes of that species, so that is not
  an edit but a different colony.
- Names stored in the database - species, genes, housing rules, feeder sizes -
  are read through one helper rather than the same fallback written out in eight
  templates.

## 0.0.23

**Česky**

- Skříň má vlastní obrazovku úprav: vnější rozměry, bočnice, sokl a přihrádky,
  na které je rozdělená. Spolu s #26 a #28 se tak z panelu dá upravit celé
  ustájení; soubor zůstává nejrychlejší cestou, jak popsat celou sbírku
  najednou, a obrazovky slouží k pozdějším opravám.
- Skříň nejde zmenšit tak, aby z ní vyčnívaly její vlastní přihrádky.
  Přihrádka, která přečnívá přes bok své skříně, nedává na výkrese smysl, takže
  se překážející přihrádky vyjmenují a je třeba je nejdřív posunout nebo
  odebrat.
- Přihrádka, ve které je zvíře, se neodebere: přihrádka typu terárium vlastní
  box, který pro ni vznikl, a odebráním přihrádky zmizí i box.
- Přihrádka typu rack se jen odpojí. Rack, jeho sloupce i boxy existují dál -
  jen už nejsou ve skříni. Rack se maže samostatným tlačítkem na jeho vlastní
  obrazovce.
- Rack nemůže stát ve dvou skříních zároveň.

**English**

- A cabinet has its own Change screen: its outside measurements, its panels and
  plinth, and the compartments cut into it. With #26 and #28 that is the whole
  of the housing editable from the panel; the file stays the fastest way to
  describe a collection at once, and the screens are for correcting it after.
- A cabinet will not shrink past its own compartments. A compartment hanging
  over the side of the cabinet it is in is a drawing of nothing, so the
  compartments in the way are named and moved or removed first.
- A compartment that holds an animal is not removed: a terrarium compartment
  owns the box made for it, and taking the compartment away takes the box.
- A rack compartment is only detached. The rack, its columns and its boxes go
  on existing - they are simply not in a cabinet any more. Deleting a rack is
  its own button on the rack's own screen.
- A rack cannot stand in two cabinets at once.

## 0.0.22

**Česky**

- Rack má vlastní obrazovku úprav: název, police, rozteč, přepážka, vzor
  označení a sloupce. Přidáním sloupce přibude box na každé polici; odebráním
  sloupce zmizí i jeho boxy.
- Box se zvířetem se tu nikdy neztratí. Zmenšení racku, při kterém by zmizel
  obsazený box, se odmítne a dotčené boxy se vyjmenují, takže chovatel nejdřív
  přesune zvířata a pak rack zmenší. Prázdný box mimo novou mřížku zmizí,
  protože přesně to zmenšení znamená.
- Každý box se pojmenovává podle vzoru racku, takže přejmenování racku
  přejmenuje i jeho boxy - a obrazovka na to upozorní ještě před uložením,
  protože vytištěné štítky přestanou sedět. Přejmenování, které by se střetlo
  s názvem místa mimo rack, se odmítne a kolize se vyjmenují.
- Sloupec dostane buď celou vanu z katalogu, nebo všechny tři vlastní rozměry,
  nebo vůbec nic: rack popsaný dřív, než se koupí vany, je běžný případ.
- Skříně zůstávají v souboru. Z jejich rozměrů se kreslí nárysy.

**English**

- A rack has its own Change screen: the name, the shelves, the pitch, the
  divider, the position pattern and the columns. Adding a column adds a box on
  every shelf; removing one takes its boxes with it.
- Nothing here ever loses a box with an animal in it. Shrinking a rack past an
  occupied box is refused and the boxes are named, so the keeper moves the
  animals first and then shrinks it. An empty box outside the new grid goes,
  because that is what shrinking means.
- Every box is named from the rack's pattern, so renaming the rack renames its
  boxes - and the screen says so before saving, because printed labels stop
  matching. A rename that would collide with a place outside the rack is
  refused and the clashes are named.
- A column takes a catalogue tub whole, or all three of its own measurements,
  or none at all: a rack described before the tubs are bought is a normal case.
- Cabinets stay in the file. Their measurements are what the elevations are
  drawn from.

## 0.0.21

**Česky**

- Štítky. Označení každého zvířete se tiskne jako kód - HK:PR-0001 - na arch
  připravený k tisku a vedle kódu stojí označení, jméno a latinský název. Všech
  čtyřicet van v racku vypadá stejně a označení napsané na malířské pásce se
  otře.
- Políčko vedle seznamu zvířat kódy zase načte. Hardwarová čtečka napíše, co
  přečte, a stiskne Enter; fotoaparát telefonu kód přečte, aby ho šlo napsat;
  a HK:PR-0001, hk:pr-0001 i samotné PR-0001 jsou tentýž kód. Čárový kód
  z pytle s krmivem políčko ohlásí jako cizí, místo aby otevřelo náhodné zvíře.
- Kód je záměrně označení, a ne webová adresa. Adresa add-onu je ingress cesta
  Supervisoru, která je v každé instalaci jiná a při přeinstalování add-onu se
  mění, takže arch vytištěný dnes by byl za rok arch mrtvých odkazů.
- Štítek je kus papíru na obrazovce stejně jako mimo ni: bílý s černým kódem,
  ať je motiv jakýkoli. Čtečka namířená na světlý kód na tmavém panelu vidí
  invertovaný symbol a ten většina čteček nepřečte.

**English**

- Labels. Every animal's identifier prints as a code - HK:PR-0001 - on a sheet
  laid out for paper, with the identifier, the name and the latin name beside
  it. A rack of forty tubs all look the same and the identifier written on
  masking tape wears off.
- The box beside the animal list reads them back. A hardware scanner types what
  it reads and presses enter; a phone camera reads the code out to be typed;
  and HK:PR-0001, hk:pr-0001 and plain PR-0001 are the same code. A barcode off
  a feed bag says so rather than opening a random animal.
- The code is the identifier and not a web address on purpose. The add-on's
  address is the Supervisor's ingress path, which differs on every installation
  and changes when the add-on is reinstalled, so a sheet printed today would be
  a sheet of dead links next year.
- A label is a piece of paper on the screen as well as off it: white with a
  black code, whatever the theme. A scanner pointed at a pale code on a dark
  panel reads an inverted symbol and most of them will not.

## 0.0.20

**Česky**

- Úprava místa přímo z jeho karty. Popisem ustájení se sbírka zakládá - dvacet
  boxů je dvacet řádků YAML a jedno nahrání - a opravy se jím nedělají.
  Chovatel, který si všiml, že prostřední terárium je hluboké 460 mm, a ne 560,
  by neměl muset hledat soubor, upravovat ho a znovu načítat.
- Na obrazovce úprav: název, druh místa, podlaha, poznámky; přidávání
  a odebírání cílových rozsahů; připojování a odpojování entit Home Assistantu;
  přidávání a odebírání dílů, které se opotřebovávají.
- Box v racku si nemůže nárokovat vlastní podlahu. Je to vana, kterou drží
  sloupec, a kdyby se jeden box mohl lišit, údaje racku by pro tuto pozici
  lhaly.
- Zadání cílového rozsahu nebo entity pro roli, která už je obsazená, nahradí
  původní záznam, místo aby přidalo druhý: zadat ho znovu znamená, že ten první
  byl špatně.
- Odebrání dílu smaže i jeho historii, a to v tomto pořadí - obráceně to cizí
  klíč nedovolí.
- Skříně a racky se dál popisují v souboru. Z jejich rozměrů vznikají výkresy.
- Opraveno mimochodem; všechny tři chyby se našly díky snímkům obrazovek, ne
  testem: „Name“ se u místa v češtině četlo jako jméno člověka a „Kind“
  sloužilo zároveň pro druh místa i pro druh dílu.

**English**

- Changing a place from its own card. The housing description is how a
  collection is built - twenty boxes are twenty lines of YAML and one upload -
  and it is not how a collection is corrected. A keeper who has noticed that
  the middle terrarium is 460 mm deep and not 560 should not have to find a
  file, edit it and read it back in.
- On the Change screen: the name, the kind, the floor, the notes; target ranges
  added and removed; Home Assistant entities attached and detached; parts that
  wear out added and removed.
- A box in a rack cannot claim a floor of its own. It is the tub the column
  holds, and letting one box differ would make the rack's own figures a lie for
  that position.
- Typing a target range or an entity for a role that already has one replaces
  it rather than adding a second: typing it again means the first was wrong.
- Removing a part takes its history with it, in that order - the other way
  round the foreign key refuses it.
- Cabinets and racks are still described in the file. Their measurements are
  what the drawings are made of.
- Fixed in passing, all three found by photographing the screens rather than by
  a test: "Name" on a place read as a person's name in Czech, and "Kind" was
  serving both the kind of place and the kind of part.

## 0.0.19

**Česky**

- Váha vyšší než trojnásobek předchozího vážení nebo nižší než jeho třetina se
  neuloží rovnou, ale panel se na ni nejdřív zeptá. Přesně tak vypadá chybějící
  nebo přebývající nula a žádný chovaný plaz si svou váhu během tří měsíců sám
  od sebe neztrojnásobí ani nesníží na třetinu; po víc než třech měsících to ale
  rostoucí mládě opravdu dokáže, a tak dotaz ustoupí stranou, místo aby
  vyvolával planý poplach.
- Dotaz padne jen jednou. Chovatel stojí u váhy a vidí, co z toho platí, takže
  tlačítko Zapsat i tak uloží číslo přesně tak, jak bylo zadané. Nic, co už dřív
  spadalo do rozsahu, který váha může ukázat, se neodmítá.

**English**

- A weighing more than three times, or less than a third of, the one before it
  is questioned rather than stored. That is what a missing or an extra zero
  looks like, and no kept reptile does either to itself inside three months;
  past three months a growing juvenile genuinely can, so the question steps
  aside rather than crying wolf.
- It is asked once. The keeper is standing at the scale and can see which it
  is, so Record it anyway stores the figure as typed. Nothing that was already
  within what a scale shows is refused.

## 0.0.18

**Česky**

- Údržba: interval u dílu se zapisoval od začátku, ale nic se z něj nepočítalo.
  Teď už ano. Nová obrazovka vypisuje všechny díly od toho, který je na řadě
  nejdřív, a úvodní obrazovka ukazuje, co je po termínu nebo na řadě do čtrnácti
  dnů - to je dost času objednat trubici a počkat, až dorazí.
- Ne každý úkon vynuluje odpočet. Výměna dílu ano a montáž také; kontrola ne,
  protože zkontrolovaná trubice je pořád stejně stará. Čištění vynuluje substrát
  a filtr a nic jiného.
- Díl bez data montáže a bez jakéhokoli záznamu hlásí neznámé stáří, místo aby
  se počítal jako v pořádku. Právě o takové trubici je dobré vědět: díl, který
  mlčky projde, vypadá úplně stejně jako díl, který v pořádku je.
- Odstraněný díl je vyřazený, ne po termínu.
- Co se s dílem udělalo, jde zapsat z obrazovky údržby nebo z karty boxu a datum
  v budoucnosti se odmítne.
- Opraveno: druh údržby „filter“ se do češtiny přeložil slovesem „filtrovat“,
  protože stejné anglické slovo bylo i na tlačítku v seznamu zvířat. Test teď
  selže, kdykoli slovo nabízené v popisku používá některá obrazovka
  i samostatně - to je stejná chyba, kvůli které v 0.0.11 stálo v menu „Chovné“.
- Menu dostalo pátou položku a přestalo se vejít na displej telefonu; teď se
  posouvá do strany, místo aby z lišty vytlačilo název aplikace.

**English**

- Upkeep: the interval on a part was recorded from the start and nothing
  counted from it. Now it does. A new screen lists every part soonest due
  first, and the first screen shows what is overdue or falls due within a
  fortnight - long enough to order a tube and have it arrive.
- Not every action resets the clock. Replacing a part does, and so does fitting
  one; checking it does not, because a checked tube is the same age it was.
  Cleaning resets substrate and a filter and nothing else.
- A part with no fitting date and nothing on record says its age is not known,
  rather than counting as fine. That is the tube worth knowing about: a silent
  pass looks exactly like a part in order.
- A part that was taken out is retired, not overdue.
- What was done to a part can be written down from the upkeep screen or from
  the box card, and a date in the future is refused.
- Fixed: the maintenance kind "filter" was translated into Czech as the verb
  "filtrovat", because the English word was also the button on the animal list.
  A test now fails when a word a label offers is also a word a screen asks for
  on its own - the same fault that made the menu read "Chovné" in 0.0.11.
- The menu grew a fifth entry and stopped fitting a phone; it now scrolls
  sideways instead of pushing the brand off the bar.

## 0.0.17

**Česky**

- Přesun zvířete přímo z obrazovky. Každý přesun se zapíše i s důvodem -
  příchod, odchov, páření, karanténa, prodej. Údaj u zvířete totiž říká jen to,
  kde je teď, a po napadení roztoči se člověk ptá, kdo byl v březnu v tom boxu.
- Místo se porovná s pravidlem ustájení pro daný druh. Upozornění zazní jednou
  a jasně a přesun pak projde na druhé stisknutí: chovatel se na zvíře dívá,
  tabulka ne. Pravidlo označené jako závazné přesun naopak odmítne, a právě
  k tomu takové označení slouží.
- Úvodní obrazovka se ozve u zvířete, kterému přestal stačit box, protože k tomu
  dojde samo, aniž by kdokoli cokoli přesouval.
- Pravidla ustájení jde teď zapsat i jako pásmo - taková váha, tolik podlahy -
  a ne jen jako násobek délky zvířete. Váha se zapisuje při každém krmení; délka
  se měří nanejvýš jednou za rok, pokud vůbec, takže pravidlo, které jde použít
  jen na délku, odpoví u většiny sbírky „není známo“. Pravidla pro tři dodávané
  druhy přicházejí s add-onem jako minima, která uvádějí chovatelé, a dají se
  upravit podle vlastní praxe.
- Kde není zapsaná váha ani délka, netvrdí se nic. Prázdná odpověď je lepší než
  uklidňující.
- Opraveno: popisky ve formuláři nového zvířete stály vedle polí místo nad nimi.
  Pravidlo přidané v 0.0.16 pro formulář nahrávání předefinovalo třídu, kterou
  už používaly ostatní formuláře.

**English**

- Moving an animal from the screen. Every move is written down with the reason
  for it - arrival, a grow out, a pairing, quarantine, a sale - because the
  pointer on the animal only says where it is now, and the question after a
  mite outbreak is who was in that box in March.
- The place is checked against the housing rule for the species. It is said
  once, plainly, and the move then goes through on a second press: the keeper
  is looking at the animal and the table is not. A rule marked strict refuses
  instead, which is what marking it strict is for.
- The first screen asks about an animal that has outgrown its box, because that
  happens on its own without anybody moving anything.
- Housing rules can now be written as a band - this weight, this much floor -
  and not only as a multiple of the animal's length. A weight is written down at
  every feed; a length is measured once a year if at all, so a rule that can
  only be applied to a length answers "not known" for most of a collection.
  Rules for the three shipped species come with the add-on as the minimums the
  hobby states, to be edited to your own practice.
- Where no weight and no length are on record, nothing is claimed. An empty
  answer is better than a reassuring one.
- Fixed: the captions on the new animal form sat beside their fields instead of
  above them. A rule added in 0.0.16 for the upload form redefined a class the
  rest of the forms were already using.

## 0.0.16

**Česky**

- Fotky a doklady na kartě zvířete. Fotka se převede na WebP s delší stranou
  nejvýše 1600 px a s náhledem 400 px pro seznamy. Nejnovější fotka pak
  zastupuje zvíře všude, kde se vypisuje.
- Přijme se i HEIC rovnou z iPhonu a snímek, který fotoaparát uložil otočený na
  bok, se před zahozením metadat narovná - údaj o orientaci se nejdřív uplatní,
  a ne jen zahodí. Právě jeho zahození jinak nechává každou fotku na výšku
  ležet.
- Nic z toho, co do snímku zapsal fotoaparát, se do uloženého souboru nedostane.
  Fotka zvířete nese informaci o tom, kde je zvíře chované, a to nepatří do
  souboru, který může putovat ke kupci.
- O tom, co je soubor zač, rozhodují jeho první bajty, ne to, jak ho nazval
  prohlížeč: tentýž snímek přijde z galerie telefonu jako image/heic a z jeho
  správce souborů jako application/octet-stream a typ, který pošle klient,
  žádnou kontrolou není. Soubor nad 15 MB nebo obrázek s víc pixely, než je
  rozumné dekódovat, se odmítne dřív, než se cokoli zapíše.
- Doklady si ponechají název, který jim dal chovatel, protože fakturu člověk
  hledá podle názvu; fotka ne, protože na tu se člověk dívá.
- Když sdílené úložiště není dostupné, karta dál funguje: galerie to oznámí
  jedním řádkem, nahrávání odpoví zprávou místo chybové stránky a fotka, jejíž
  soubor chybí, ukáže prázdný rámeček, místo aby ze záznamu zmizela.
- Média a zálohy se teď ve výchozím nastavení ukládají do /share/herpkeeper,
  jediné složky, kterou má každá instalace, místo na sdílenou složku NAS, kterou
  je potřeba nejdřív přidat. Patří pořád na NAS; teď je to ale změna jedné
  volby, a ne rozdíl mezi tím, jestli add-on funguje, nebo ne.
- Ochrana požadavků už kvůli nalezení tokenu formuláře nenačítá do paměti celý
  nahrávaný soubor. Přečte začátek těla požadavku a zbytek nechá v proudu, odkud
  se průběžně odkládá na disk.

**English**

- Photographs and paperwork on the animal's card. A photograph is converted to
  WebP at most 1600 px on its long edge, with a 400 px thumbnail for the lists,
  and the newest photograph stands for the animal wherever it is listed.
- HEIC straight off an iPhone is accepted, and a picture the camera stored
  sideways is turned upright before its metadata is discarded - the orientation
  tag is acted on rather than thrown away, which is what otherwise leaves every
  portrait lying down.
- Nothing the camera wrote survives into the stored file. A photograph of an
  animal carries where the animal is kept, and that does not belong in a file
  that may be sent to a buyer.
- What a file is, is decided by its first bytes and not by what the browser
  called it: the same picture arrives as image/heic from a phone's library and
  as application/octet-stream from its files app, and a type sent by the client
  is not a check. A file over 15 MB, or a picture with more pixels than is
  sensible to decode, is refused before anything is written.
- Paperwork keeps the name the keeper gave it, because an invoice is looked for
  by name; a photograph does not, because it is looked at.
- When the storage share is not reachable the card still works: the gallery
  says so in one line, the upload answers with a message rather than an error
  page, and a photograph whose file has gone shows an empty frame instead of
  disappearing from the record.
- Media and backups now default to /share/herpkeeper, the one folder every
  installation has, instead of a NAS share that has to be added first. A NAS is
  still where they belong; it is now a change of one option rather than the
  difference between working and not.
- The request guard no longer reads a whole upload into memory to find the form
  token. It reads the head of the body and leaves the rest in the stream, where
  it is spooled to disk.

## 0.0.15

**Česky**

- Chovná sezóna: páry, pozorování, vejce a líhnutí. Sezóna běží od července do
  července, protože tou dobou se už vylíhla vejce z minulé sezóny a plánují se
  páry na tu příští.
- Pár je jeden samec a jedna samice jednoho druhu v jedné sezóně a kontroluje se
  každá z těch podmínek: žádné zvíře samo se sebou, žádná dvě zvířata stejného
  pohlaví, žádné dva různé druhy, žádný stejný pár dvakrát v jedné sezóně.
  Stejný pár v další sezóně je v pořádku.
- Milníky se zapisují průběžně, jak je chovatel vidí - přisazení, spojení,
  oddělení, ovulace, svlek před snůškou - a hned první z nich přepne pár do
  stavu Probíhá.
- U vajec se vedou tři počty: snesená, oplozená a neoplozená. Oplozená
  a neoplozená dohromady nemůžou být víc než snesená. Termín líhnutí se dopočítá
  z druhu a zobrazí se jako rozpětí, kterým ve skutečnosti je, s počtem
  zbývajících dní.
- Líhnutí založí zvířata: každé s vlastním číslem v řadě svého druhu, oběma
  rodiči, snůškou, neurčeným pohlavím a stavem mládě. Nikdy jich není víc, než
  kolik zbývá oplozených vajec, a snůška se může líhnout několik dní, protože
  mláďata nenařezávají vejce všechna stejného rána.
- Genetika mláďat zůstává prázdná. Kalkulátor říká, co je pravděpodobné; záznam
  říká, co někdo skutečně viděl.
- Přehled ukazuje sezónu: co je v inkubaci, i s odpočtem, a kolik párů právě
  probíhá.

**English**

- The breeding season: pairings, what was seen, eggs, and the hatch. A season
  runs from July to July, because by then last season's eggs have hatched and
  next season's pairings are being planned.
- A pairing is one male and one female of one species in one season, and each
  of those is checked: not an animal with itself, not two of a sex, not two
  species, not the same pair twice in a season. The same pair next season is
  fine.
- Milestones are noted as they are seen — introduced, locked, separated,
  ovulation, pre-lay shed — and the first one sets the pairing running.
- Eggs are counted three ways: laid, fertile and slugs. Fertile and slugs
  together cannot be more than what was laid, and the hatching window is worked
  out from the species, shown as the span it is with a count of the days left.
- The hatch creates the animals: each with its own identifier in the species'
  series, both parents, the clutch, unknown sex and the status juvenile. Never
  more than the fertile eggs left, and a clutch can hatch over several days,
  because eggs do not all cut on the same morning.
- A hatchling's genetics are left empty. The calculator says what is likely; a
  record says what somebody looked at.
- The overview shows the season: what is incubating with its countdown, and how
  many pairings are running.

## 0.0.14

**Česky**

- Kalkulátor krytí: z vlastní evidence se vybere samec a samice a kalkulátor
  ukáže, co může z krytí vzejít, s pravděpodobností každého výsledku a s názvem
  morfu, jak ho používají chovatelé. Každé varování, které gen nese, mimo jiné
  wobble u Spidera, se zobrazí u výsledků, kterých se týká.
- Čísla platí na jedno vejce a obrazovka to výslovně uvádí. Čtvrtina neznamená
  každé čtvrté mládě.
- Hety se počítají podle toho, co bude vidět ve vaně, ne podle genotypu: dva het
  rodiče dají čtvrtinu vizuálních jedinců a ze zbylých tří nevizuálních nesou
  gen dva. Panel píše 66% poss het, stejně jako chovatelé.
- Dvě zvířata různých druhů se odmítnou, a když má krytí víc výsledků, než se dá
  rozumně ukázat v tabulce, kalkulátor to oznámí, místo aby je vypsal.

**English**

- The pairing calculator: pick a male and a female from your own records and
  see what the pairing can produce, with the chance of each outcome and the
  morph name the hobby uses. Every warning a gene carries, the wobble of Spider
  among them, is shown against the outcomes that carry it.
- The figures are per egg, and the screen says so. A quarter does not mean one
  hatchling in four.
- Hets are worked out from what will be seen in the tub, not from the genotype:
  two het parents make a quarter visual, and of the three that are not visual,
  two in three carry the gene. The panel says 66% poss het, as the hobby does.
- Two animals of different species are refused, and a pairing with more
  outcomes than a table can usefully show says so rather than printing it.

## 0.0.13

**Česky**

- Úvodní obrazovka už není uvítání, ale přehled. Odpovídá na tři otázky, které
  si chovatel klade, když stojí ve dveřích: koho je čas nakrmit, jestli něco
  není mimo rozsah a jestli je sbírka zazálohovaná.
- Co je na řadě, se počítá z intervalu krmení daného druhu a z posledního
  krmení, které zvíře skutečně přijalo, takže odmítnutí odpočet nevynuluje.
  Mládě je na řadě podle kratšího intervalu. Co je po termínu, uvádí, o kolik
  dní, od nejdelšího zpoždění, a má u sebe tlačítko, kterým se krmení zapíše
  rovnou odtud.
- Zvíře, které ještě nikdy nebylo krmeno, má vlastní seznam, místo aby bylo jen
  číslem schovaným v tom, co je na řadě: nic nemůže být po termínu, když se
  nikdy nic nezapsalo. U prodaných a uhynulých zvířat není na řadě vůbec nic.
- Čeština teď počítá správně. Má pro počty tři tvary a panel používal jeden
  z nich na všechno, takže psal „1 zvířat“ tam, kde člověk řekne „1 zvíře“.
  Každé místo, kde se číslo potká s podstatným jménem, teď nese všechny tři
  tvary a test odmítne množné číslo, kterému některý tvar chybí.
- Místo, jehož hodnota leží mimo všechno, co by kdy mělo ukazovat, je uvedené
  nahoře i s tím, co ukazuje a co by ukazovat mělo. Mlčení Home Assistantu není
  poplach: dokud poprvé neodpoví, nic se jako chybné nehlásí.

**English**

- The first screen is an overview rather than a welcome. It answers the three
  questions asked standing in the doorway: who is due to be fed, is anything
  reading wrong, and is the collection backed up.
- What is due is worked out from the species' own feeding interval and the last
  feeding the animal actually took, so a refusal does not reset the clock. A
  juvenile is due on the shorter interval. Anything overdue says by how many
  days, longest first, with a button to record the feeding from there.
- An animal that has never been fed is its own list rather than a number folded
  into what is due: nothing can be overdue when nothing was ever recorded. Sold
  and deceased animals are due nothing at all.
- Czech counts properly. The language has three forms and the panel was using
  one of them for everything, so it read "1 zvířat" where a person says
  "1 zvíře". Every place a number meets a noun now carries all three, and a
  test refuses a plural with a form missing.
- A place reading outside everything it should ever read is listed at the top,
  with what it reads and what it should. Silence from Home Assistant is not an
  alarm: before it has answered once, nothing is reported as wrong.

## 0.0.12

**Česky**

- Box teď ukazuje skutečně naměřené hodnoty. Hodnoty entit připojených k boxu,
  jeho polici, racku, skříni nebo místnosti se zjistí z Home Assistantu a objeví
  se na kartě vedle rozsahu, který má místo dodržet.
- Hodnota mimo všechno, co by místo kdy mělo ukazovat, se označí jako „moc
  nízko“ nebo „moc vysoko“. Nic tady nerozhoduje, kde končí den a začíná noc:
  hodnota mezi denním a nočním rozsahem není správná pro žádný z nich, ale ani
  chybná, a nechává se být.
- Žádná obrazovka nikdy nečeká na Home Assistant. Dotazy obstarává jednou za
  minutu úloha na pozadí, Home Assistant má na odpověď pět sekund a stránka jen
  čte, co už je v paměti. Když se Home Assistant restartuje, na obrazovce se to
  tak vůbec neprojeví: poslední hodnoty zůstanou na kartě a stránka se otevře
  stejně rychle jako vždycky.
- Po neúspěšném pokusu úloha jednu minutu vynechá a chybějící hodnota znamená
  pomlčku a jeden řádek v logu, ne chybovou stránku.

**English**

- A box now shows what it actually reads. The entities attached to it, its
  shelf, its rack, its cabinet or its room are asked of Home Assistant and
  their readings appear on the card beside the range the place should hold.
- A reading outside everything the place should ever read is marked too low or
  too high. Nothing here decides where the day ends and the night begins: a
  reading between the day range and the night range is right for neither and
  wrong for neither, and is left alone.
- No screen ever waits for Home Assistant. The asking is done by a task in the
  background once a minute, with five seconds to answer, and a page only reads
  what is already in memory. A Home Assistant that is restarting therefore
  costs nothing at all on screen: the last readings stay on the card and the
  page opens as fast as it always did.
- After a failed attempt the next minute is spent not asking, and a missing
  reading is a dash and one line in the log, not an error page.

## 0.0.11

**Česky**

- Databáze se každou noc o půl třetí zkopíruje na sdílené úložiště, a to vlastní
  zálohovací funkcí SQLite, ne kopírováním bajtů, protože databázi, která se
  právě používá, nejde zkopírovat soubor po souboru tak, aby to pořád byla
  databáze. Kopie se zkontroluje dřív, než cokoli nahradí, takže přerušená
  záloha nikdy nezaujme místo dobré, a kopie starší než `backup_keep_days` se
  mažou.
- Každý pokus se zapíše a panel řekne, co z toho platí: kdy byla sbírka
  naposledy bezpečně na sdíleném úložišti, nebo že záloha selhává a od kdy.
  Nepřipojené úložiště dřív nezanechalo vůbec žádnou stopu, a to vypadá úplně
  stejně jako zazálohovaná sbírka.
- Neúspěšná záloha add-on nikdy neshodí. NAS, který o půl třetí spí, znamená
  zapsané selhání a další pokus příští noc.
- Vlastní záloha Home Assistantu teď přes `backup_pre` nejdřív zapracuje
  write-ahead log do databáze, takže zkopíruje celou databázi.

**English**

- The database is copied to the storage share every night at half past two,
  with SQLite's own backup rather than by copying bytes, because a database in
  use cannot be copied file by file and still be a database. The copy is
  checked before it replaces anything, so an interrupted backup never takes the
  place of a good one, and copies older than `backup_keep_days` are cleared
  out.
- Every attempt is recorded, and the panel says which it was: when the
  collection was last safely on the share, or that the backup is failing and
  since when. A share that is not mounted used to leave no trace at all, which
  looks exactly like a collection that is backed up.
- A failed backup never brings the add-on down. A NAS asleep at half past two
  is a recorded failure and another attempt the next night.
- Home Assistant's own backup now folds the write-ahead log into the database
  first, through `backup_pre`, so what it copies is the whole database.

## 0.0.10

**Česky**

- Popis ustájení jde teď předat panelu přímo: stačí vybrat soubor na obrazovce
  Umístění a hned se načte. Žádné sdílené úložiště, žádná cesta, žádná volba
  add-onu, nic psaného do terminálu. Načítání ze sdíleného úložiště zůstává pro
  popis, který je ve správě verzí nebo ho zapisuje něco jiného.
- Soubor, který není popisem, se odmítne celý i s důvodem: nic nebylo vybráno,
  soubor je mnohem větší než popis, není v UTF-8 nebo ho nejde přečíst jako
  YAML. Nic nezůstane napůl postavené.
- Ochrana požadavků teď najde svůj token i ve formuláři, který nese soubor.
  Dosud ho četla jen z obyčejného formuláře, takže nahrání souboru by bylo
  odmítnuto jako podvržené.

**English**

- The housing description can now be handed straight to the panel: choose the
  file on the Housing screen and it is read in at once. No share, no path, no
  add-on option, nothing typed into a terminal. Reading it from the share stays
  for a description kept under version control or written by something else.
- A file that is not a description is refused whole, with the reason: nothing
  chosen, far larger than a description, not UTF-8, or not readable as YAML.
  Nothing is left half built.
- The request guard can now find its token in a form that carries a file. It
  only ever read the token from a plain form, so a file upload would have been
  refused as forged.

## 0.0.9

**Česky**

- Panelu jde teď nastavit, aby zůstal tmavý nebo světlý, místo aby se řídil
  telefonem nebo počítačem, na kterém je otevřený. Nová volba `theme` přijímá
  `auto`, `light` nebo `dark`; `auto` odpovídá dosavadnímu chování.
- Když popis ustájení není tam, kam míří nastavení, obrazovka teď ukáže, co v té
  složce skutečně je, takže jde na první pohled rozeznat špatný název souboru od
  špatné složky. Pokud je složka prázdná, řekne to a připomene, že do add-onu je
  namapované jen sdílené úložiště, a proto cesta do konfigurační složky nemůže
  nikdy fungovat.

**English**

- The panel can be told to stay dark or light instead of following the phone
  or the desktop it is opened on. The new `theme` option takes `auto`, `light`
  or `dark`; `auto` is what it did before.
- When the housing description is not where the setting points, the screen now
  says what is actually in that folder, so a wrong file name and a wrong folder
  can be told apart at a glance. If the folder holds nothing it says so and
  reminds you that only the share is mounted into the add-on, which is why a
  path under the configuration folder can never work.

## 0.0.8

**Česky**

- Zapsat, co se stalo, je teď na jedno ťuknutí. Karta zvířete nabízí pět věcí,
  které chovatel řeší, když stojí před rackem - Nakrmeno, Odmítl, Svlek, Trus -
  a po jednom poli pro váhu a poznámku. Každý zápis jde hned vzít zpět: odpověď
  řekne, co se zapsalo, a nabídne jeho vrácení.
- V rozbalovací části rychlého zápisu je všechno ostatní: délka i se způsobem
  měření, doplněk, co zvířeti je a co se s tím udělalo, a krmení popsané do
  detailu - co bylo podáno, kolik kusů, jakým způsobem a jestli to zvíře
  sežralo.
- Každý druh záznamu se před uložením zkontroluje podle vlastního schématu. Váha
  musí být od 1 do 20 000 gramů, což zachytí jak údaj z váhy, která se ještě
  neustálila, tak palec, který naťukal 12000 místo 1200; délka od 1 do 10 000
  milimetrů; krmení od jednoho do dvaceti kusů. Odmítnutý zápis řekne, které
  číslo bylo špatně, a nezapíše vůbec nic.
- Časová osa ukazuje všechno, co je o jednom zvířeti zapsané, od nejnovějšího,
  zúžené na zaškrtnuté druhy záznamů. Záznam z ní jde natrvalo smazat, protože
  historii, kterou nikdo nemůže opravit, lidé přestanou používat.
- Karta vykresluje vývoj váhy jako graf sestavený na serveru, bez knihovny
  stahované odkudkoli. Zvládá i tři historie, na kterých naivní graf selže:
  žádné vážení, právě jedno a dlouhou řadu stejných hodnot.

**English**

- Recording what happened is now one tap. The animal's card carries the five
  things a keeper does standing in front of the rack — fed, refused, shed,
  stool — and a field each for a weight and a note. Every record can be taken
  straight back: the answer says what was written and offers to undo it.
- Behind the folded-away part of the quick log are the rest: a length with the
  measurement it was taken by, a supplement, something wrong with the animal
  and what was done about it, and a feeding described in full — what was
  offered, how many, how it was offered and whether it was taken.
- Every kind of record is checked against a shape of its own before it is
  stored. A weight has to be between 1 and 20 000 grams, which catches both a
  scale that had not settled and a thumb that typed 12000 for 1200; a length
  between 1 and 10 000 millimetres; a feeding between one and twenty items. A
  refused entry says which figure was wrong and writes nothing at all.
- The timeline shows everything recorded about one animal, newest first,
  narrowed to the kinds you tick. An entry can be removed from it for good,
  because a history nobody can correct stops being used.
- The card draws the weight history as a chart built on the server, with no
  library fetched from anywhere. The three histories that break a naive chart
  are handled: no weighing at all, exactly one, and a long run of identical
  figures.

## 0.0.7

**Česky**

- Add-on teď ví, kde každé zvíře doopravdy je. V místnosti stojí skříně, skříň
  je rozdělená na přihrádky ve výškách, v jakých je vyrobil truhlář,
  a v přihrádce je buď terárium, nebo celý chovný rack. Všechno se zapisuje
  v milimetrech, takže na obrazovce je přesně to, co se postavilo.
- Rack se popisuje tak, jak byl koupen nebo vyroben: kolik má polic, v jaké
  rozteči, jak tlusté jsou police a přepážky a pro každý sloupec jeden záznam
  s jeho šířkou a vanou, která do něj patří. Boxy se pak vytvoří samy, jeden na
  každou polici v každém sloupci, a každý dostane kód, který jde přečíst nahlas.
  Police a sloupce se číslují nebo označují písmeny podle libosti, případně se
  popíšou ručně.
- Přidání police, rozšíření sloupce, přidání nebo odebrání sloupce zachová boxy,
  ve kterých už je zvíře, a ohlásí, co by se nevešlo, místo aby se rack potichu
  přečísloval kolem svých obyvatel.
- Než se rack přijme, porovná se s přihrádkou, do které patří. Rack, který je
  o milimetr příliš široký nebo vysoký, se odmítne i s údajem, který nesedí,
  a zobrazí se zbývající místo, abyste věděli, kolik ho máte.
- Entity Home Assistantu se už nepřipojují jen k umístění. Senzor nebo spínač
  jde připojit k místnosti, skříni, okruhu, celému racku, jedné polici, jednomu
  sloupci nebo jednomu boxu a box čte všechno, co na něj dosáhne, od
  nejkonkrétnějšího. Jedno teplotní čidlo na polici tak slouží všem boxům na té
  polici, aniž by se muselo zadávat dvacetkrát, a přesně tak se popisuje tepelná
  zóna.
- Teplotu a vlhkost, které má místo držet, jde zapsat pro druh nebo pro
  umístění, zvlášť pro den a noc, i s částí roku, takže se konečně dá porovnat,
  co zvíře potřebuje, s tím, co ukazuje čidlo.
- Pravidla ustájení zaznamenávají, kolik podlahy potřebuje zvíře dané váhy nebo
  délky, takže se dá poznat, že je box příliš malý, ještě než se do něj zvíře
  přestěhuje.
- Každý přesun se uchovává: které zvíře, odkud, kam, kdy a proč.
- Okruhy zaznamenávají, co místo napájí: topení, světlo, termostat a jistič, na
  kterém visí, i se jmenovitým příkonem a teplotou, na kterou je nastavená
  bimetalová pojistka.
- Údržba se zapisuje pro každé místo: substrát, svítidlo, filtr, termostat,
  i s tím, jak často je na řadě a kdy se naposledy dělala.
- Celé ustájení jde jednou popsat v jediném souboru na sdíleném úložišti
  a načíst, čímž najednou vzniknou místnosti, vany, racky, skříně, přihrádky,
  okruhy, cílové rozsahy i údržba. Opakované načtení stejného souboru nic
  nezmění, takže oprava se udělá v souboru a ten se načte znovu.
- Nové obrazovky Umístění to všechno ukazují: každou skříň nakreslenou v měřítku
  s přihrádkami a boxy uvnitř racků, samotný rack v podobě mřížky a jednotlivé
  boxy či terária s obyvatelem, entitami, které na ně dosáhnou, cílovým
  rozsahem, údržbou a s tím, kdo tam byl dřív. Každý tvar je odkazem na to, co
  zobrazuje.
- Písmo se řídí velikostí kresby, na které je, takže kód na racku širokém 486 mm
  už není vysázený stejně velký jako název skříně široké dva metry. Rack
  s jediným sloupcem se také už neroztahuje přes celý panel.
- Přehled rack jen pojmenuje a jeho boxy nekreslí, protože ve velikosti karty by
  kód boxu měřil pár pixelů. Boxy se kreslí na vlastní stránce skříně, kde je na
  ně místo.
- V přehledu Umístění se skříně kreslí ve vzájemném poměru: nejširší vyplní svou
  kartu a ostatní se kreslí ve stejném měřítku, takže skříň široká 1600 mm je
  viditelně širší než skříň o šířce 1000 mm, místo aby obě vyplnily celou kartu.
- Když není nikdo přihlášený, v rohu se nezobrazuje žádné jméno. Mimo Home
  Assistant tam panel ukazoval slovo „unknown“.
- Písmo na kresbě se měří podle tvaru, ve kterém stojí. Popisek se vysází co
  největší, při nedostatku místa přijde o druhý řádek a jakmile by byl příliš
  malý na přečtení, vynechá se úplně, takže nic nepřeteče ze své přihrádky do
  sousední.
- Slovo, které je v obou jazycích stejné, třeba Rack, se už nehlásí jako
  chybějící překlad. Místo porovnání obou řetězců se teď zjišťuje, jestli zprávu
  obsahuje katalog překladů.
- Panel dostal vlastní vzhled: písmo pro nadpisy a jiné pro čísla, barevnou
  paletu, která se řídí světlým nebo tmavým motivem Home Assistantu, karty,
  štítky a legendu ke kresbám. Nic se nenačítá z internetu, takže panel funguje
  i v domě bez připojení a nikomu cizímu neprozrazuje, co chováte.

**English**

- The add-on now knows where every animal actually sits. A room holds cabinets,
  a cabinet is divided into compartments at the heights the joiner cut them, and
  a compartment holds either a terrarium or a whole breeding rack. Everything is
  recorded in millimetres, so what is on the screen is what was built.
- A rack is described the way it was bought or made: how many shelves, how far
  apart, how thick the shelf and the dividers are, and one entry per column with
  its width and the tub that goes in it. The boxes are then created for you, one
  per shelf and column, and every one of them gets a code you can read out loud.
  Shelves and columns are numbered or lettered as you prefer, or labelled by
  hand.
- Adding a shelf, widening a column, adding a column or removing one keeps the
  boxes that already hold an animal and reports what would not fit, instead of
  quietly renumbering the rack around its occupants.
- Before a rack is accepted it is measured against the compartment it goes into.
  A rack that is a millimetre too wide or too tall is refused with the figure
  that is wrong, and the space left over is shown so you know what you have.
- Home Assistant entities are no longer attached to an enclosure alone. A sensor
  or a switch can be attached to a room, a cabinet, a circuit, a whole rack, one
  shelf, one column or one box, and a box reads whatever reaches it, most
  specific first. One temperature probe on a shelf therefore serves every box on
  that shelf without being entered twenty times, which is how a heat zone is
  described.
- The temperature and humidity a place should hold can be recorded per species
  or per enclosure, by day and by night, together with a season, so what the
  animal needs and what the sensor reads can finally be compared.
- Housing rules record how much floor an animal of a given weight or length
  needs, so a box can be judged too small before the animal is moved into it.
- Every move is kept: which animal, out of where, into where, when and why.
- Circuits record what feeds a place: the heating, the light, the thermostat and
  the breaker it hangs on, with its rated power and the temperature its bimetal
  cut-out is set to.
- Upkeep is recorded per place: the substrate, the lamp, the filter, the
  thermostat, with how often it is due and when it was last done.
- The whole housing can be written once in a single description file on the
  storage share and read in, which builds the rooms, tubs, racks, cabinets,
  compartments, circuits, target ranges and upkeep in one go. Reading the same
  file again changes nothing, so a correction is made in the file and read in
  once more.
- New Housing screens show all of it: every cabinet drawn to scale with its
  compartments and the boxes inside its racks, a rack on its own as its grid,
  and one box or terrarium at a time with its occupant, the entities that reach
  it, its target range, its upkeep and who lived there before. Every shape is a
  link to the thing it draws.
- Lettering follows the size of the drawing it is on, so a code on a rack
  486 mm wide is no longer set as large as the name of a cabinet two metres
  across. A rack of one column is also no longer stretched across the panel.
- The overview names a rack rather than drawing its boxes, because at the size
  of a card a box code would be a few pixels tall. The boxes are drawn on the
  cabinet's own page, where there is room for them.
- On the Housing overview the cabinets are drawn against one another: the widest
  fills its card and the rest are drawn to the same scale, so a cabinet 1600 mm
  wide is visibly wider than one of 1000 mm instead of both filling their card.
- Nobody is named in the corner when nobody is signed in. Outside Home
  Assistant the panel showed the word unknown there.
- Lettering on a drawing is measured against the shape it sits in. A label is
  set as large as it will go, drops its second line when there is no room, and
  is left off entirely once it would be too small to read, so nothing runs out
  of its own compartment and across the next one.
- A word that is the same in both languages, Rack among them, is no longer
  reported as a missing translation. The catalogue is asked whether it carries
  the message instead of the two strings being compared.
- The panel has been given its own appearance: a typeface for headings and one
  for figures, a palette that follows the light or dark theme Home Assistant is
  in, cards, chips and a legend for the drawings. Nothing is loaded from the
  internet, so the panel works in a house with no connection and asks nobody
  else what you keep.

## 0.0.6

**Česky**

- Zvířata jde zapisovat, vypisovat, otevírat, upravovat a odebírat. Seznam
  ukazuje pro každé zvíře jednu kartu s označením, názvem morfu, stavem a údaji,
  které člověk hledá nejdřív, a jde ho zúžit podle druhu, pohlaví, stavu
  a umístění a hledáním v označení a jménu.
- Každé zvíře má vlastní číslo: kód druhu a pořadové číslo, například `PR-0001`,
  takže dvě zvířata nikdy nemají stejné označení, ani když se přidají ve stejnou
  chvíli.
- Název morfu se skládá z genů, které zvíře nese, v pořadí, v jakém ho píšou
  chovatelé: nejdřív viditelné geny, pak vizuální recesivní geny, pak plné hety
  a nakonec možné hety s procentem. Dva geny jednoho komplexu se nahradí názvem,
  který pro tu dvojici používají chovatelé, takže Lesser s Mojave se píše jako
  BEL a dva Yellow Belly jako Ivory.
- Formulář přijme jen takovou formu, v jaké může zvíře gen skutečně nést:
  u recesivního genu het, možný het nebo vizuál, u dominantního nebo neúplně
  dominantního single nebo super. Možný het potřebuje procento od 1 do 99,
  pravděpodobnost u čehokoli jiného se odmítne, stejný gen nejde uvést dvakrát
  a zvíře nemůže nést tři geny jednoho komplexu.
- Gen, před kterým chovatelé varují, se u zvířete označí i s vypsaným varováním,
  mimo jiné wobble u Spidera.
- Uložení zvířete, které mezitím změnil někdo jiný, se odmítne, místo aby se
  jeho změna přepsala.
- Odebrání zvířete ho odstraní ze seznamu, ale jeho záznam zůstane, takže
  potomci o rodiče nepřijdou.
- Obrazovky jsou kompletně v češtině. Angličtina je zdrojový jazyk a už nemá
  vlastní katalog překladů.

**English**

- Animals can be recorded, listed, opened, edited and removed. The list shows
  one card per animal with its identifier, morph name, status and the facts you
  look for first, and it narrows by species, sex, status, enclosure and a search
  over the identifier and the name.
- Every animal is numbered on its own: the species code and a running number,
  such as `PR-0001`, so two animals never share an identifier even when they are
  added at the same moment.
- The morph name is composed from the genes the animal carries, in the order the
  hobby writes it: visible genes first, then visual recessives, then full hets,
  then possible hets with their percentage. Two genes on one complex are replaced
  by the name the hobby gives the pair, so Lesser with Mojave reads BEL and two
  Yellow Bellies read Ivory.
- The form only accepts a form the gene can actually be carried in: het,
  possible het or visual for a recessive gene, single or super for a dominant or
  incompletely dominant one. A possible het needs a percentage between 1 and 99,
  a probability on anything else is refused, the same gene cannot be listed
  twice, and an animal cannot carry three genes of one complex.
- A gene the hobby warns about is marked on the animal with the warning spelled
  out, the wobble of Spider among them.
- Saving an animal that somebody else changed in the meantime is refused instead
  of overwriting their change.
- Removing an animal takes it off the list and keeps its record, so its
  offspring keep their parents.
- The screens are complete in Czech. English is the source language and no
  longer carries a catalogue of its own.

## 0.0.5

**Česky**

- Add-on má teď databázi. Vytvoří se při prvním spuštění, při každém dalším se
  zaktualizuje a leží v datovém adresáři add-onu, takže ji Home Assistant
  zálohuje spolu se vším ostatním.
- Celá struktura záznamů je hotová: zvířata s genetikou a rodiči, události,
  umístění, páry, snůšky, prodeje, dokumenty, připomínky, výdaje a kolonie
  krmných zvířat s pohyby zásob.
- Krajty královské, agamy vousaté a želvy pardálí se dodávají jako známé druhy,
  spolu se seznamem genů krajty královské, genovými komplexy a dvojicemi, které
  chovatelé znají pod vlastním názvem, jako BEL, Ivory a Highway. Referenční
  data jsou uložená v upravitelném YAML a jejich opětovné načtení nic nezmění,
  takže aktualizace nikdy nezdvojí ani nepřepíše, co už tam je.
- Peníze se ukládají přesně, ne jako binární číslo s plovoucí čárkou, a každé
  časové razítko se ukládá v UTC a načítá zpět i s časovým pásmem.

**English**

- The add-on now has a database. It is created on first start, brought up to
  date on every start, and lives in the add-on data directory so Home Assistant
  backs it up with everything else.
- The full record structure is in place: animals with their genetics and their
  parents, events, enclosures, pairings, clutches, sales, documents, reminders,
  expenses and the feeder colonies with their stock movements.
- Ball pythons, bearded dragons and leopard tortoises ship as known species,
  together with the ball python gene list, the gene complexes, and the pairs
  the hobby knows under their own name such as BEL, Ivory and Highway. The
  reference data is stored in editable YAML and reapplying it changes nothing,
  so an update never duplicates or overwrites what is already there.
- Money is stored exactly rather than as a binary float, and every timestamp is
  stored in UTC and read back with its time zone attached.

## 0.0.4

**Česky**

- Opraveno: soubor stylů i všechny ostatní statické soubory vracely v panelu
  přes ingress chybu 404, takže se panel vykresloval bez stylů. Prefix ingressu
  se teď vrací zpět do cesty požadavku, jak vyžaduje specifikace ASGI, takže
  připojené aplikace správně vyhodnocují vlastní cesty.

**English**

- Fixed the stylesheet and every other asset returning 404 behind the ingress
  panel, which made the panel render unstyled. The ingress prefix is now added
  back to the request path, as the ASGI specification requires, so mounted
  applications resolve their own paths correctly.

## 0.0.3

**Česky**

- Panel běží přes ingress Home Assistantu: každý odkaz a soubor stylů teď nese
  prefix cesty ingressu, takže add-on funguje v postranním panelu i v mobilní
  aplikaci Companion.
- K add-onu smí přistupovat jen Supervisor. Požadavky z jakékoli jiné adresy se
  odmítnou a kontrola používá skutečnou adresu protistrany, ne přeposlanou
  hlavičku, kterou si volající může nastavit sám.
- Přihlášený uživatel Home Assistantu se čte z hlaviček ingressu a zobrazuje se
  v horní liště; od příštího úkolu se bude zapisovat ke každému záznamu.
- Každý požadavek, který mění stav, potřebuje token CSRF, který se vydává
  v cookie SameSite a vrací zpět v hlavičce nebo v poli formuláře.
- Chyby vracejí přeloženou stránku, u požadavků HTMX vložený fragment a klientům
  API JSON. Výpisy zásobníku zůstávají v logu.
- Logy jsou strukturované: každý řádek nese ID požadavku, uživatele a cestu,
  a to jako čitelný text nebo jako JSON.
- K dispozici je čeština i angličtina. Jazyk se řídí volbou add-onu, nebo
  prohlížečem, když volba zůstane na `auto`. Kalendářní data, čísla a částky se
  řídí jazykem, nastaveným časovým pásmem a nastavenou měnou.
- Volby se načítají ze Supervisoru a pro vývoj je lze přepsat proměnnými
  prostředí s prefixem `HERPKEEPER_`.

**English**

- The panel is served through Home Assistant ingress: every link and stylesheet
  now carries the ingress path prefix, so the add-on works inside the sidebar
  and in the companion app.
- Only the Supervisor may reach the add-on. Requests from any other address are
  refused, and the check uses the real peer address rather than a forwarded
  header that a caller could set.
- The signed-in Home Assistant user is read from the ingress headers and shown
  in the header bar; it will be recorded on every entry from the next task on.
- Every state changing request needs a CSRF token, issued in a SameSite cookie
  and echoed back in a header or a form field.
- Errors return a translated page, or an inline fragment for HTMX requests, or
  JSON for API clients. Tracebacks stay in the log.
- Logs are structured: every line carries a request id, the user and the path,
  as readable text or as JSON.
- Czech and English are both available. The language follows the add-on option,
  or the browser when the option is left on `auto`. Dates, numbers and amounts
  follow the language, the configured time zone and the configured currency.
- Options are read from the Supervisor and can be overridden for development
  with `HERPKEEPER_`-prefixed environment variables.

## 0.0.2

**Česky**

- Add-on teď obsahuje samotnou aplikaci: službu FastAPI na portu ingressu
  s endpointem pro kontrolu stavu a kostrou panelu.
- Základní obraz je teď napevno nastavený na `python:3.12-slim-bookworm` přímo
  v Dockerfilu. Supervisor nahrazoval základní obraz uvedený v `build.yaml`
  vlastním základem na Alpine, kde `apt-get` neexistuje, a obraz se proto
  nepodařilo sestavit.
- Odstraněn soubor `build.yaml`. Základní obraz už nejde přepsat mimo
  Dockerfile, takže lokální sestavení, sestavení v CI i v Home Assistantu
  zůstávají totožná.

**English**

- The add-on now ships the application itself: a FastAPI service on the ingress
  port with a health endpoint and the panel shell.
- Pinned the base image to `python:3.12-slim-bookworm` directly in the
  Dockerfile. The Supervisor replaced the base image declared in `build.yaml`
  with its own Alpine base, where `apt-get` does not exist, so the image failed
  to build.
- Removed `build.yaml`. The base image is no longer overridable from outside the
  Dockerfile, which keeps the local, CI and Home Assistant builds identical.

## 0.0.1

**Česky**

- Kostra repozitáře: konfigurace add-onu, překlady voleb (en, cs), dokumentace.
  Samotná aplikace zatím není součástí.

**English**

- Repository skeleton: add-on configuration, option translations (en, cs), documentation. The application itself is not included yet.
