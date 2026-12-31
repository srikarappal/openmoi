import { describe, expect, it } from "vitest"
import { carries_json, json_values } from "../../src/main/capture"
import { json_records } from "../../src/shared/json_items"
import { has_shape, shaped_records } from "../../src/shared/site_shapes"

// Each site's JSON below is made up in the shape the site sends: the fields a reader goes by, wrapped as the site wraps them.
const INSTAGRAM = {
  data: {
    xdt_api__v1__feed__timeline__connection: {
      edges: [
        { node: { media: { pk: "31", code: "DAbc123", taken_at: 1_767_000_000, media_type: 1, like_count: 412, caption: { text: "First light on the ridge." }, user: { username: "maya.kim", full_name: "Maya Kim", profile_pic_url: "https://scontent.example/maya.jpg" }, image_versions2: { candidates: [{ url: "https://scontent.example/a_1080.jpg" }, { url: "https://scontent.example/a_320.jpg" }] } } } },
        { node: { media: { pk: "32", code: "DAvid456", taken_at: 1_767_000_600, media_type: 2, caption: null, user: { username: "ben.runs", full_name: "" }, carousel_media: [{ image_versions2: { candidates: [{ url: "https://scontent.example/b.jpg" }] } }] } } },
        { node: { media: null, ad: { ad_id: "9", items: [{ code: "DAad789", taken_at: 1_767_000_700, caption: { text: "Ten gadgets you did not know you needed." }, user: { username: "gadget.shop", full_name: "Gadget Shop" } }] } } },
        { node: { suggested_users: { suggestions: [{ user: { username: "someone", full_name: "Some One" } }] } } },
      ],
    },
  },
}

const TIKTOK = {
  statusCode: 0,
  hasMore: true,
  itemList: [
    { id: "7300000000000000001", desc: "Sourdough, day four.", createTime: 1_767_000_000, author: { uniqueId: "breadlab", nickname: "Bread Lab", avatarThumb: "https://p16.example/avatar.jpg" }, video: { cover: "https://p16.example/cover1.jpg", duration: 31 }, stats: { diggCount: 1200, playCount: 45_000 } },
    { id: "7300000000000000002", desc: "", createTime: "1767000300", author: { uniqueId: "noor", nickname: "Noor" }, video: { originCover: "https://p16.example/cover2.jpg" }, statsV2: { diggCount: "88" } },
    { id: "7300000000000000003", desc: "New phone, who dis", createTime: 1_767_000_400, isAd: true, author: { uniqueId: "phoneco", nickname: "PhoneCo" }, video: { cover: "https://p16.example/cover3.jpg" } },
  ],
  // The people a page suggests have ids and names, and are no posts.
  userList: [{ id: "1", uniqueId: "a", nickname: "A" }, { id: "2", uniqueId: "b", nickname: "B" }, { id: "3", uniqueId: "c", nickname: "C" }],
}

const YOUTUBE = {
  contents: {
    twoColumnBrowseResultsRenderer: {
      tabs: [
        {
          tabRenderer: {
            content: {
              richGridRenderer: {
                contents: [
                  {
                    richItemRenderer: {
                      content: {
                        videoRenderer: {
                          videoId: "dQw4w9WgXcQ",
                          title: { runs: [{ text: "How a jet engine " }, { text: "really works" }] },
                          thumbnail: { thumbnails: [{ url: "https://i.ytimg.example/vi/a/default.jpg" }, { url: "https://i.ytimg.example/vi/a/hq720.jpg" }] },
                          ownerText: { runs: [{ text: "Plane Talk", navigationEndpoint: { browseEndpoint: { canonicalBaseUrl: "/@planetalk" } } }] },
                          descriptionSnippet: { runs: [{ text: "From intake to exhaust." }] },
                          viewCountText: { simpleText: "1.2M views" },
                          publishedTimeText: { simpleText: "3 days ago" },
                          lengthText: { simpleText: "14:02" },
                          navigationEndpoint: { watchEndpoint: { videoId: "dQw4w9WgXcQ" } },
                        },
                      },
                    },
                  },
                  {
                    richItemRenderer: {
                      content: {
                        lockupViewModel: {
                          contentId: "abcDEF12345",
                          contentType: "LOCKUP_CONTENT_TYPE_VIDEO",
                          contentImage: { thumbnailViewModel: { image: { sources: [{ url: "https://i.ytimg.example/vi/b/mq.jpg" }, { url: "https://i.ytimg.example/vi/b/hq.jpg" }] } } },
                          metadata: {
                            lockupMetadataViewModel: {
                              title: { content: "The longest bridge ever built" },
                              image: { decoratedAvatarViewModel: { rendererContext: { commandContext: { onTap: { innertubeCommand: { browseEndpoint: { browseId: "UC1", canonicalBaseUrl: "/@bigbuilds" } } } } } } },
                              metadata: { contentMetadataViewModel: { metadataRows: [{ metadataParts: [{ text: { content: "Big Builds" } }] }, { metadataParts: [{ text: { content: "880K" }, accessibilityLabel: "880 thousand views" }, { text: { content: "2w ago" }, accessibilityLabel: "2 weeks ago" }] }] } },
                            },
                          },
                        },
                      },
                    },
                  },
                  { richItemRenderer: { content: { adSlotRenderer: { fulfillmentContent: { fulfilledLayout: { inFeedAdLayoutRenderer: { renderingContent: { videoRenderer: { videoId: "adADadAD001", title: { simpleText: "Buy this mattress" }, thumbnail: { thumbnails: [{ url: "https://i.ytimg.example/vi/c/hq.jpg" }] } } } } } } } } } },
                  { richItemRenderer: { content: { lockupViewModel: { contentId: "PL123", contentType: "LOCKUP_CONTENT_TYPE_PLAYLIST", metadata: { lockupMetadataViewModel: { title: { content: "A playlist" } } } } } } },
                ],
              },
            },
          },
        },
      ],
    },
  },
}

