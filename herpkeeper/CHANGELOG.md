# Changelog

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

- A colony nothing has ever been written against can be taken away. The moment a
  litter or a movement points at it, the numbers on the stock screen were counted
  from those rows, so the colony is closed rather than removed - the same
  distinction the collection already makes between archiving an animal and
  deleting one. The card offers the button only while the colony is empty, but
  the offer is not the guard: a litter written from another phone between the
  page loading and the button being pressed is refused here rather than assumed
  away, and the card comes back saying so.

## 0.0.24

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

- A weighing more than three times, or less than a third of, the one before it
  is questioned rather than stored. That is what a missing or an extra zero
  looks like, and no kept reptile does either to itself inside three months;
  past three months a growing juvenile genuinely can, so the question steps
  aside rather than crying wolf.
- It is asked once. The keeper is standing at the scale and can see which it
  is, so Record it anyway stores the figure as typed. Nothing that was already
  within what a scale shows is refused.

## 0.0.18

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

- The panel can be told to stay dark or light instead of following the phone
  or the desktop it is opened on. The new `theme` option takes `auto`, `light`
  or `dark`; `auto` is what it did before.
- When the housing description is not where the setting points, the screen now
  says what is actually in that folder, so a wrong file name and a wrong folder
  can be told apart at a glance. If the folder holds nothing it says so and
  reminds you that only the share is mounted into the add-on, which is why a
  path under the configuration folder can never work.

## 0.0.8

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

- Fixed the stylesheet and every other asset returning 404 behind the ingress
  panel, which made the panel render unstyled. The ingress prefix is now added
  back to the request path, as the ASGI specification requires, so mounted
  applications resolve their own paths correctly.

## 0.0.3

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

- The add-on now ships the application itself: a FastAPI service on the ingress
  port with a health endpoint and the panel shell.
- Pinned the base image to `python:3.12-slim-bookworm` directly in the
  Dockerfile. The Supervisor replaced the base image declared in `build.yaml`
  with its own Alpine base, where `apt-get` does not exist, so the image failed
  to build.
- Removed `build.yaml`. The base image is no longer overridable from outside the
  Dockerfile, which keeps the local, CI and Home Assistant builds identical.

## 0.0.1

- Repository skeleton: add-on configuration, option translations (en, cs), documentation. The application itself is not included yet.
