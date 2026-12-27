// What the setup window shows before it knows anything about you: sites to start from and samples of what one rule
// does to a page. Both are plain lists; a new site or sample is one more entry and the window draws it.

export interface StarterSource {
  name: string
  description: string
  url: string
  kind: "page" | "rss"
}

export const STARTER_SOURCES: StarterSource[] = [
  { name: "X", description: "Home timeline", url: "https://x.com/home", kind: "page" },
  { name: "Reddit", description: "Home feed", url: "https://www.reddit.com/", kind: "page" },
  { name: "Facebook", description: "News feed", url: "https://www.facebook.com/", kind: "page" },
  { name: "Instagram", description: "Home feed", url: "https://www.instagram.com/", kind: "page" },
  { name: "Amazon", description: "A search you repeat", url: "https://www.amazon.com/s?k=laptops", kind: "page" },
  { name: "Ars Technica", description: "Technology feed", url: "https://feeds.arstechnica.com/arstechnica/index", kind: "rss" },
]

// One line of a sample page. tag is why the site put it there, shown on the site's side; note is what your view
// says about a line it keeps; kept says whether the sample's rule keeps it.
export interface SampleRow {
  text: string
  from?: string
  figure?: string
  tag?: string
  note?: string
  kept: boolean
}

export interface Sample {
  site: string
  theirs: string
  rule: string
  rows: SampleRow[]
}

// The people, senders and products are made up.
export const SAMPLES: Sample[] = [
  {
    site: "Mail",
    theirs: "Inbox",
    rule: "Only mail a person wrote to me",
    rows: [
      { from: "Deals Daily", text: "48 hours only: everything 30% off", tag: "Promotion", kept: false },
      { from: "Priya Shah", text: "Can you look over the lease by Friday?", note: "Needs a reply", kept: true },
      { from: "Flyaway Rewards", text: "You have 1,204 points waiting", tag: "Newsletter", kept: false },
      { from: "Dr. Okafor's office", text: "Appointment moved to 3:40 PM", note: "On Thursday", kept: true },
    ],
  },
  {
    site: "Facebook",
    theirs: "News feed",
    rule: "Only events and birthdays from people I know",
    rows: [
      { from: "Gadget Vault", text: "10 gadgets you did not know you needed", tag: "Sponsored", kept: false },
      { from: "Lena Park", text: "Housewarming on Saturday at 6 PM", note: "Event", kept: true },
      { from: "Daily Outrage", text: "You will not believe what the council did", tag: "Suggested for you", kept: false },
      { from: "Tom Becker", text: "Turns 40 on Thursday", note: "Birthday", kept: true },
    ],
  },
  {
    site: "X",
    theirs: "For you",
    rule: "People I follow, no rage bait",
    rows: [
      { from: "@hottakes", text: "Anyone who disagrees is the problem", tag: "Trending", kept: false },
      { from: "@maya", text: "Second bakery opens Saturday", note: "Following", kept: true },
      { from: "@coinwhale", text: "This coin goes 50x by Friday", tag: "Promoted", kept: false },
      { from: "@northwind", text: "Sync is now three times faster", note: "Following", kept: true },
    ],
  },
  {
    site: "Instagram",
    theirs: "Home",
    rule: "Close friends only, no Reels",
    rows: [
      { from: "viralclips", text: "Wait for the ending", tag: "Reel", kept: false },
      { from: "jon.reyes", text: "First ride on the cargo bike", note: "Close friend", kept: true },
      { from: "glowhaus", text: "The serum everyone is talking about", tag: "Sponsored", kept: false },
      { from: "nina.okafor", text: "Sourdough, attempt nine", note: "Close friend", kept: true },
    ],
  },
  {
    site: "Shopping",
    theirs: "Search results",
    rule: "Hide laptops over $1,500",
    rows: [
      { text: "Orbit Pro 16", figure: "$1,899", tag: "Sponsored", kept: false },
      { text: "Aero 13", figure: "$999", note: "2.6 lb", kept: true },
      { text: "Fieldbook 14", figure: "$1,249", note: "3.1 lb", kept: true },
    ],
  },
]