const LINKEDIN = {
  data: {},
  included: [
    {
      $type: "com.linkedin.voyager.dash.feed.Update",
      entityUrn: "urn:li:fsd_update:(urn:li:activity:7300000000000000000,MAIN_FEED,EMPTY,DEFAULT,false)",
      metadata: { backendUrn: "urn:li:activity:7300000000000000000" },
      actor: { name: { text: "Priya Shah" }, description: { text: "Staff engineer at Lumen" }, subDescription: { text: "2h" }, navigationContext: { actionTarget: "https://www.linkedin.com/in/priya-shah?miniProfileUrn=x" } },
      commentary: { text: { text: "We cut our build from 40 minutes to 6. Here is what worked." } },
      socialContent: { shareUrl: "https://www.linkedin.com/posts/priya-shah_builds-activity-7300000000000000000-abcd" },
    },
    {
      $type: "com.linkedin.voyager.dash.feed.Update",
      entityUrn: "urn:li:fsd_update:(urn:li:activity:7300000000000000001,MAIN_FEED,EMPTY,DEFAULT,false)",
      actor: { name: { text: "Lumen" }, description: { text: "12,000 followers" }, subDescription: { text: "Promoted" }, navigationContext: { actionTarget: "https://www.linkedin.com/company/lumen/" } },
      commentary: { text: { text: "Hiring: build engineers." } },
    },
    { $type: "com.linkedin.voyager.dash.identity.profile.Profile", entityUrn: "urn:li:fsd_profile:1", firstName: "Priya" },
  ],
}

