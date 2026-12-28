import { readFileSync } from "node:fs"
import path from "node:path"
import { describe, expect, it } from "vitest"
import { apply_transform, extract_records, is_good_extraction, read_field } from "../../src/shared/extract"
import type { ExtractorSpec } from "../../src/shared/types"

const REPO_DIR = path.resolve(__dirname, "..", "..", "..")
const X_SPEC: ExtractorSpec = JSON.parse(readFileSync(path.join(REPO_DIR, "extractors", "x_home_timeline.json"), "utf-8"))

function post(handle: string, post_id: number, extras = ""): string {
  return `<article data-testid="tweet">
    <div data-testid="User-Name"><a href="/${handle}"><span>${handle.toUpperCase()}</span></a></div>
    <a href="/${handle}/status/${post_id}/analytics">stats</a>
    <a href="/${handle}/status/${post_id}"><time datetime="2026-11-04T10:00:00.000Z">2h</time></a>
    <div data-testid="tweetText">  hello
      from ${handle} </div>${extras}
  </article>`
}

function page(html: string): Document {
  return new DOMParser().parseFromString(`<html><body>${html}</body></html>`, "text/html")
}

describe("the shipped Reddit spec", () => {
  it("reads a feed's posts from their own attributes: the subreddit as who, a picture when there is one", () => {
    const spec: ExtractorSpec = JSON.parse(readFileSync(path.join(REPO_DIR, "extractors", "reddit_feed.json"), "utf-8"))
    const doc = page(`
      <shreddit-post id="t3_abc12" permalink="/r/technology/comments/abc12/chip_news/" post-title="New chip doubles battery life" author="maya_k"
        subreddit-prefixed-name="r/technology" created-timestamp="2026-11-12T18:00:00.000000+0000" score="512" comment-count="88">
        <div slot="post-media-container"><img class="preview-img" src="https://preview.redd.it/chip.jpg?width=640"></div>
      </shreddit-post>
      <shreddit-post id="t3_def34" permalink="/r/AskReddit/comments/def34/a_question/" post-title="What changed your mind?" author="sam" subreddit-prefixed-name="r/AskReddit">
        <div slot="text-body"><p>Asking for a friend.</p></div>
      </shreddit-post>`)
    expect(extract_records(doc, spec, "https://www.reddit.com/")).toEqual([
      {
        url: "https://www.reddit.com/r/technology/comments/abc12/chip_news/", title: "New chip doubles battery life", author_name: "r/technology", author_handle: "maya_k",
        published_at: "2026-11-12T18:00:00.000000+0000", image_url: "https://preview.redd.it/chip.jpg?width=640", "extra.score": "512", "extra.comments": "88", native_id: "t3_abc12",
      },
      { url: "https://www.reddit.com/r/AskReddit/comments/def34/a_question/", title: "What changed your mind?", text: "Asking for a friend.", author_name: "r/AskReddit", author_handle: "sam", native_id: "t3_def34" },
    ])
  })
})

describe("a post's picture on X", () => {
  it.each([
    ["a photo", `<div data-testid="tweetPhoto"><img src="https://pbs.twimg.com/media/a.jpg"></div>`, "https://pbs.twimg.com/media/a.jpg"],
    ["a photo still only a background", `<div data-testid="tweetPhoto"><div style="background-image: url(&quot;https://pbs.twimg.com/media/b.jpg&quot;);"></div></div>`, "https://pbs.twimg.com/media/b.jpg"],
    ["a video's poster", `<div data-testid="videoPlayer"><video poster="https://pbs.twimg.com/amplify_video_thumb/1/img/c.jpg"></video></div>`, "https://pbs.twimg.com/amplify_video_thumb/1/img/c.jpg"],
    ["a link card", `<div data-testid="card.wrapper"><img src="https://pbs.twimg.com/card_img/d.jpg"></div>`, "https://pbs.twimg.com/card_img/d.jpg"],
    ["no picture", "", undefined],
  ])("is read from %s", (_name, extras, expected) => {
    const [record] = extract_records(page(post("maya", 7, extras)), X_SPEC, "https://x.com/home")
    expect(record.image_url).toBe(expected)
  })
})

// X's page as of late 2026, from a public profile: no test ids and no time element; ids end in what the part is.
function new_post(handle: string, post_id: string, attachments = ""): string {
  return `<div role="article" id="_r_1g_">
    <a href="/${handle}/status/${post_id}"></a>
    <article role="none">
      <div><a href="/${handle}"><img src="https://pbs.twimg.com/profile_images/1/${handle}_normal.jpg" alt="${handle}"></a>
        <div id="_r_1f_-author"><a href="/${handle}"><span>${handle.toUpperCase()}</span></a><a href="/${handle}"><span>@${handle}</span></a><a id="_r_1f_-time" href="/${handle}/status/${post_id}">19h</a></div>
      </div>
      <span id="_r_1f_-text">Watch the <a href="/astro">@astro</a> spacewalk</span>
      <div id="_r_1f_-attachments">${attachments}</div>
      <div id="_r_1f_-counts" role="group"><button aria-label="12 Replies. Reply"></button></div>
    </article>
  </div>`
}

