import QtQuick
import "search.js" as Search

// Discover: which pictures it shows, and in which order. Holds no interface.
//
// The places to look (`steps`) are read one after the other, each to its end, as the gallery is scrolled:
//   Wallhaven, in 4K, or at the size of your largest screen when that is larger;
//   Wallhaven again, down to that screen's own size, or to 1440p when the screen is 4K;
//   Alpha Coders, once you have added your own key in the settings.
// Every page is asked for live, so what was posted today is in there.
Item {
    id: d
    required property var app
    readonly property alias results: found

    property string wallhaven: "https://wallhaven.cc/api/v1/search"
    property string alphaCoders: "https://api.alphacoders.com/4.0/search"

    // Label, then the Wallhaven search behind it (the singular finds more). The most liked pictures come first,
    // except where those had little to do with the topic: the most liked "flowers" are portraits.
    readonly property var topics: [
        ["Mountains", "mountains"], ["Space", "space"], ["Cars", "supercars"], ["Night sky", "night sky"],
        ["Anime", 'anime -"anime girls" -women'], ["Forest", "forest"], ["Games", "video games -women"],
        ["City lights", "city lights"], ["Ocean", "ocean"], ["Superheroes", "superhero"], ["Aurora", "aurora"],
        ["Sci-fi", "science fiction -women"], ["Movies", "movies"], ["Abstract", "abstract"],
        ["Animals", "animals", "relevance"], ["Lakes", "lake"], ["Cartoons", "cartoon -anime"], ["Minimal", "minimal"],
        ["Sunset", "sunset"], ["Fantasy", "fantasy art landscape"], ["Snow", "snow"], ["Flowers", "flowers", "relevance"],
        ["Beach", "beach", "relevance"], ["Autumn", "fall", "relevance"], ["Waterfalls", "waterfall", "relevance"],
        ["Black & white", "monochrome"], ["Clouds", "clouds"], ["Classic art", "classic art"], ["Desert", "desert"],
        ["Pixel art", "pixel art"], ["Landscape", "landscape"]]

    property string query: ""              // the topic's search, or what was typed
    property bool custom: false            // it was typed
    property string topic: topics[0][1]    // the last topic, to come back to when a search is cleared
    property string chosen: ""             // the topic being shown; none during a search, even for a topic's word
    property bool loading: false
    property bool failed: false            // Wallhaven could not be reached
    property string trouble: ""            // "unsafe": not searched for; or Alpha Coders: "key" refused, "limit" reached, "offline"
    // nothing more comes by itself: `ending` says why
    readonly property bool ended: !loading && (failed || trouble !== "" || (steps !== null && place === null))

    ListModel { id: found }

    // ---- where to look -----------------------------------------------------------------------------------------

    // 4K first (or the largest screen, when that is larger). From there the list goes on down to the screen's own size,
    // full HD at the least. A screen larger than 1440p gets those too, up to where they would be enlarged by more than
    // half: there are twice as many as in 4K, and a full HD picture would be twice too small for a 4K screen.
    readonly property var sizes: {
        const flat = s => Qt.size(Math.max(s.width, s.height), Math.min(s.width, s.height))     // a screen can stand upright
        const full = flat(app.wanted), s = flat(app.screenSize)
        const down = (side, enough) => Math.max(Math.min(side, enough), Math.round(side / 1.5))
        return [full, Qt.size(Math.max(1920, down(s.width, 2560)), Math.max(1080, down(s.height, 1440)))]
    }
    onSizesChanged: if (query !== "") Qt.callLater(reload)

    property string words: ""              // what is being searched for now...
    property string spare: ""              // ...and what to try when that finds nothing at all
    property var steps: null               // null: not known yet, see survey()
    property int step: 0
    property int page: 0                   // the last page read of this step
    property int before: 0                 // pictures shown when this step began, when it repeats none of them
    property int barren: 0                 // pages in a row with nothing to show
    property int total: 0
    property size least: Qt.size(3840, 2160)     // the smallest size in the list so far
    property var seen: ({})
    property double loadedAt: 0
    readonly property var place: steps !== null && step >= 0 && step < steps.length ? steps[step] : null

    // ---- what to say about it ----------------------------------------------------------------------------------

    // Wallhaven says how many there are, Alpha Coders does not
    readonly property string summary: {
        if (failed) return "No connection"
        if (pause.running) return "One moment…"
        if (found.count === 0) return loading ? "Loading…" : "No pictures"
        const n = Math.max(total, found.count), more = place !== null && place.alpha === true && trouble === ""
        const w = least.width, h = least.height
        return n.toLocaleString(Qt.locale("en_US"), "f", 0) + (more ? "+" : "") + (n === 1 && !more ? " picture, " : " pictures, ")
            + (w === 3840 && h === 2160 ? "4K" : w === 2560 && h === 1440 ? "1440p" : w === 1920 && h === 1080 ? "1080p" : w + " × " + h)
            + " and up"
    }

    // after the last picture, or instead of any; `remedy` is the button beside it, if there is something to do
    readonly property string ending: failed ? "Could not reach Wallhaven."
        : trouble === "unsafe" ? "Some words are left out here, to keep it safe for work."
        : trouble === "key" ? "Alpha Coders did not accept your key."
        : trouble === "limit" ? "Your Alpha Coders key has no searches left for today."
        : trouble === "offline" ? "Alpha Coders did not answer."
        : app.alphaKey === "" ? (found.count > 0 ? "That is all Wallhaven has. " : "") + "Alpha Coders can look too, with a free key."
        : found.count > 0 ? "That is all of them." : "Try other words, or fewer."
    readonly property string remedy: failed || trouble === "offline" ? "Try again" : trouble === "key" ? "Open Settings"
        : trouble === "" && app.alphaKey === "" ? "Add a key" : ""
    function remedied() { if (failed || trouble === "offline") again(); else app.openSettings() }

    // After a failure nothing is asked by itself, or every turn of the wheel would. This goes on where it stopped.
    function again() {
        failed = false; trouble = ""; owed = false
        more()
    }

    // ---- searching ---------------------------------------------------------------------------------------------

    function load(q, isCustom) {
        run++                              // answers still on their way were for the last search
        const old = asking
        asking = []
        for (const xhr of old) xhr.abort()
        pause.stop()
        query = q; custom = isCustom
        if (!isCustom) topic = q
        chosen = isCustom ? "" : q
        words = isCustom ? Search.plain(q) : q
        spare = isCustom ? Search.plainer(words) : ""
        steps = null; step = 0; page = 0; before = 0; barren = 0
        total = 0; seen = ({}); least = sizes[0]
        loading = false; failed = false; trouble = ""; owed = false
        loadedAt = Date.now()
        found.clear()
        more()
    }
    function reload() { load(query === "" ? topic : query, custom) }

    // The next page. Asked for as the end of the list comes near, and by itself while there is nothing new to show. The
    // gallery also asks while it is being built: until Discover has been opened, no question goes out.
    function more() {
        if (query === "" || loading || failed || trouble !== "") return
        if (steps === null) { survey(); return }
        if (place === null) return
        loading = true
        const s = place, next = page + 1
        if (s.alpha) ask(Search.alphaUrl(alphaCoders, app.alphaKey, s, next), (status, r, xhr) => alphaAnswered(s, next, r, xhr))
        else ask(Search.wallhavenUrl(wallhaven, s, next), (status, r, xhr) => answered(s, next, status, r, xhr))
    }

    // What kind of search is this? A name is tagged as one phrase, and its words on their own bring in strangers:
    // "ben 10" also found a western with Ben Foster in it. A description ("foggy mountains") is rarely tagged whole
    // and has to be looked up word by word. And while Wallhaven files 99 % of Naruto under Anime, what it files
    // there under "cat" is mostly not cats, so that comes last. So first: how many are there of each, at any size?
    function survey() {
        if (!custom) {
            const kinds = words.startsWith("anime") ? "110" : "100", order = (topics.find(t => t[1] === query) || [])[2]
            steps = sizes.map(size => ({ words: words, kinds: kinds, size: size, order: order || "favorites" }))
            more()
            return
        }
        if (Search.isUnsafe(words)) { trouble = "unsafe"; steps = []; return }
        loading = true
        const forms = /\s/.test(words) ? ['"' + words + '"', words] : [words]
        const counts = {}
        let left = 2 * forms.length
        for (const form of forms) for (const kinds of ["100", "010"]) {
            ask(Search.wallhavenUrl(wallhaven, { words: form, kinds: kinds }, 1), (status, r, xhr) => {
                if (left <= 0) return      // another one has already failed
                if (!r || !r.meta) { left = 0; missed(status, xhr); return }
                counts[form + kinds] = r.meta.total
                if (--left === 0) plan(forms, counts)
            })
        }
    }
    function plan(forms, counts) {
        const of = form => counts[form + "100"] + counts[form + "010"]
        const form = of(forms[0]) >= 0.6 * of(words) ? forms[0] : words
        const general = counts[form + "100"], anime = counts[form + "010"], isAnime = anime > 2 * general
        const list = []
        if (general + anime > 0) for (const size of sizes) list.push({ words: form, kinds: isAnime ? "110" : "100", size: size })
        // the anime of that name comes last
        if (!isAnime && anime > 0) list.push({ words: form, kinds: "010", size: sizes[1], apart: true })
        steps = list
        step = -1
        advance()
        loading = false
        more()
    }

    // This step has run out: on to the next one.
    function advance() {
        page = 0; barren = 0
        step++
        before = place !== null && place.apart === true ? found.count : 0
        if (place !== null || steps.some(s => s.alpha)) return
        if (found.count === 0 && spare !== "") { words = spare; spare = ""; steps = null; step = 0 }
        else if (app.alphaKey !== "") steps = steps.concat([{ alpha: true, words: spare !== "" ? spare : words, size: sizes[1] }])
    }

    function answered(s, next, status, r, xhr) {
        if (!r || !r.data || !r.meta) { missed(status, xhr); return }
        total = before + (r.meta.total || 0)
        page = next
        // the last page, or nothing in this step but what is shown already
        show(r.data.map(Search.fromWallhaven), next >= (r.meta.last_page || next) || total <= found.count)
    }
    function missed(status, xhr) {
        if (status === 429) { waitFor(xhr); return }      // Wallhaven takes 45 questions a minute
        failed = true
        loading = false
    }

    function alphaAnswered(s, next, r, xhr) {
        const error = (r && r.error) || ""
        if (error === "rate_limit" && r.window !== "day") { waitFor(xhr); return }
        if (!r || (!r.contents && error !== "invalid_page")) {
            trouble = error === "invalid_auth" ? "key" : error === "rate_limit" ? "limit" : "offline"
            loading = false
            return
        }
        const all = r.contents || [], tag = (r.tag && r.tag.name) || ""
        page = next
        // 4K first here too, page by page: asking for each size on its own would use the key up twice as fast
        const good = all.map(c => Search.fromAlpha(c, s, tag)).filter(p => p !== null)
        const large = p => p.wide >= sizes[0].width && p.high >= sizes[0].height
        show(good.filter(large).concat(good.filter(p => !large(p))), all.length < 30)      // a full page is 30
    }

    // One page's pictures: those not in the list yet are added, and LAST says that this step has no other page.
    function show(pictures, last) {
        const fresh = pictures.filter(p => {
            if (p === null || seen[p.file]) return false
            const file = p.wide + "x" + p.high + ", " + p.bytes      // both sites can have the very same one
            if (p.from !== "" && p.bytes > 0 && seen[file]) return false
            return seen[p.file] = seen[file] = true
        })
        if (fresh.length > 0) found.append(fresh)
        if (fresh.some(p => p.wide < least.width || p.high < least.height)) least = place.size
        barren = fresh.length > 0 ? 0 : barren + 1
        // searches with a key are counted, so three pages with nothing to show are enough there
        if (last || (place.alpha && barren >= 3)) advance()
        loading = false
        if (fresh.length === 0) more()
    }

    // ---- asking ------------------------------------------------------------------------------------------------

    property int run: 0                    // which search an answer belongs to
    property var asking: []
    function ask(url, then) {
        const mine = run, xhr = new XMLHttpRequest()
        asking.push(xhr)
        xhr.onreadystatechange = function () {
            if (xhr.readyState !== XMLHttpRequest.DONE || mine !== d.run) return
            d.asking = d.asking.filter(x => x !== xhr)
            let r = null
            try { r = JSON.parse(xhr.responseText) } catch (e) {}
            then(xhr.status, r, xhr)
        }
        xhr.open("GET", url)
        xhr.timeout = 20000      // must be set after open()
        xhr.send()
    }

    // Told to slow down: go on when it says so or, if the gallery is closed by then, once it opens again.
    property bool owed: false
    Timer { id: pause; onTriggered: { d.loading = false; if (d.shown) d.more(); else d.owed = true } }
    function waitFor(xhr) {
        pause.interval = 1000 * Math.max(2, Math.min(60, Number(xhr.getResponseHeader("Retry-After")) || 15))
        pause.restart()
    }

    // Start with a topic the first time the tab is shown. The desktop can run for weeks, so a list from more than
    // an hour ago is asked for again.
    readonly property bool shown: app.tab === 1 && app.open
    onShownChanged: {
        if (!shown) return
        if (query === "" || Date.now() - loadedAt > 3600000) reload()
        else if (failed || owed || trouble === "offline") again()
    }
    readonly property string key: app.alphaKey
    onKeyChanged: if (query !== "") reload()
}
