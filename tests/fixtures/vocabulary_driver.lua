-- Exercise real mpv mouse/script events; e.g. opt-in vocabulary integration tests.
local mp = require 'mp'
local utils = require 'mp.utils'
local state, deadline = 0, mp.get_time() + 23
local pending_click, after_minimum = false, nil

-- Report an observable player failure; e.g. counts disappear after an asynchronous translation.
local function fail(reason)
    mp.commandv('script-message', 'vocab-test-result', utils.format_json({state = state, error = reason}))
    mp.commandv('quit', 1)
end

-- Read the production renderer's inspectable hitboxes; e.g. after resize or seek.
local function box(cue, token, track)
    for _, item in ipairs(mp.get_property_native('user-data/lexifluent/word-boxes', {})) do
        if item.track == (track or 2) and item.cue == cue and item.token == token then return item end
    end
end

-- Send a real input event through mpv, rather than calling the Python capture handler.
local function click(cue, token, mode)
    local item = box(cue, token)
    if not item or pending_click then return end
    pending_click = true
    local x, y = math.floor((item.x0 + item.x1) / 2), math.floor((item.y0 + item.y1) / 2)
    mp.commandv('keypress', 'MOUSE_ENTER')
    mp.commandv('mouse', x, y)
    mp.add_timeout(0.12, function()
        pending_click = false
        local current = box(cue, token)
        if not current then return end
        -- A fullscreen transition can still be resizing; move again before clicking its new hitbox.
        if current.x0 ~= item.x0 or current.y0 ~= item.y0 or current.x1 ~= item.x1 then
            click(cue, token, mode)
            return
        end
        mp.commandv('mouse', x, y, 0, mode or 'single')
    end)
end

-- Drive stages only after durable acknowledgements; e.g. no timing-only pass conditions.
mp.add_periodic_timer(0.1, function()
    local saved = mp.get_property_native('user-data/lexifluent/last-save', {})
    local feedback = mp.get_property_native('user-data/lexifluent/word-feedback', {})
    if mp.get_time() > deadline then
        mp.commandv('script-message', 'vocab-test-result', utils.format_json({state = state, timeout = true,
            mouse = mp.get_property_native('mouse-pos'), saved = saved, feedback = feedback,
            boxes = mp.get_property_native('user-data/lexifluent/word-boxes')}))
        mp.commandv('quit', 1)
    elseif state == 0 and box(1, 3) then
        click(1, 3)
        state = 1
    elseif state == 1 and saved.request == 1 and saved.saved then
        if #feedback ~= 1 or feedback[1].text ~= '1/1 · ...' or feedback[1].meaning ~= '' then
            return fail('pending feedback must show compact counts and dots')
        end
        click(1, 3, 'double')
        state = 2
    elseif state == 2 and saved.request == 2 and saved.saved then
        if #feedback ~= 1 or feedback[1].text ~= '2/1 · ...' then
            return fail('repeated clicks must update one pending row')
        end
        mp.commandv('mouse', 2, 2, 0, 'single')
        mp.set_property('geometry', '640x360')
        state = 3
    elseif state == 3 and select(1, mp.get_osd_size()) == 640 and box(1, 4) then
        click(1, 4)
        state = 4
    elseif state == 4 and saved.request == 3 and saved.saved then
        if #feedback ~= 2 or feedback[1].text ~= '2/1 · ...' or feedback[2].text ~= '1/1 · ...' then
            return fail('different clicks on one cue must show two pending rows')
        end
        mp.commandv('script-message', 'vocab-test-release')
        state = 4.5
    elseif state == 4.5 and saved.request == 3 and saved.state == 'ready' then
        if #feedback ~= 2 or feedback[1].text ~= '2/1' or feedback[1].meaning ~= 'interested'
            or feedback[1].note ~= 'Adjective describing interest.' or feedback[2].meaning ~= 'in' then
            return fail('both translations must update in place with their own counts and notes')
        end
        if box(1, 1, 1).linked or not box(1, 2, 1).linked or not box(1, 3, 1).linked
            or not box(1, 4, 1).linked or box(1, 5, 1).linked then
            return fail('only the linked reference words should change color')
        end
        if os.getenv('LEXIFLUENT_MPV_PREVIEW') then
            mp.commandv('screenshot-to-file', os.getenv('LEXIFLUENT_MPV_PREVIEW'), 'window')
        end
        after_minimum = mp.get_time() + 6.25
        state = 5
    elseif state == 5 and mp.get_time() >= after_minimum then
        if #feedback ~= 2 then return fail('translations must survive the timer on the same cue') end
        mp.commandv('seek', 6.4, 'absolute+exact')
        state = 5.5
    elseif state == 5.5 and not box(1, 3) then
        if #feedback ~= 2 then return fail('a subtitle gap must keep the previous translations') end
        mp.commandv('seek', 8, 'absolute+exact')
        state = 6
    elseif state == 6 and box(2, 2) then
        if #feedback ~= 0 then return fail('the next cue must dismiss rows past their minimum') end
        click(2, 2)
        state = 7
    elseif state == 7 and saved.request == 4 and saved.state == 'ready' then
        mp.commandv('seek', 2, 'absolute+exact')
        after_minimum = mp.get_time() + 6.25
        state = 7.5
    elseif state == 7.5 and box(1, 3) then
        if #feedback ~= 1 or feedback[1].meaning ~= 'walked' then
            return fail('a cue change must preserve a fresh translation through its minimum')
        end
        state = 8
    elseif state == 8 and mp.get_time() >= after_minimum then
        if #feedback ~= 0 then return fail('the minimum must expire after moving to another cue') end
        mp.commandv('seek', 8, 'absolute+exact')
        state = 8.5
    elseif state == 8.5 and box(2, 2) then
        mp.commandv('keypress', 'Ctrl+Shift+v')
        state = 9
    elseif state == 9 then
        local boxes = mp.get_property_native('user-data/lexifluent/word-boxes', {})
        if #boxes == 0 and mp.get_property_bool('secondary-sub-visibility') then
            mp.commandv('keypress', 'Ctrl+Shift+v')
            mp.set_property_bool('fullscreen', true)
            mp.set_property_bool('window-minimized', true)
            state = 10
        end
    elseif state == 10 and mp.get_property_bool('fullscreen') and box(2, 2) then
        click(2, 2)
        state = 11
    elseif state == 11 and saved.request == 5 and saved.saved then
        mp.commandv('keypress', 'v')
        state = 12
    elseif state == 12 then
        local only_secondary = true
        for _, item in ipairs(mp.get_property_native('user-data/lexifluent/word-boxes', {})) do
            if item.track == 1 then only_secondary = false end
        end
        if only_secondary then
            mp.commandv('keypress', 'Alt+v')
            state = 13
        end
    elseif state == 13 then
        local boxes = mp.get_property_native('user-data/lexifluent/word-boxes', {})
        if #boxes == 0 then
            mp.set_property_bool('fullscreen', false)
            mp.commandv('script-message', 'vocab-test-result', utils.format_json({state = state, passed = true}))
            mp.commandv('quit', 0)
        end
    end
end)