describe("the shipped X spec on X's newer page", () => {
  it("reads who, the words, the face and the picture, with the time out of the post's own id", () => {
    const doc = page(
      new_post("nasa", "2137141555320287367", `<img src="https://pbs.twimg.com/media/HaVO?format=jpg&amp;name=small" alt="Image">`) +
        new_post("esa", "2136484613333627248", `<video poster="https://video.twimg.com/thumb/1.jpg"></video>`) +
        new_post("jaxa", "2136220373238645168"),
    )
    expect(extract_records(doc, X_SPEC, "https://x.com/home")).toEqual([
      {
        url: "https://x.com/nasa/status/2137141555320287367",
        native_id: "2137141555320287367",
        author_name: "NASA",
        author_handle: "nasa",
        text: "Watch the @astro spacewalk",
        published_at: "2026-12-27T11:00:27.615Z",
        image_url: "https://pbs.twimg.com/media/HaVO?format=jpg&name=small",
        "extra.avatar_url": "https://pbs.twimg.com/profile_images/1/nasa_normal.jpg",
      },
      {
        url: "https://x.com/esa/status/2136484613333627248",
        native_id: "2136484613333627248",
        author_name: "ESA",
        author_handle: "esa",
        text: "Watch the @astro spacewalk",
        published_at: "2026-12-25T15:30:00.440Z",
        image_url: "https://video.twimg.com/thumb/1.jpg",
        media_kind: "video",
        "extra.avatar_url": "https://pbs.twimg.com/profile_images/1/esa_normal.jpg",
      },
      {
        url: "https://x.com/jaxa/status/2136220373238645168",
        native_id: "2136220373238645168",
        author_name: "JAXA",
        author_handle: "jaxa",
        text: "Watch the @astro spacewalk",
        published_at: "2026-12-24T22:00:00.692Z",
        "extra.avatar_url": "https://pbs.twimg.com/profile_images/1/jaxa_normal.jpg",
      },
    ])
  })

  it("reads a time out of an id that carries one and nothing out of one that does not", () => {
    expect(apply_transform("/NASA/status/2137141555320287367", "snowflake_time", "https://x.com/home")).toBe("2026-12-27T11:00:27.615Z")
    expect(apply_transform("/story/42", "snowflake_time", "https://x.com/home")).toBeNull()
  })
})

describe("extract_records with the shipped X spec", () => {
  it("reads posts, absolute urls, handles, media and ids", () => {
    const doc = page(
      post("maya", 101, `<div data-testid="tweetPhoto"><img src="https://pbs.twimg.com/media/a.jpg"></div>`) +
        post("bob", 102, `<div data-testid="videoPlayer"></div>`),
    )
    const records = extract_records(doc, X_SPEC, "https://x.com/home")
    expect(records).toEqual([
      {
        url: "https://x.com/maya/status/101",
        author_name: "MAYA",
        author_handle: "maya",
        text: "hello from maya",
        published_at: "2026-11-04T10:00:00.000Z",
        image_url: "https://pbs.twimg.com/media/a.jpg",
        native_id: "101",
      },
      {
        url: "https://x.com/bob/status/102",
        author_name: "BOB",
        author_handle: "bob",
        text: "hello from bob",
        published_at: "2026-11-04T10:00:00.000Z",
        media_kind: "video",
        native_id: "102",
      },
    ])
  })

  it("drops items missing a required field", () => {
    const doc = page(`<article data-testid="tweet"><div data-testid="tweetText">no link</div></article>${post("maya", 7)}`)
    expect(extract_records(doc, X_SPEC, "https://x.com/home").map((record) => record.native_id)).toEqual(["7"])
  })

  it("returns nothing for a page without items", () => {
    expect(extract_records(page("<p>empty</p>"), X_SPEC, "https://x.com/home")).toEqual([])
  })
})

describe("read_field", () => {
  const root = page(`<li id="row1" data-rank="3"><a href="/a">First</a><a href="/b">Second</a><span> </span></li>`).querySelector("li") as Element

  it("supports :scope, nth, attributes and constants", () => {
    expect(read_field(root, { select: ":scope", take: "attr:id" }, "https://e.com/")).toBe("row1")
    expect(read_field(root, { select: "a", take: "text", nth: 1 }, "https://e.com/")).toBe("Second")
    expect(read_field(root, { select: "a", take: "attr:href", transform: "absolute_url" }, "https://e.com/list")).toBe("https://e.com/a")
    expect(read_field(root, { select: "a", take: "const:link" }, "https://e.com/")).toBe("link")
  })

  it("returns null for missing targets, attributes, blank text and unknown takes", () => {
    expect(read_field(root, { select: "img", take: "attr:src" }, "https://e.com/")).toBeNull()
    expect(read_field(root, { select: "a", take: "attr:title" }, "https://e.com/")).toBeNull()
    expect(read_field(root, { select: "span", take: "text" }, "https://e.com/")).toBeNull()
    expect(read_field(root, { select: "a", take: "html" }, "https://e.com/")).toBeNull()
    expect(read_field(root, { select: "a", take: "text", nth: 5 }, "https://e.com/")).toBeNull()
  })
})

describe("apply_transform", () => {
  it.each([
    ["/x/status/9", "regex:/status/(\\d+)", "9"],
    ["abc123", "regex:\\d+", "123"],
    ["abc", "regex:\\d+", null],
    ["abc", "regex:(", null],
    ["/maya", "strip_prefix:/", "maya"],
    ["maya", "strip_prefix:/", "maya"],
    ["2026-11-04 10:00Z", "iso_datetime", "2026-11-04T10:00:00.000Z"],
    ["soon", "iso_datetime", null],
    ["http://[bad", "absolute_url", null],
    ["kept", "unknown_transform", "kept"],
  ])("%s with %s", (value, transform, expected) => {
    expect(apply_transform(value, transform, "https://e.com/")).toBe(expected)
  })
})

describe("is_good_extraction", () => {
  it("needs three records with a url and words", () => {
    const good = { url: "https://e.com/1", title: "t" }
    expect(is_good_extraction([good, good, { url: "https://e.com/2", text: "words" }])).toBe(true)
    expect(is_good_extraction([good, good, { url: "https://e.com/3" }])).toBe(false)
    expect(is_good_extraction([])).toBe(false)
  })
})
