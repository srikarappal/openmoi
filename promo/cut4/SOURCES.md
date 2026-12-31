# What in this film is not ours, where it came from and under what terms

None of these files is in git. Fetch them again from the addresses below, then run `tools/treat.py` for the
opening's photographs, `tools/era_sounds.py`, `tools/swarm.py` and `tools/surf.py` for its sounds and
`tools/music_beds.py` for its music. Rights were read at each source on 2026-12-29 to 2026-12-31. Public domain
covers copyright only: no voice here endorses openMoi, and the film's last card says so.

## Music (`assets/audio/music/`)

| Piece | Used for | Recording | License | File |
|---|---|---|---|---|
| Grieg, Peer Gynt Suite No. 1: Morning Mood | the first sunrise, the name, the ending | Musopen Symphony | Public domain | commons.wikimedia.org/wiki/File:Grieg_-_Peer_Gynt_Suite_No._1,_Op._46_-_I._Morning_Mood_(Musopen_Symphony).flac |
| the same suite: In the Hall of the Mountain King | under the history, breaking loose as the feed takes over | Musopen Symphony | Public domain | commons.wikimedia.org/wiki/File:Grieg_-_Peer_Gynt_Suite_No._1,_Op._46_-_IV._In_the_Hall_of_the_Mountain_King_(Musopen_Symphony).flac |
| the same suite: Anitra's Dance | the tour of what openMoi does | Musopen Symphony | Public domain | commons.wikimedia.org/wiki/File:Grieg_-_Peer_Gynt_Suite_No._1,_Op._46_-_III._Anitra%27s_Dance_(Musopen_Symphony).flac |

Grieg died in 1907, so the music is public domain. The recordings are Musopen's, released to the public domain. The
version of the Mountain King made for a 2010 film is somebody's recording and arrangement, and is not used.

## Photographs in the opening (`assets/img/opening/`)

| Beat | What it shows | Author | License | File |
|---|---|---|---|---|
| 1958 | The round screen of a SAGE air defence console | Joi Ito | CC BY 2.0 | commons.wikimedia.org/wiki/File:SAGE_console.jpeg |
| 1964 | Douglas Engelbart's prototype mouse, Computer History Museum | Michael Hicks | CC BY 2.0 | commons.wikimedia.org/wiki/File:Douglas_Engelbart%27s_prototype_mouse_-_Computer_History_Museum.jpg |
| 1984 | A Macintosh 128K, January 1984 | Bernard Gotfryd (Library of Congress) | Public domain | commons.wikimedia.org/wiki/File:Macintosh_128k_computer,_January_1984,_by_Bernard_Gotfryd_-_(cropped_to_remove_individual).jpg |
| 1991 | A globe | Commons contributor ("own work") | Public domain | commons.wikimedia.org/wiki/File:Old_globe_from_the_castle_museum.jpg |
| 1998 | A magnifying glass over a stamp | Heptagon | Public domain | commons.wikimedia.org/wiki/File:Magnifying_glass2.jpg |
| 2009 | A phone in a hand | Marcus Quigmire | CC BY 2.0 | commons.wikimedia.org/wiki/File:IPhone_(962904388).jpg |

The CC BY credit is on the film's last card: "Joi Ito, Michael Hicks, Marcus Quigmire (CC BY 2.0)".

## Footage (`assets/video/`)

| Shot | Source | License |
|---|---|---|
| Sunrise over mountains, at the start and at the end | Mixkit, "Beautiful sunrise landscape" (video 1944) | Mixkit Stock Video Free License |
| Wildflowers in wind | Pexels, "Flowers Swaying on Wind" by Daejeung Kim (video 14215801) | Pexels License |
| The day film: a shore at low tide | Mixkit, "Low tide at the beach" (video 7509) | Mixkit Stock Video Free License |
| The day film: a sea anemone | Mixkit, "Sea anemone at the coral reef" (video 9846) | Mixkit Stock Video Free License |
| The day film: a runner on a road, from the air | Mixkit, "Woman jogging down a road seen from the air" (video 33369) | Mixkit Stock Video Free License |
| The day film: a chip | Mixkit, "Microchip technology close up" (video 1140) | Mixkit Stock Video Free License |

