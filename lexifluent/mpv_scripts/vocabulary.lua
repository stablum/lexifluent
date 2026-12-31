-- Render selectable subtitle words inside mpv; e.g. click a Dutch word to save it.
local mp = require 'mp'
local utils = require 'mp.utils'
local overlay = mp.create_osd_overlay('ass-events')
local measure = mp.create_osd_overlay('ass-events')
measure.hidden, measure.compute_bounds = true, true
local config, tracks, requests, marks, links, metrics = nil, {}, {}, {}, {}, {}
local enabled, pending_render = true, false
local boxes, hovered, serial = {}, nil, 0
local rows, screen = {}, 0
local selected_tints, tint_idx = {}, 0
local feedback_seconds = 6
local saved_tint, note_tint = '8FE79A', 'D4CBC5'
local routes = {
    {prefix = '', sid = 'sid', visible = 'sub-visibility', wanted = true},
    {prefix = 'secondary-', sid = 'secondary-sid', visible = 'secondary-sub-visibility', wanted = true},
}
local render, schedule, update_hover

-- Debian 12's mpv 0.35 exposes only string properties to other scripts.
local function publish(key, value)
    local path = 'user-data/lexifluent/' .. key
    if not mp.set_property_native(path, value) and utils.shared_script_property_set then
        utils.shared_script_property_set(path, utils.format_json(value))
    end
end

-- Keep text literal, including braces; e.g. subtitle text cannot inject ASS commands.
local function escape(text)
    -- Older mpv lacks escape-ass. Separate literal backslashes from ASS codes such as \N.
    return (text:gsub('\\', '\\\226\128\139'):gsub('{', '\\{'):gsub('\n', '\\N'))
end
for _, cmd in ipairs(mp.get_property_native('command-list', {})) do
    if cmd.name == 'escape-ass' then
        escape = function(text) return (mp.command_native({'escape-ass', text})) end
        break
    end
end

-- Normalize only presentation whitespace; e.g. ASS replaces source line breaks with spaces.
local function plain(text)
    return (text or ''):gsub('%s+', ' '):gsub('^ ', ''):gsub(' $', '')
end

-- Compare external track paths on Windows; e.g. the generated secondary ASS path.
local function path_key(path)
    return (path or ''):gsub('\\', '/'):lower()
end

-- Convert RGB into ASS BGR; e.g. retain the user's cyan and yellow subtitles.
local function color(css)
    local hex = (css or '#FFFFFF'):gsub('#', '')
    return hex:sub(5,6) .. hex:sub(3,4) .. hex:sub(1,2)
end

local palette = {saved_tint, color('#FF8DC9'), color('#9FB3FF'), color('#FFA66F'),
                 color('#72E2CB'), color('#E2A6FF')}

-- Give every displayed occurrence a stable local key; e.g. revisiting a cue restores green text.
local function mark_key(track, cue, token)
    return track .. ':' .. cue .. ':' .. token
end

-- Reuse the same ASS geometry for drawing and measuring; e.g. no guessed character widths.
local function event(box, tint, underline)
    return string.format('{\\an7\\q2\\fn%s\\fs%.3f\\bord1.6\\shad0\\pos(%.3f,%.3f)\\1c&H%s&\\1a&H%s&\\u%d}%s',
        box.font, box.size, box.x, box.y, tint or box.tint, box.alpha or '00',
        underline and 1 or 0, escape(box.display))
end

-- Expose each match on a shared reference word; e.g. two clicks both map to "am".
local function shared_underline(box)
    local bands = {}
    local n = #box.tints
    -- Measured bounds can include bitmap padding, so keep the stripe close to the visible glyphs.
    local left = box.x0 + 3
    local width = math.min(box.x1 - box.x0 - 5, box.size * 0.55 * n)
    local height = math.max(2, math.floor(box.size * 0.12 + 0.5))
    for idx, tint in ipairs(box.tints) do
        local x = math.floor(width * (idx - 1) / n)
        local edge = math.floor(width * idx / n)
        bands[#bands + 1] = string.format(
            '{\\an7\\pos(%.3f,%.3f)\\p1\\bord0.7\\shad0\\1c&H%s&}m 0 0 l %d 0 %d %d 0 %d',
            left + x, box.y1 - height, tint, edge - x, edge - x, height, height)
    end
    return table.concat(bands, '\n')