describe("readers for sites whose JSON carries no links", () => {
  it("knows which sites have one", () => {
    expect(["https://www.instagram.com/", "https://www.tiktok.com/following", "https://m.youtube.com/", "https://www.linkedin.com/feed/"].map(has_shape)).toEqual([true, true, true, true])
    expect(["https://news.example/", "https://notinstagram.com/", "not an address"].map(has_shape)).toEqual([false, false, false])
    expect(shaped_records({ items: [] }, "https://news.example/")).toBeNull()
  })

  it("reads Instagram posts, makes each link from its code and marks what was paid for", () => {
    const records = shaped_records(INSTAGRAM, "https://www.instagram.com/") ?? []
    expect(records.map((record) => record.url)).toEqual(["https://www.instagram.com/p/DAbc123/", "https://www.instagram.com/p/DAvid456/", "https://www.instagram.com/p/DAad789/"])
    expect(records[0]).toEqual({
      native_id: "DAbc123",
      url: "https://www.instagram.com/p/DAbc123/",
      text: "First light on the ridge.",
      author_name: "Maya Kim",
      author_handle: "maya.kim",
      published_at: new Date(1_767_000_000_000).toISOString(),
      image_url: "https://scontent.example/a_1080.jpg",
      media_kind: "image",
      "extra.avatar_url": "https://scontent.example/maya.jpg",
      "extra.likes": "412",
    })
    // A post with no caption still has words, and a carousel gives its first picture.
    expect(records[1]).toMatchObject({ text: "A video by ben.runs", media_kind: "video", image_url: "https://scontent.example/b.jpg" })
    expect(records.map((record) => record["extra.sponsored"])).toEqual([undefined, undefined, "Sponsored"])
  })

  it("reads TikTok videos with their makers and numbers, and no list of people", () => {
    const records = shaped_records(TIKTOK, "https://www.tiktok.com/following") ?? []
    expect(records.map((record) => record.url)).toEqual([
      "https://www.tiktok.com/@breadlab/video/7300000000000000001",
      "https://www.tiktok.com/@noor/video/7300000000000000002",
      "https://www.tiktok.com/@phoneco/video/7300000000000000003",
    ])
    expect(records[0]).toMatchObject({ text: "Sourdough, day four.", author_name: "Bread Lab", author_handle: "breadlab", image_url: "https://p16.example/cover1.jpg", "extra.likes": "1200", "extra.plays": "45000", published_at: new Date(1_767_000_000_000).toISOString() })
    expect(records[1]).toMatchObject({ text: "A video by Noor", image_url: "https://p16.example/cover2.jpg", "extra.likes": "88", published_at: new Date(1_767_000_300_000).toISOString() })
    expect(records[2]["extra.sponsored"]).toBe("Sponsored")
  })

  it("reads YouTube's home in its older and newer forms, a paid video marked and a playlist left out", () => {
    const records = shaped_records(YOUTUBE, "https://www.youtube.com/") ?? []
    expect(records.map((record) => [record.url, record.title, record["extra.sponsored"]])).toEqual([
      ["https://www.youtube.com/watch?v=dQw4w9WgXcQ", "How a jet engine really works", undefined],
      ["https://www.youtube.com/watch?v=abcDEF12345", "The longest bridge ever built", undefined],
      ["https://www.youtube.com/watch?v=adADadAD001", "Buy this mattress", "Sponsored"],
    ])
    expect(records[0]).toMatchObject({ author_name: "Plane Talk", author_handle: "planetalk", text: "From intake to exhaust.", image_url: "https://i.ytimg.example/vi/a/hq720.jpg", "extra.views": "1.2M views", "extra.posted": "3 days ago", "extra.length": "14:02" })
    expect(records[1]).toMatchObject({ author_name: "Big Builds", author_handle: "bigbuilds", image_url: "https://i.ytimg.example/vi/b/hq.jpg", "extra.views": "880 thousand views", "extra.posted": "2 weeks ago" })
    // On a channel's own page each video has numbers and times only: none of them is taken for a name.
    const own = { lockupViewModel: { contentId: "own00000001", contentType: "LOCKUP_CONTENT_TYPE_VIDEO", metadata: { lockupMetadataViewModel: { title: { content: "Coming up" }, metadata: { contentMetadataViewModel: { metadataRows: [{ metadataParts: [{ text: { content: "137K" }, accessibilityLabel: "137 thousand views" }, { text: { content: "22h ago" }, accessibilityLabel: "22 hours ago" }] }] } } } } } }
    expect(shaped_records(own, "https://www.youtube.com/@a/videos")).toEqual([{ native_id: "own00000001", url: "https://www.youtube.com/watch?v=own00000001", title: "Coming up", media_kind: "video", "extra.views": "137 thousand views", "extra.posted": "22 hours ago" }])
  })

  it("reads LinkedIn updates with who wrote them, and says which is promoted", () => {
    const records = shaped_records(LINKEDIN, "https://www.linkedin.com/feed/") ?? []
    expect(records).toEqual([
      {
        native_id: "urn:li:activity:7300000000000000000",
        url: "https://www.linkedin.com/posts/priya-shah_builds-activity-7300000000000000000-abcd",
        text: "We cut our build from 40 minutes to 6. Here is what worked.",
        author_name: "Priya Shah",
        author_handle: "priya-shah",
        "extra.headline": "Staff engineer at Lumen",
      },
      {
        native_id: "urn:li:activity:7300000000000000001",
        url: "https://www.linkedin.com/feed/update/urn:li:activity:7300000000000000001/",
        text: "Hiring: build engineers.",
        author_name: "Lumen",
        author_handle: "lumen",
        "extra.headline": "12,000 followers",
        "extra.sponsored": "Sponsored",
      },
    ])
  })

  it("gives each post once however often the JSON repeats it, and nothing for JSON with no posts", () => {
    const twice = { first: TIKTOK.itemList, again: { items: TIKTOK.itemList } }
    expect(shaped_records(twice, "https://www.tiktok.com/")).toHaveLength(3)
    expect(shaped_records({ ok: true, list: [1, 2, 3], text: "x" }, "https://www.tiktok.com/")).toEqual([])
    // On such a site nothing is guessed: a list that only looks like items is not taken for posts.
    const looks_like_items = { results: [1, 2, 3].map((number) => ({ id: String(number), title: `Suggested ${number}`, url: `https://www.tiktok.com/tag/${number}` })) }
    expect(json_records(looks_like_items, "https://www.tiktok.com/")).toEqual([])
    expect(json_records(looks_like_items, "https://news.example/")).toHaveLength(3)
    expect(json_records(TIKTOK, "https://www.tiktok.com/")).toHaveLength(3)
  })
})

describe("the JSON a page fetched", () => {
  it("is known by what it says it is, or by where it was asked when a site sends it as script or text", () => {
    expect(carries_json("application/json", "https://a.example/x")).toBe(true)
    expect(carries_json("application/vnd.linkedin.normalized+json+2.1", "https://www.linkedin.com/voyager/api/graphql")).toBe(true)
    expect(carries_json("text/javascript", "https://www.instagram.com/graphql/query")).toBe(true)
    expect(carries_json("text/plain", "https://www.tiktok.com/api/recommend/item_list/")).toBe(true)
    expect(carries_json("text/javascript", "https://a.example/app.js")).toBe(false)
    expect(carries_json("image/png", "https://a.example/api/picture")).toBe(false)
  })

  it("is read whole, a line a value when a site streams several, and past the guard some sites put in front", () => {
    expect(json_values('{"a": 1}')).toEqual([{ a: 1 }])
    expect(json_values('for (;;);{"a": 1}')).toEqual([{ a: 1 }])
    expect(json_values('{"a": 1}\n{"b": 2}\n')).toEqual([{ a: 1 }, { b: 2 }])
    expect(json_values("<html>not json</html>")).toEqual([])
  })
})
