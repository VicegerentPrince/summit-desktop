.pragma library
// What Discover asks Wallhaven and Alpha Coders, and how it reads what they answer.

// ---- safe for work, always ----------------------------------------------------------------------------------

// Wallhaven is asked for pictures rated safe for work only, but people set that rating by hand, so a picture with one
// of these tags is left out as well. Only words that leave little doubt are on the list, because every other one costs
// good pictures: "tight clothing" took The Incredibles along, "bunny girl" the heroine of Arknights, "anthro" Sonic and
// "lying" sleeping cats. (`wall fetch` and the Windows app's wall.py have the same list; windows/tests/test_wall.py
// compares them.)
var unwanted = ["ecchi", "hentai", "erotic", "suggestive", "nude", "topless", "lingerie", "underwear", "panties", "bra",
    "bikini", "swimwear", "swimsuit", "cleavage", "boobs", "breasts", "underboob", "sideboob", "ass", "upskirt", "thighs",
    "bunny suit", "see-through clothing", "skimpy clothes", "bent over", "spread legs", "foot sole", "toes",
    "foot fetishism", "loli", "bondage", "gore"]
var clean = unwanted.map(function (w) { return /^\w+$/.test(w) ? "-" + w : '-"' + w + '"' }).join(" ")

// A typed search with one of these words is not made, on either site.
var blocked = new RegExp("\\b(" + ["ecchi", "hentai", "erotic", "suggestive", "seductive", "sensual", "sex", "sexy", "nsfw",
    "porn", "nude", "nudity", "naked", "topless", "lingerie", "underwear", "panties", "thong", "bikini", "swimsuit",
    "swimwear", "see-through", "cleavage", "busty", "boob", "breast", "underboob", "sideboob", "ass", "upskirt", "loli",
    "bondage", "gore"].join("|") + ")s?\\b", "i")
// SpongeBob lives in Bikini Bottom, and Kick-Ass is a film
var names = /\b(bikini bottom|kick[\s-]?ass)\b/gi
function isUnsafe(text) { return blocked.test(text.replace(names, " ")) }

// Alpha Coders gives apps family-friendly pictures only, and all that it has today may pass. This is for the day it
// turns bad: words that give that away by themselves. So none for clothes or bodies, and none that a harmless name has
// in it: "naked" would take Metal Gear's Naked Snake along, and The "Hentai" Prince and the Stony Cat is an anime.
var alarming = /\b(hentai(?! (prince|ouji)\b)|porn|nsfw|nudes?|nudity|topless|erotic|upskirt|lolis?|bondage)\b/

// ---- the words of a search ----------------------------------------------------------------------------------

function tidy(text) { return text.replace(/\s+/g, " ").trim() }

