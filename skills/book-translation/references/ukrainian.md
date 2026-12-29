# Translating into Ukrainian

Read together with `style.md`. The spelling rules are those of the 2019 orthography.

## Punctuation and typography

- Dialogue takes a dash and a new paragraph, not quotation marks:

  > “I’m off,” said Olena. “Don’t wait up.”
  >
  > — Я пішла, — сказала Олена. — Не чекай на мене.

  When narration and speech share a paragraph in English, use `¶` to begin a new one before the dash, or move
  the line of speech to the front. Do not do it mechanically: too many breaks chop up a calm paragraph.

  > The door creaked. “Anyone home?”
  >
  > Рипнули двері.¶— Є хто вдома?

- When the author's words do not name an act of speaking, they are a sentence of their own:
  `— Ходімо. — Він узяв ліхтар.`
- Quotation marks are «»; inside them „“. Words cited within speech, titles and irony also take «».
- Dash — with spaces; hyphen only inside words. Apostrophe ’ (one kind throughout the book). Ellipsis …
- Thoughts: follow the original. Without quotation marks there, without them here.
- English italics for emphasis often become word order or a particle (саме, таки, ж) instead of italics. If
  italics mark a ship's name, a letter or a foreign word, keep the markup.

## Address

- Decide «ти» or «ви» for every pair and write it into the notes, together with the scene where it changes.
  First names in English do not mean «ти». Old friends, soldiers in a squad, lovers: «ти». Strangers, officials,
  a servant to a master: «ви».
- Use the vocative: «Олено», «капітане», «друже», not the nominative.
- "Sir", "lad", "Miss" are rendered by the relationship (пане, хлопче, панно), not always by the same word.

## Grammar that has to be decided

- Past tense verbs show gender. Settle the narrator's gender before the first sentence. If it is hidden in the
  original, use the present tense, impersonal forms or a noun phrase until it is revealed.
- Ships, robots, aliens and personified things get a gender from their Ukrainian noun. Check that it fits
  the character before you choose the noun.
- State for each foreign name whether it is declined and how: masculine names ending in a consonant are, feminine ones are not.
- Feminine forms of professions (лікарка, пілотка, дослідниця) are the norm; keep an eye on the tone of a historical setting.

## Making it sound alive

- Leave out pronouns that the verb already carries. "He took off his hat and put it on his knee" is
  «Зняв капелюха й поклав на коліно», not «Він зняв свій капелюх і поклав його на своє коліно».
- Prefer verbs to nouns: «вирішив», not «прийняв рішення»; «перевірили», not «здійснили перевірку».
- Avoid the passive with -ться and the instrumental: «це зробив майстер», not «це робиться майстром».
- Particles and connectives (ж, бо, таки, хіба, невже, адже, ото) give speech its breath. One in the right place is enough.
- Use perfective verbs with prefixes where English piles up "began to", "kept", "managed to": загомоніли, не вгавав, устиг.
- Alternate у/в, і/й, з/із/зі for euphony.
- Single-word verbs beat calques of phrasal verbs, and Ukrainian idioms beat translated ones: "it's raining cats and dogs" is «ллє як з відра».

## Rhythm

Ukrainian has no articles and drops many pronouns, so a translation from English has noticeably fewer words, often by a fifth or
a quarter. If the full stops stay where they were, the sentences come out shorter than the author's, and the prose sounds
chopped. Leaving out pronouns, right in itself, makes it worse: several bare verbs in a row read like a telegram.
The cure is not to put the pronouns back but to join (і, й, а, та, a participle in -чи or -ши, a colon, a dash) where nothing asks for the pause.

> I put the kettle on. The radio is silent. I look out at the yard. Snow has covered the steps. Nobody has been here since
> morning. I take the letter out of my pocket. I do not open it.
>
> Sentence by sentence: «Ставлю чайник. Радіо мовчить. Визираю на подвір’я. Сніг засипав сходи. Від ранку тут нікого не було.
> Дістаю з кишені листа. Не розпечатую.»
>
> As a paragraph: «Ставлю чайник і визираю на подвір’я. Радіо мовчить, сходи засипало снігом, від ранку тут нікого не
> було. Дістаю з кишені листа. Не розпечатую.»

The end stays short because the narrator is stalling there; the rest had no reason to be. See also "Rhythm belongs to the paragraph" in `style.md`.

## Calques from English

| Avoid | Better |
|---|---|
| Це має сенс (as agreement) | Слушно. / Логічно. |
| Я маю на увазі, … (filler) | Тобто… / or leave out |
| Ти в порядку? | З тобою все гаразд? |
| взяти автобус | поїхати автобусом |
| мати розмову | поговорити |
| Він знайшов себе в лісі | Він опинився в лісі |
| робити різницю | важити, мати значення |
| в кінці дня (figurative) | зрештою |
| Він був тим, хто відчинив двері | Двері відчинив саме він |

## Russianisms and officialese

| Avoid | Better |
|---|---|
| приймати участь | брати участь |
| на протязі тижня | протягом тижня |
| співпадати | збігатися |
| слідуючий | наступний, такий |
| самий кращий | найкращий |
| любий варіант ("any") | будь-який варіант |
| не дивлячись на дощ | попри дощ, незважаючи на дощ |
| відноситися до людей | ставитися до людей |
| в якості свідка | як свідок |
| так як ("because") | бо, оскільки |
| вірна відповідь | правильна відповідь |
| кидатися в очі | впадати в око |
| у відповідності до | відповідно до |

`check.py` reports letters that do not exist in Ukrainian and words that mix two alphabets (a Latin *i* or *c*
typed inside a Cyrillic word), but it cannot see a Russianism spelled with Ukrainian letters. That is the editor's work.

## Transcription

- H and G: Г for h (Гаррі), Ґ for g in recent and invented names (Ґрета); in long-established names follow
  the dictionary form (Гемінґвей, Глазго). Decide once and record it in the notes.
- Follow the 2019 spellings (проєкт, траєкторія, фоє). Check doubtful names in a dictionary.
- Real places, scientists and institutions have accepted Ukrainian names. Look them up instead of transcribing.