The pictures on the posts, in the newspaper, the comic and the poster (`assets/img/day/`) are frames of those four
clips. Mixkit's license allows use in a film and forbids passing the files on, so they stay out of git.

## Voices in the opening (`assets/audio/opening/`)

| File | Who, where, when | Words | Source | Rights |
|---|---|---|---|---|
| sage_display | The narrator of "On Guard! The Story of SAGE", about 1956 | "A computer generated visual display, on call as needed." | archive.org/details/OnGuard1956 (the mp3, from 3:43.7) | Marked public domain by the Prelinger Archives. Made by IBM's Military Products Division, so not a federal work; renewal records were not checked |
| clinton_cat | Bill Clinton, Knoxville, 10 Oct 1996 | "Now even my cat has its own web page." | National Archives, NAID 192123393 (White House Communications Agency audio), from 55:41.8 | Unrestricted |
| obama_distraction | Barack Obama, Hampton University, 9 May 2010 | "Information becomes a distraction, a diversion, a form of entertainment" | obamawhitehouse.archives.gov/videos/2010/May/050910_HamptonVA.mp3, from 8:15 | Not copyright protected (government produced) |
| harris_slot, harris_scrolling | Tristan Harris, Senate Commerce subcommittee, 25 Jun 2019 | "You pull to refresh your newsfeed that operates like a slot machine." "We naturally remove the stopping cues and this is what keeps people scrolling." | The Senate's own recording (senate.gov, commerce062519), from 43:12 and 43:31 | Federal work, public information |
| kennedy_moon, kennedy_hard | John F. Kennedy, Rice University, 12 Sep 1962 | "We choose to go to the moon." "Not because they are easy, but because they are hard." | JFK Library recording on Wikimedia Commons (Jfk_rice_university_we_choose_to_go_to_the_moon.ogg), from 8:37 and 8:52 | Public domain (National Archives) |

Each voice is named on screen while it speaks and its words are shown. Taken from each archive's own file, never
from C-SPAN or YouTube. The voices describe a screen, the web and how a feed works; none names a company.

## The voice of openMoi's own film and morning brief (`assets/audio/day_voice.m4a`, `brief_voice.m4a`)

Orpheus (canopylabs, 3B, Apache 2.0), voice "tara", through the ungated copy `unsloth/orpheus-3b-0.1-ft` with the
SNAC codec (MIT). Spoken by `tools/speak_orpheus.py` on a DGX on the owner's own network; the model, its weights and
every file made there were deleted afterwards. The words are written for the film, not by the product. Eighteen
takes in five voices are kept in `recordings/promo/cut4/voice_samples/`.

## Sounds

| Sound | Source | Rights |
|---|---|---|
| Birdsong under the sunrise, at both ends | Wikimedia Commons, Birdsong_mild_sunny_day.ogg | Public domain |
| A modem handshake (1991) | Wikimedia Commons, Dial_up_modem_noises.ogg | Public domain |
| A ping, clicks, keys, typing, alerts, pops | The effects bundled with HyperFrames (`media-use/audio/assets/sfx`), mixed by `tools/era_sounds.py` and `tools/swarm.py` | With the tool |
| The hiss under the archive beats, the shore under the day film | Made from noise by ffmpeg and `tools/surf.py` | Ours |

## Not used

* The first three cuts' score ("Drawing the Sky", Mixkit) and the Mac's built in speech: replaced.
* A Senate exchange about advertising and a whistleblower's line about one company: no voice is aimed at a company.
* Apple's 1984 and 2007 keynotes (Apple's copyright) and Douglas Engelbart's 1968 demo (SRI's, by permission only).
* The platforms' marks around the feed, and X's mark on the receipt: the problem is shown without them.

## Elsewhere

* Platform marks (`assets/logos/`): each owner's own file, through `hyperframes media-use resolve --type logo`.
  They appear only where a source is named, with "Marks belong to their owners. openMoi is not affiliated with them."
* The painted landscape (`assets/img/morning.png`) is the product's own banner; the type is under the SIL OFL.
* Every person, post, page and number in the product scenes is invented.
