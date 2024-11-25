// Parsing Logic
const KINDS = {
    z: {
        full: "zoom",
        directions: ["i", "o"]
    },
    r: {
        full: "rotate",
        directions: ["cw", "ccw"]
    },
    p: {
        full: "pan",
        directions: ["u", "d", "l", "r"]
    },
    o: {
        full: "other",
        directions: []
    },
    s: {
        full: "static",
        directions: []
    }
}
const DIRECTIONS = {
    i: "in",
    o: "out",
    cw: "clockwise",
    ccw: "counterclockwise",
    u: "up",
    d: "down",
    l: "left",
    r: "right",
}
function parseWord(word, index, otherOrNoneAlreadyFound=false) {
    let kindStatus = "valid";
    let dirStatus = "valid";
    
    let length = word.length;
    let kind = word.slice(0, 1);
    let direction = word.slice(1, length);
    // this is ugly, sorry
    if (otherOrNoneAlreadyFound) {
        kindStatus = "invalid";
        dirStatus = "invalid";
    }
    else if (kind in KINDS) {
        let dirs = KINDS[kind].directions;
        if (dirs.length) {
            dirStatus = (dirs.indexOf(direction) > -1) ? "valid" : ((direction in DIRECTIONS) ? "invalid" : "unknown");
            if (!direction.length)
                kindStatus = "invalid";
        }
        else {
            if (direction.length)
                dirStatus = "invalid";
            if (index > 0)
                kindStatus = "invalid";
        }
    } else {
        kindStatus = "unknown";
        dirStatus = "unknown";
    }
    rv = {
        kind: kind,
        dir: direction || null,
        kindStatus: kindStatus,
        dirStatus: dirStatus,
        valid: kindStatus == "valid" && dirStatus == "valid"

    }
    if (rv.valid) {
        rv.kindFull = KINDS[kind].full
        rv.dirFull = DIRECTIONS[direction] || null

    }
    return rv
}


// Sorry this is gross and horrible
function parseAndHighlight(value) {
    let out = [];
    let words = value.trim().split(" ").filter(x => x.length);
    let endsWithSpace = value.slice(-1) == " ";
    let spacer = () => {
        let el = document.createElement("span");
        el.classList.add("spacer");
        return el;
    }
    let isOtherOrNone = false;
    for (let i in words) {
        resp = parseWord(words[i], i, isOtherOrNone);
        if (resp.valid && (resp.kindFull == "static" || resp.kindFull == "other") && i == 0)
            isOtherOrNone = true;

        let kindElement = document.createElement("span");
        kindElement.innerText = resp.kind;
        kindElement.classList.add(resp.kindStatus, "kind");
        out.push(kindElement);

        let dirElement = document.createElement("span");
        dirElement.innerText = resp.dir;
        dirElement.classList.add(resp.dirStatus, "direction");
        out.push(dirElement);

        if (i < words.length - 1 || endsWithSpace)
            out.push(spacer())
    }
    textbox.innerText = "";
    for (let part of out) {
        textbox.appendChild(part);
    }

}
const HELP_KEY = "Shift";
let CURRENT_ID = null;
let NEXT_ID = null;
let ALL_DONE = false;
let TEXTBOX_VALUE = "zi rcw"
let videos = Array.from(document.getElementsByTagName("video"));
// Textbox Input
document.addEventListener("keydown", (e) => {
    if (e.ctrlKey || e.metaKey || ALL_DONE) 
        return;
    switch (e.key) {
        case HELP_KEY:
            help.classList.remove("hidden");
            e.preventDefault();
            break;
        case "Enter":
            // Send the value to the server (we don't care about its response right now -- clear the textbox asap)
            let validationResult = validate(TEXTBOX_VALUE);
            if (validationResult.errored) {
                terminal.classList.add("shake")
            } else {
                // submit is async, so we're just gonna send it off and not care about the promise's return value.
                // 
                submit(validationResult.tags)
                TEXTBOX_VALUE = "";
            }
            break;
        case "Backspace":
            TEXTBOX_VALUE = TEXTBOX_VALUE.slice(0, TEXTBOX_VALUE.length - 1);
            break;
        case " ":
            if (TEXTBOX_VALUE.slice(-1) != " ")
                TEXTBOX_VALUE = TEXTBOX_VALUE + " ";
            break;
        default:
            let char = e.key.toLowerCase();
            if (e.key.length == 1 && "a" <= char && char <= "z")
                TEXTBOX_VALUE = TEXTBOX_VALUE + char;
    }
    parseAndHighlight(TEXTBOX_VALUE);
});
document.addEventListener("keyup", (e) => {
    switch (e.key) {
        case HELP_KEY:
            help.classList.add("hidden");
            e.preventDefault();
            break;
    }
});
// Make sure the shake animation can be readded
terminal.addEventListener("animationend", () => terminal.classList.remove("shake"));

function validate(value) {
    let words = value.trim().split(" ").filter(x => x.length);
    let foundOtherOrNone = false;
    let errored = words.length === 0;
    let tags = [];
    for (let i in words) {
        resp = parseWord(words[i], i, foundOtherOrNone);
        if (!resp.valid)
            return {errored: true}
        if (resp.kindFull == "static" || resp.kindFull == "other")
            foundOtherOrNone = true;
        tags.push({
            kind: resp.kindFull,
            direction: resp.dirFull
        })
    }
    return {
        errored: errored,
        tags
    }
}

async function submit(tags) {
    // send this off first because getNext will mutate CURRENT_ID
    let resp = fetch(`/tag/${CURRENT_ID}`, {
        headers: {
            'Accept': 'application/json',
            'Content-Type': 'application/json'
        },
        body: JSON.stringify({tag: tags}),
        method: "post"
    })
    // then try to fetch the next video
    let next = getNext();
    // wait for both to be done
    await resp;
    await next;
}


async function getNext() {
    // if we've reached the end of the queue, time to stop
    if (NEXT_ID === null) {
        ALL_DONE = true;
        TEXTBOX_VALUE = "all done";
        parseAndHighlight(TEXTBOX_VALUE);
        return;
    }
    // go grab the next one
    let resp = await fetch("/next");
    let json = await resp.json();
    CURRENT_ID = NEXT_ID;
    NEXT_ID = json.video_id;
    // Flip the videos
    videos[1].classList.remove("hidden");
    videos[0].classList.add("hidden");
    // Play the animation on the newly-visible video
    videos[1].classList.add("probably-loading");
    videos[0].classList.remove("probably-loading");
    // Seek the newly-visible video to the beginning
    videos[1].currentTime = 0.0;
    // Set the newly-hidden video to load the next URL
    videos[0].src = `video/${NEXT_ID}`;
    // switch the order
    videos = [videos[1], videos[0]];
}
videos.map(x => x.addEventListener("animationend", () => x.classList.remove("probably-loading")));

(async function init() {
    // set up the highlighting
    parseAndHighlight(TEXTBOX_VALUE);
    // fetch a video to put on the back
    let resp = await fetch("/next");
    let json = await resp.json();
    NEXT_ID = json.video_id;
    videos[1].src = `video/${NEXT_ID}`;
    // Okay, now let's flip the buffer
    await getNext();

})();

