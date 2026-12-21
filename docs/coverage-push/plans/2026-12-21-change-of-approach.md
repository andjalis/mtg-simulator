# Covering more cards faster: what to change (2026-12-21)

A review by Claude of the approach at `main` 116df12, for whoever plans the next session. It proposes changes; nothing
here has been started.

**Short version.** Stop choosing work by English wording. Land the open PRs, make the gate faster, then choose engine
work by *missing capability*. Use per-card translation, with a behaviour test for each card, where the engine can
already do what the card says.

## Where we are

22,804 full (65.3%), 228 simplified and 11,890 partial, of 34,922 cards. The card database used here was built on
2026-10-18, so the totals are slightly lower than in a census on a fresh one (35,277 cards).

- 6,578 partial cards are blocked by a single unit, but those are 6,088 *different* units, and 5,794 of them block
  only one card. The best 1,000 units would complete about 1,490 cards.
- Merged PRs that state a gain in the title had a median of +10 to +11 full cards on 15 and 16 November. The brief
  asks for 30 or more.
- Unifying the grammar's slots has mostly paid off. I tried 25 quantities, 25 conditions and 26 noun phrases in 15 to
  19 sentence positions each. The parser accepted 88%, 97% and 91% of the combinations. The one clear hole is "add an
  amount of mana equal to N" (0 of 25).

## What to change, in order

### 1. Land the open PRs before starting new card work

65 PRs are open, and no card work has merged since 16 November. I trial-merged the 64 that aren't drafts (#880's
branch isn't on origin, so it is left out):

| Trial | PRs merged | Full cards |
| --- | ---: | ---: |
| In number order | 33 | 22,980 |
| Same, keeping both sides of conflicts in the two append-only import files | 47 | 23,118 (+314) |

- 25 of the 30 conflicts in the first trial involve `mtgsim/cards/__init__.py`. #875 removes that conflict point, so
  **merge #875 first**, then move each PR's appended lines into a registry file.
- The +314 is 394 cards gained and 80 that stop counting as full. Of those 80, 62 become simplified (not checked one
  by one) and 18 become partial, mostly the graveyard returns from #802.
- On the 47-PR tree, 8 of 9,975 tests fail because of the merge: 5 that pass on `main` and 3 that the PRs add. At
  least 5 assert that some text is still unread, which another PR now reads; avoid pinning gaps like that.
  `test_loyalty_x` and `test_mana_zone_644` expect a card to be full and it isn't, so check those two properly.
- Suggested rule: no new card branches while more than about 10 PRs are open.

### 2. Run the gate's tests in parallel

The pilot gate on #867 took 1,144 s: 823 s for the tests in one process, and about 230 s for four passes over the card
database, one after another. On a 10-core Mac, 8 processes ran the full suite (9,577 tests) in 137 s and one database
pass in 12 s. If every PR took as long as #867, gating all 65 would take about 20 hours of gate time.

Split the tests across processes, as `fast_check.py` already does, and get coverage and the parse dump from one
parallel pass. Then run one gate at a time instead of two.

### 3. Choose engine work by missing capability, not by wording

Forge describes nearly every card in a structured script, which says what a card needs without depending on its
English. I extracted the features each script uses and called a feature *missing* when almost no full card uses it
(fewer than 3 full cards, or under 20% of the cards that have it).

| Partial cards with a Forge script | Cards |
| --- | ---: |
| No missing capability: the gap is wording or composition | 3,684 |
| At least one missing capability | 6,369 |
| Parked families (Alchemy, stickers, Attractions and similar) | 765 |

The best 100 capabilities would clear the engine gap on about 2,000 cards. The best 100 English units would complete
about 300. Seven general primitives account for over half of that 2,000:

| Primitive | Cards that need it | Cards that need only it | Running total cleared |
| --- | ---: | ---: | ---: |
| Repeat an effect for each player or object, or N times | 389 | 111 | 111 |
| Choose a card, player, option or name, and refer back to it | 760 | 212 | 348 |
| Play or cast an object under stated terms (zone, cost, duration) | 526 | 152 | 513 |
| Reveal or dig until something is found; dig in another player's library | 393 | 144 | 706 |
| Effects that outlive the resolution ("until your next turn", permanent) | 507 | 152 | 911 |
| References to linked exile and to what something is attached to | 295 | 87 | 1,026 |
| Comparisons: mana value exactly N, shares a name or type with | 243 | 92 | 1,134 |

These are upper bounds. Clearing the engine gap doesn't make a card full: its text still has to be read (by the parser
or by change 4). **Test it on one family first.** Build "choose and refer back", then run a census. If fewer than
about 70 of its 212 cards become full, rethink this step before building the rest.

### 4. Use per-card translation where the engine is ready

#867 found that 14.5% of partial cards can be translated with the engine as it is, at about 50 verified cards per
agent-hour. Two adjustments:

- **Triage first.** Of the pilot's cards with no missing capability, 18 of 56 were translatable (32%); of the rest,
  about 7%. Start with the 3,684 cards above: roughly 1,200 successes at that rate (95% interval 800 to 1,700).
- **Store a rewording when one is enough.** A line such as "Skeletons you control and other Zombies you control get
  ..." can be stored as two plain sentences the parser already reads. That survives engine refactors; #867's files
  store engine field names. Rewording alone made 20 of 27 cards the pilot had translated parse as full (behaviour not
  checked). On 40 fresh random cards from the triaged pool it made 11 parse as full, so it is a first attempt, not a
  replacement for #867's format.

**Every translated card needs a behaviour test.** Of those 11, only 7 were right: 2 played wrong (Battle Angels of
Tyr, Sengir Autocrat) and 2 differed in an edge case (Daretti, Rocketeer Engineer; Questing Druid). Test the card's
main effect too, because fixing the last ignored line makes the whole card count as full.

Keep `full (translated)` as a separate count, as #867 does.

## What to stop

- **One-sentence templates for single cards.** Use change 4 for these.
- **More work on unifying conditions, quantities and noun phrases**, apart from real holes such as the mana amount.
- **Extending `forge_script.py` as a card source.** It translates 89 of 15,778 ignored lines today. Forge's data is
  more useful for choosing work.

One idea to skip: Forge features don't reveal cards that count as full but play wrong. They flagged 7 of 67 full cards
named in open `counted-full-but-wrong` issues, close to the 6% they flag among all full cards. Sampling and playing
cards is still the way to find those, and 11 such issues are open.

## Decision for the owner

Does `full (translated)` count towards the goal of supporting every card? If not, skip change 4 and put the effort
into change 3.

## Limits of these numbers

- "Missing capability" is inferred from which full cards share a feature. Checked against the pilot's hand-made
  labels, it flagged 75 of 93 needs-engine cards and 35 of 49 needs-engine-small cards, but also 9 of 27 translated
  ones.
- 1,072 partial cards had no matching Forge script and are left out of change 3.
- The full suite on `main` had 20 errors here, all for cards newer than the database used.
- Claude wrote the rewordings in one pass, with up to three tries per line, and mostly checked behaviour on one or two
  boards per card. One of the 7 right ones (Faceless One) only drops commander text that has no effect here.
- Forge's scripts are GPL-3.0. Read them from a local checkout (e68b63e was used here) and don't commit them or files
  generated from them.