end

-- Cache expensive renderer measurements until size/font changes; e.g. no per-frame measuring.
local function dimensions(text, size, font, w, h)
    local key = text .. '\0' .. size .. '\0' .. font .. '\0' .. w .. ':' .. h
    if not metrics[key] then
        measure.res_x, measure.res_y = w, h
        measure.data = event({display = text, x = 20, y = 20, size = size, font = font, tint = 'FFFFFF'})
        local b = measure:update()
        if not b or not b.x0 or not b.x1 then return nil end
        metrics[key] = {width = b.x1 - b.x0, dx = b.x0 - 20,
                       dy = b.y0 - 20, height = b.y1 - b.y0}
    end
    return metrics[key]
end

-- Follow mpv's selected track rather than assuming GUI focus; e.g. cycle subtitle tracks.
local function selected_track(route)
    local sid = mp.get_property_number(route.sid, -1)
    for _, track in ipairs(mp.get_property_native('track-list', {})) do
        if track.type == 'sub' and track.id == sid then
            local filename = path_key(track['external-filename'])
            for idx, known in ipairs(tracks) do
                if filename == path_key(known.path) then return idx, known end
            end
        end
    end
end

-- Let mpv own subtitle timing and delay; e.g. find the source cue it is displaying now.
local function current_cue(route, track)
    local text = plain(mp.get_property(route.prefix .. 'sub-text', ''))
    if text == '' then return nil end
    local start = mp.get_property_number(route.prefix .. 'sub-start/full', nil)
        or mp.get_property_number(route.prefix .. 'sub-start', nil)
    local finish = mp.get_property_number(route.prefix .. 'sub-end/full', nil)
    local matched_text, distance = nil, math.huge
    local timed, ambiguous = nil, false
    for idx, cue in ipairs(track.cues) do
        local delta = math.abs(cue.start - (start or 0))
        if delta < distance and plain(cue.text) == text then
            matched_text, distance = idx, delta
        end
        -- The generated ASS track truncates timings to centiseconds. Its text
        -- can still contain SRT markup that Python removed from the tokens.
        if start and delta < 0.010 and (not finish or math.abs(cue['end'] - finish) < 0.010) then
            ambiguous = timed ~= nil
            timed = idx
        end
    end
    if matched_text or ambiguous then return matched_text end
    return timed
end

-- Hide only a track we can render; e.g. unsupported embedded ASS remains native.
local function takeover(route, active)
    if active and not route.owned then
        route.wanted = mp.get_property_bool(route.visible, true)
        route.owned = true
        mp.set_property_bool(route.visible, false)
    elseif not active and route.owned then
        route.owned = false
        mp.set_property_bool(route.visible, route.wanted)
    end
    local binding = route.prefix .. 'vocab-visible'
    if active then
        mp.add_forced_key_binding(route.prefix == '' and 'v' or 'Alt+v', binding, function()
            route.wanted = not route.wanted
            schedule()
        end)
    else
        mp.remove_key_binding(binding)
    end
end

