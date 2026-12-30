# What in this film is not ours, where it came from and under what terms

None of these files is in git. Fetch them again from the addresses below, then run `tools/treat.py` for the
opening's photographs, `tools/era_sounds.py` and `tools/swarm.py` for its sounds. Rights were read at each source on
2026-12-29 and 2026-12-30. Public domain covers copyright only: no voice here endorses openMoi. The end credits
should say so.

## Photographs in the opening (`assets/img/opening/`)

| Beat | What it shows | Author | License | File |
|---|---|---|---|---|
| 1958 | The round screen of a SAGE air defence console | Joi Ito | CC BY 2.0 | commons.wikimedia.org/wiki/File:SAGE_console.jpeg |
| 1964 | Douglas Engelbart's prototype mouse, Computer History Museum | Michael Hicks | CC BY 2.0 | commons.wikimedia.org/wiki/File:Douglas_Engelbart%27s_prototype_mouse_-_Computer_History_Museum.jpg |
| 1984 | A Macintosh 128K, January 1984 | Bernard Gotfryd (Library of Congress) | Public domain | commons.wikimedia.org/wiki/File:Macintosh_128k_computer,_January_1984,_by_Bernard_Gotfryd_-_(cropped_to_remove_individual).jpg |
| 1991 | A globe | Commons contributor ("own work") | Public domain | commons.wikimedia.org/wiki/File:Old_globe_from_the_castle_museum.jpg |
| 1998 | A magnifying glass over a stamp | Heptagon | Public domain | commons.wikimedia.org/wiki/File:Magnifying_glass2.jpg |
| 2009 | A phone in a hand | Marcus Quigmire | CC BY 2.0 | commons.wikimedia.org/wiki/File:IPhone_(962904388).jpg |

## Photographs in the posts openMoi made its video from (`assets/img/day/`)

| Post | What it shows | Author | License | File |
|---|---|---|---|---|
| Maya, Instagram | Green anemones in a tide pool | Olympic National Park (National Park Service) | Public domain | commons.wikimedia.org/wiki/File:Green_anemones_tidepools_ruby_beach_d_archuleta_march_04_2015_(17296417506).jpg |
| Maya, LinkedIn | A tide pool with sea stars | National Marine Sanctuaries (NOAA) | Public domain | commons.wikimedia.org/wiki/File:Tidepool_(42690526430).jpg |
| Dev, X | A chip | National Institute of Standards and Technology | Public domain | commons.wikimedia.org/wiki/File:1-volt_standard_chip_(5940300191).jpg |
| Lena, her own site | A runner in fog | Alison Christine | CC BY 2.0 | commons.wikimedia.org/wiki/File:Jog_in_the_fog.jpg |

Credits the CC BY photographs require: "Joi Ito, Michael Hicks, Marcus Quigmire, Alison Christine: CC BY 2.0".

## Footage in the opening (`assets/video/`)

| Shot | Source | License |
|---|---|---|
| Sunrise over mountains | Mixkit, "Beautiful sunrise landscape" (video 1944) | Mixkit Stock Video Free License |
| Wildflowers in wind | Pexels, "Flowers Swaying on Wind" by Daejeung Kim (video 14215801) | Pexels License |

## Voices in the opening (`assets/audio/opening/`)

| File | Who, where, when | Words | Source | Rights |
|---|---|---|---|---|
| sage_display | The narrator of "On Guard! The Story of SAGE", about 1956 | "A computer generated visual display, on call as needed." | archive.org/details/OnGuard1956 (the mp3, from 3:43.7) | Marked public domain by the Prelinger Archives. Made by IBM's Military Products Division, so not a federal work; renewal records were not checked |
| clinton_cat | Bill Clinton, Knoxville, 10 Oct 1996 | "Now even my cat has its own web page." | National Archives, NAID 192123393 (White House Communications Agency audio), from 55:41.8 | Unrestricted |
| obama_distraction | Barack Obama, Hampton University, 9 May 2010 | "Information becomes a distraction, a diversion, a form of entertainment" | obamawhitehouse.archives.gov/videos/2010/May/050910_HamptonVA.mp3, from 8:15 | Not copyright protected (government produced) |
| harris_slot, harris_scrolling | Tristan Harris, Senate Commerce subcommittee, 25 Jun 2019 | "You pull to refresh your newsfeed that operates like a slot machine." "We naturally remove the stopping cues and this is what keeps people scrolling." | The Senate's own recording (senate.gov, commerce062519), from 43:12 and 43:31 | Federal work, public information |
| kennedy_moon, kennedy_hard | John F. Kennedy, Rice University, 12 Sep 1962 | "We choose to go to the moon." "Not because they are easy, but because they are hard." | JFK Library recording on Wikimedia Commons (Jfk_rice_university_we_choose_to_go_to_the_moon.ogg), from 8:37 and 8:52 | Public domain (National Archives) |

Taken from each archive's own file, never from C-SPAN or YouTube. The voices describe a screen, the web and how a
feed works; none names a company.

## Sounds

| Sound | Source | Rights |
|---|---|---|
| Birdsong under the first shots | Wikimedia Commons, Birdsong_mild_sunny_day.ogg | Public domain |
| A modem handshake (1991) | Wikimedia Commons, Dial_up_modem_noises.ogg | Public domain |
| A ping, clicks, keys, typing, alerts, pops | The effects bundled with HyperFrames (`media-use/audio/assets/sfx`), mixed by `tools/era_sounds.py` and `tools/swarm.py` | With the tool |
| The hiss under the archive beats | Made with ffmpeg's noise source | Ours |

## The voice of openMoi's own video and audio

Kokoro (82M, Apache 2.0), voice "Heart", run on this Mac by `hyperframes tts`. openMoi called it as its speaking
command (`PROMO_SAY`, see `shell/tests/real/promo_day.spec.ts`); the words are the script its linked model wrote.

## Not used

* A Senate exchange about advertising and a whistleblower's line about one company: taken out on 2026-12-29, so
  that no voice in the film is aimed at a company.
* Apple's 1984 Macintosh introduction and 2007 iPhone keynote: Apple's copyright, whoever hosts a copy.
* Douglas Engelbart's 1968 demo: SRI International's, by permission only.
* An iris photograph and the platforms' marks around the feed: the problem is shown without them.

## Elsewhere

* Platform marks (`assets/logos/`): each owner's own file, through `hyperframes media-use resolve --type logo`.
  They appear only where a source is named, with "Marks belong to their owners. openMoi is not affiliated with them."
* Music (`assets/audio/music_drawing_the_sky.mp3`): Mixkit, "Drawing the Sky", Mixkit free license.
* The painted landscape (`assets/img/morning.png`) and the type are openMoi's own; fonts under the SIL OFL.