// Every word has to match a picture's tags, and nobody tags "wallpaper" or "4k": "ben 10 wallpaper 4k" found
// nothing. Wallhaven's own search signs go as well: an open quote, or id:123, would switch the safety words off.
function plain(text) {
    var t = tidy(text.replace(/["+:@()*~<>|\\]/g, " ").replace(/(^|\s)-+(?=\s|$)/g, " "))
    var kept = t.replace(/\b(wall\s?papers?|(ultra|full)\s?hd|[uqf]?hd|hdr|[458]k|\d{3,4}\s?[x×]\s?\d{3,4}|(720|1080|1440|2160)p)\b/gi, " ")
    return tidy(kept) || t
}

// For when that finds nothing: without the small talk ("naruto pictures for my pc"), and "ben10" as "ben 10".
// Empty when it comes to the same.
function plainer(text) {
    var t = tidy(text.replace(/\b(for|my|the|an?|and|of|in|on|with|pc|mac|laptop|desktop|computer|screen|monitor|backgrounds?|pictures?|photos?|images?|pics?|hq|high|quality|resolution|best|cool|free|download)\b/gi, " ")
        .replace(/([a-z]{2,})(\d+)\b/gi, "$1 $2"))
    return t === text ? "" : t
}

// ---- Wallhaven ------------------------------------------------------------------------------------------------

// STEP: words, kinds (Wallhaven's categories: "100" General, "010" Anime, "110" both), size (none: any size and
// shape) and order (the best matches first, unless it says otherwise). "landscape" is any shape wider than tall:
// a screen crops the edges of a 3:2 photo, and leaving those out had cost four pictures in ten.
function wallhavenUrl(base, step, page) {
    var out = /\bkick[\s-]?ass\b/i.test(step.words) ? clean.replace(" -ass ", " ") : clean       // the film again
    return base + "?q=" + encodeURIComponent(step.words + " " + out) + "&categories=" + step.kinds + "&purity=100"
        + (step.size ? "&ratios=landscape&atleast=" + step.size.width + "x" + step.size.height : "")
        + "&sorting=" + (step.order || "relevance") + "&order=desc&page=" + page
}

// A picture as the gallery knows it. file: its name in the library; ask: what `wall add` needs to fetch it. Both end
// up in a command, so an id can only be letters and digits.
function fromWallhaven(w) {
    if (!/^[A-Za-z0-9]+$/.test(w.id)) return null
    return { file: "wallhaven-" + w.id, ask: w.id, from: "", thumb: w.thumbs.large, spare: "", full: w.path,
             wide: w.dimension_x, high: w.dimension_y, bytes: w.file_size || 0, colour: (w.colors && w.colors[0]) || "" }
}

// ---- Alpha Coders ---------------------------------------------------------------------------------------------

// Alpha Coders knows no "-": of "cartoon -anime" it is asked for the cartoons, and fromAlpha() drops the anime.
var minus = /(^|\s)-("[^"]*"|\S+)/g
function wanted(words) { return tidy(words.replace(minus, " ").replace(/"/g, " ")) }
function notWanted(words) { return (words.match(minus) || []).map(function (w) { return spaced(w) }) }

function alphaUrl(base, key, step, page) {
    return base + "?auth=" + encodeURIComponent(key) + "&content_type=wallpaper&sort=highest_rated"
        + "&term=" + encodeURIComponent(wanted(step.words).slice(0, 128))
        + "&width=" + step.size.width + "&height=" + step.size.height + "&operator=min&min_ratio=1.25&max_ratio="
        + Math.max(2.4, step.size.width / step.size.height).toFixed(2) + "&page=" + page
}

// The words of TEXT, lower case, one space around each
function spaced(text) { return " " + tidy(text.toLowerCase().replace(/[\s\-_:;,.!?'"()|&\/]+/g, " ")) + " " }

// Null for a picture that is unsafe, too small, tall, or not what was asked for. Alpha Coders looks for a tag of that
// name first (TAG, "" when it has none) and searches descriptions otherwise. Its word is not taken for either: a
// picture has to carry that tag, or every word that was asked for.
function fromAlpha(c, step, tag) {
    var m = /^https:\/\/images\d*\.alphacoders\.com\/\d+\/(\d+)\.(jpg|jpeg|png|webp)$/.exec(c.src || "")
    var tags = (c.tags || []).map(function (t) { return t.name || "" })
    var about = [c.name, c.alt_text].concat(tags).join(" | "), all = spaced(about)
    if (!m || c.width < step.size.width || c.height < step.size.height || c.width < 1.25 * c.height) return null
    if (alarming.test(all)) return null
    if (notWanted(step.words).some(function (w) { return all.indexOf(w) >= 0 })) return null
    if (!(tag !== "" && tags.some(function (t) { return t.toLowerCase() === tag.toLowerCase() }))
        && !spaced(wanted(step.words)).trim().split(" ").every(function (w) { return all.indexOf(" " + w) >= 0 })) return null
    // its previews keep the picture's format, and a PNG one is six times as heavy: there the small WebP has to do
    var jpeg = m[2] === "jpg" || m[2] === "jpeg"
    return { file: "alphacoders-" + m[1], ask: c.src, from: "Alpha Coders", thumb: (jpeg ? c.thumb_800 : c.thumb) || "",
             spare: c.thumb_350 || "", full: c.thumb_1920 || c.src, wide: c.width, high: c.height, bytes: c.file_size || 0,
             colour: "" }
}
