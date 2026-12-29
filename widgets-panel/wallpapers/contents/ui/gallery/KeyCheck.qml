import QtQuick

// Asks Alpha Coders whether a key works and how many searches it has left today; `answer` says it in one sentence.
// For the settings of both desktops. Holds no interface.
Item {
    id: check
    property string key: ""
    property string answer: ""
    property bool busy: false
    property bool refused: false
    property string alphaCoders: "https://api.alphacoders.com/4.0/query-count"
    readonly property string home: "https://api.alphacoders.com/api/instructions#access"      // where to get one

    onKeyChanged: { run++; busy = false; refused = false; answer = "" }

    property int run: 0
    function ask() {
        const mine = ++run, xhr = new XMLHttpRequest()
        busy = true; refused = false; answer = "Asking Alpha Coders…"
        xhr.onreadystatechange = function () {
            if (xhr.readyState !== XMLHttpRequest.DONE || mine !== check.run) return
            check.busy = false
            let r = null
            try { r = JSON.parse(xhr.responseText) } catch (e) {}
            const error = (r && r.error) || "", left = r ? r.day_remaining : undefined
            check.refused = error === "invalid_auth"
            check.answer = check.refused ? "Alpha Coders does not know this key."
                : error === "rate_limit" ? "It works, but has no searches left " + (r.window === "day" ? "for today." : "for this minute.")
                : !r || error !== "" ? "Alpha Coders did not answer. Try again in a moment."
                : "It works" + (left !== undefined ? ": " + left + " of " + r.day_limit + " searches left today." : ".")
        }
        xhr.open("GET", alphaCoders + "?auth=" + encodeURIComponent(key.trim()))
        xhr.timeout = 20000      // must be set after open()
        xhr.send()
    }
}