-- Lay out one cue in centered lines using measured words; e.g. preserve explicit SRT breaks.
local function layout(track_idx, cue_idx, w, h)
    local track, cue = tracks[track_idx], tracks[track_idx].cues[cue_idx]
    local style = track.style
    local position = style.res_y == 720 and mp.get_property_number('sub-pos', style.position) or style.position
    local alpha = #style.color == 9 and string.format('%02X', 255 - tonumber(style.color:sub(8,9), 16)) or '00'
    local font_size = style.res_y == 720 and mp.get_property_number('sub-font-size', style.font_size) or style.font_size
    local size = font_size * h / style.res_y * mp.get_property_number('sub-scale', 1)
    local font = style.res_y == 1080 and 'Segoe UI' or mp.get_property('sub-font', 'sans-serif')
    local gap, line_height, max_width = size * 0.26, size * 1.4, w * 0.90
    local lines, line = {}, {width = 0, words = {}}
    for idx, token in ipairs(cue.tokens) do
        local d = dimensions(token.display, size, font, w, h)
        if not d then return nil end
        local hard_break = token.line and #line.words > 0 and token.line ~= line.line
        if #line.words > 0 and (hard_break or line.width + gap + d.width > max_width) then
            lines[#lines + 1] = line
            line = {width = 0, words = {}}
        end
        local offset = #line.words > 0 and gap or 0
        line.words[#line.words + 1] = {idx = idx, token = token, d = d, x = line.width + offset}
        line.width, line.line = line.width + offset + d.width, token.line
    end
    if #line.words > 0 then lines[#lines + 1] = line end
    local margin = h * 0.045
    local y = h * position / 100
    if position >= 67 then y = y - margin - #lines * line_height
    elseif position > 33 then y = y - #lines * line_height / 2 end
    y = math.max(margin, math.min(y, h - margin - #lines * line_height))
    local result = {}
    for _, row in ipairs(lines) do
        local left = (w - row.width) / 2
        for _, word in ipairs(row.words) do
            local x, d = left + word.x, word.d
            result[#result + 1] = {track = track_idx, cue = cue_idx, token = word.idx,
                x = x - d.dx, y = y, size = size, font = font, tint = color(style.color),
                display = word.token.display, word = word.token.word, alpha = alpha, clickable = word.token.word ~= '',
                x0 = x - 2, x1 = x + d.width + 2,
                y0 = y + d.dy - 3, y1 = y + d.dy + d.height + 4}
        end
        y = y + line_height
    end
    return result
end

-- Give each update its own reading time; e.g. a lookup finishes after the next cue starts.
local function show_feedback(row, text, result)
    row.text = text
    row.meaning = result and plain(result.meaning) or ''
    row.note = result and plain(result.note) or ''
    row.expires = mp.get_time() + feedback_seconds
    schedule()
    mp.add_timeout(feedback_seconds, schedule)
end

-- Keep a color in use while its translation can still be read; e.g. across a subtitle gap.
local function showing(row, now)
    return row.screen == screen or now < row.expires
end

-- Advance the palette past colors already on screen; e.g. a previous cue's gloss may still be visible.
local function next_tint()
    local used, now = {}, mp.get_time()
    for _, row in ipairs(rows) do
        if showing(row, now) then used[row.tint] = true end
    end
    for _, box in ipairs(boxes) do
        used[box.draw_tint] = true
        for _, tint in ipairs(box.tints) do used[tint] = true end
    end
    local first = tint_idx % #palette + 1
    for offset = 0, #palette - 1 do
        local idx = (first + offset - 1) % #palette + 1
        if not used[palette[idx]] then
            tint_idx = idx
            return palette[idx]
        end
    end
    tint_idx = first
    return palette[first]
end

-- Center a single stack so entries and their notes can never overlap each other.
local function feedback(w, h)
    local visible, retained = {}, {}
    local now = mp.get_time()
    for _, row in ipairs(rows) do
        local active = showing(row, now)
        if active then visible[#visible + 1] = row end
        if active or requests[row.request] then retained[#retained + 1] = row end
    end
    rows = retained
    publish('word-feedback', visible)
    if #visible == 0 then return end

    local lines, height = {}, 0
    for _, row in ipairs(visible) do
        height = height + row.scale * (row.note == '' and 1 or 2)
    end
    local scale = math.min(1, 0.5 / height)
    for _, row in ipairs(visible) do
        local style = string.format('{\\fn%s\\fs%.3f\\1c&H%s&\\b0}', row.font, h * row.scale * scale, note_tint)
        local tint = '{\\1c&H' .. row.tint .. '&}'
        local label = #visible > 1 and (tint .. escape(row.word) .. style .. ' · ') or ''
        local line = style .. label .. escape(row.text)
        if row.meaning ~= '' then
            line = line .. ' · ' .. tint .. '{\\b1}' .. escape(row.meaning)
        end
        if row.note ~= '' then
            line = line .. '\\N' .. style .. escape(row.note)
        end
        lines[#lines + 1] = line
    end
    return string.format('{\\an5\\pos(%.1f,%.1f)\\bord1.5\\shad0}%s', w / 2, h / 2, table.concat(lines, '\\N'))
end

-- Capture mouse-down once, including double-clicks; e.g. two intentional clicks add two entries.
local function click(e)
    if e and e.event ~= 'down' and e.event ~= 'press' then return end
    -- A window can receive a button event before X11 reports pointer entry.
    update_hover(true)
    if not hovered or not config then return end
    local _, h = mp.get_osd_size()
    serial = serial + 1
    local key = mark_key(hovered.track, hovered.cue, hovered.token)
    local row
    for _, existing in ipairs(rows) do
        if existing.screen == screen and existing.key == key then row = existing; break end
    end
    if not row then
        row = {key = key, screen = screen, word = hovered.word, tint = selected_tints[key] or next_tint()}
        rows[#rows + 1] = row
    end
    selected_tints[key] = row.tint
    row.request, row.font, row.scale = serial, hovered.font, hovered.size / h
    requests[serial] = {row = row}
    show_feedback(row, '...')
    -- mpv 0.37 returns a second JSON status value that commandv would treat as another argument.
    local payload = utils.format_json({request = serial,
        track = hovered.track, cue = hovered.cue, token = hovered.token,
        position = mp.get_property_number('time-pos', 0)})
    mp.commandv('script-message', 'vocab-click', payload)
end

-- Register the word rectangles before displaying them. A first click can precede hover polling.
local areas = {}
local bindings = 'MBTN_LEFT script-binding vocabulary/vocab-click-word\n'
    .. 'MBTN_LEFT_DBL script-binding vocabulary/vocab-click-word'
mp.add_key_binding(nil, 'vocab-click-word', click, {complex = true})

-- Reuse input sections across cues, leaving the seekbar and gaps between words to mpv.
local function bind_words()
    local count = 0
    for _, box in ipairs(boxes) do
        if box.clickable then
            count = count + 1
            local name = 'lexifluent-word-' .. count
            if areas[count] == nil then mp.commandv('define-section', name, bindings, 'force') end
            if areas[count] ~= box then
                mp.set_mouse_area(math.floor(box.x0), math.floor(box.y0),
                    math.ceil(box.x1), math.ceil(box.y1), name)
                if not areas[count] then mp.commandv('enable-section', name) end
                areas[count] = box
            end
        end
    end
    for i = count + 1, #areas do
        if not areas[i] then break end
        mp.commandv('disable-section', 'lexifluent-word-' .. i)
        areas[i] = false
    end
end

-- Keep hover decoration independent of input registration, e.g. after a seek.
update_hover = function(clicked)
    local mouse = mp.get_property_native('mouse-pos', {})
    local hit = nil
    if enabled and (clicked == true or mouse.hover ~= false) and mouse.x and mouse.y then
        for _, box in ipairs(boxes) do
            if box.clickable and mouse.x >= box.x0 and mouse.x < box.x1
                and mouse.y >= box.y0 and mouse.y < box.y1 then hit = box; break end
        end
    end
    local changed = (hovered and mark_key(hovered.track, hovered.cue, hovered.token))
        ~= (hit and mark_key(hit.track, hit.cue, hit.token))
    hovered = hit
    if changed then schedule() end
end

-- Draw the supported selected tracks and expose hitboxes for inspection.
render = function()
    pending_render = false
    local w, h = mp.get_osd_size()
    if not config or w < 10 or h < 10 then return end
    local events = {}
    local next_screen = false
    boxes = {}
    overlay.res_x, overlay.res_y = w, h
    for _, route in ipairs(routes) do
        local idx, track = selected_track(route)
        local cue_idx = track and current_cue(route, track)
        local cue_key = cue_idx and (idx .. ':' .. cue_idx)
        local key = cue_key and (cue_key .. ':' .. w .. ':' .. h)
        if key and route.layout_key ~= key then
            route.layout = layout(idx, cue_idx, w, h)
            route.layout_key = key
        end
        local active = enabled and key ~= nil and route.layout ~= nil
        takeover(route, active)
        -- A gap or a resize does not replace a subtitle screen; the next visible cue does.
        if cue_key and cue_key ~= route.cue_key and route.wanted then next_screen = true end
        route.cue_key = cue_key
        if active and route.wanted then
            for _, box in ipairs(route.layout) do
                boxes[#boxes + 1] = box
                local key = mark_key(box.track, box.cue, box.token)
                local saved = marks[key]
                local selected, linked = selected_tints[key], links[key]
                box.saved = saved or false
                box.linked = linked ~= nil
                box.tints = selected and {selected} or {}
                if linked then
                    for _, tint in ipairs(palette) do
                        if tint ~= selected and linked[tint] then box.tints[#box.tints + 1] = tint end
                    end
                end
                local hover = hovered and key == mark_key(hovered.track, hovered.cue, hovered.token)
                box.draw_tint = box.tints[1] or (saved and saved_tint) or (hover and 'FFFFFF') or box.tint
                local shared = #box.tints > 1
                events[#events + 1] = event(box, box.draw_tint, not shared and (saved or hover))
                if shared then events[#events + 1] = shared_underline(box) end
            end
        end
    end
    if next_screen then screen = screen + 1 end
    events[#events + 1] = feedback(w, h)
    overlay.data = table.concat(events, '\n')
    bind_words()
    overlay:update()
    -- A namespaced inspectable property also supports genuine mpv integration tests.
    publish('word-boxes', boxes)
    update_hover()
end

-- Coalesce cue, track, and window changes; e.g. a resize computes one fresh layout.
schedule = function()
    if not pending_render then pending_render = true; mp.add_timeout(0, render) end
end

mp.register_script_message('vocab-config', function(document)
    if config then return end
    config = utils.parse_json(document)
    if not config then return end
    tracks = config.tracks
    for ti, track in ipairs(tracks) do
        for ci, cue in ipairs(track.cues) do
            for _, wi in ipairs(cue.saved or {}) do marks[mark_key(ti, ci, wi)] = true end
        end
    end
    schedule()
end)

local last_request = 0
mp.register_script_message('vocab-result', function(document)
    local result = utils.parse_json(document)
    local request = result and requests[result.request]
    if not request then return end
    if result.request >= last_request then
        last_request = result.request
        publish('last-save', result)
    end
    local row = request.row
    if result.saved then marks[row.key] = true end
    -- Color the whole term; e.g. a click on "voorop" also marks "stellen".
    for _, part in ipairs(result.parts or {}) do
        local key = mark_key(part.track, part.cue, part.token)
        marks[key] = true
        selected_tints[key] = selected_tints[key] or row.tint
    end
    for _, link in ipairs(result.links or {}) do
        local key = mark_key(link.track, link.cue, link.token)
        if not links[key] then links[key] = {} end
        links[key][row.tint] = true
    end
    local counts = string.format('%s/%s', result.clicks or '?', result.videos or '?')
    if result.request == row.request then
        if not result.saved then
            if not marks[row.key] then selected_tints[row.key] = nil end
            show_feedback(row, 'Could not save word: ' .. (result.error or 'storage error'))
        elseif result.state == 'ready' then
            show_feedback(row, result.term and (counts .. ' · ' .. result.term) or counts, result)
        elseif result.state == 'failed' then show_feedback(row, counts .. ' · retry in Vocabulary')
        else show_feedback(row, counts .. ' · ...')
        end
    end
    if result.state == 'ready' or result.state == 'failed' or not result.saved then requests[result.request] = nil end
    schedule()
end)

mp.add_key_binding('Ctrl+Shift+v', 'vocab-toggle', function()
    enabled = not enabled
    mp.osd_message(enabled and 'Clickable subtitles enabled' or 'Normal subtitles enabled', feedback_seconds)
    schedule()
end)

for _, name in ipairs({'sub-text', 'secondary-sub-text', 'sub-start/full', 'secondary-sub-start/full',
    'sub-end/full', 'secondary-sub-end/full',
    'sid', 'secondary-sid', 'track-list', 'osd-dimensions', 'sub-font', 'sub-font-size', 'sub-scale', 'sub-pos'}) do
    mp.observe_property(name, 'native', function()
        if name == 'osd-dimensions' or name == 'sub-font' or name == 'sub-font-size' or name == 'sub-scale' or name == 'sub-pos' then
            metrics = {}
            for _, route in ipairs(routes) do route.layout_key = nil end
        end
        schedule()
    end)
end
mp.observe_property('mouse-pos', 'native', update_hover)
-- Mouse position changes are not observable on every VO; poll without stealing MOUSE_MOVE from OSC.
mp.add_periodic_timer(0.03, update_hover)
mp.register_event('shutdown', function()
    for _, route in ipairs(routes) do takeover(route, false) end
end)
mp.commandv('script-message', 'vocab-ready')
