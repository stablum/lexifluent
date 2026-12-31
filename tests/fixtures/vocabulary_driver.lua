-- Exercise real mpv mouse/script events; e.g. opt-in vocabulary integration tests.
local mp = require 'mp'
local utils = require 'mp.utils'
local state, deadline = 0, mp.get_time() + 23
local pending_click, after_minimum = false, nil
local first_tint, term_tint

-- Read the renderer's real properties on both current mpv and Debian 12.
local function inspect(key)
    local path = 'user-data/lexifluent/' .. key
    local value = mp.get_property_native(path)
    if not value and utils.shared_script_property_get then
        local json = utils.shared_script_property_get(path)
        if json then value = utils.parse_json(json) end
    end
    return value or {}
end

-- Report an observable player failure; e.g. counts disappear after an asynchronous translation.
local function fail(reason)
    mp.commandv('script-message', 'vocab-test-result', (utils.format_json({state = state, error = reason})))
    mp.commandv('quit', 1)
end

-- Read the production renderer's inspectable hitboxes; e.g. after resize or seek.
local function box(cue, token, track)
    for _, item in ipairs(inspect('word-boxes')) do
        if item.track == (track or 2) and item.cue == cue and item.token == token then return item end
    end
end

-- Send a real click through mpv, e.g. an initial click on a hovered learning word.
local function click(cue, token, mode, check_hover)
    local item = box(cue, token)
    if not item or pending_click then return end
    local x, y = math.floor((item.x0 + item.x1) / 2), math.floor((item.y0 + item.y1) / 2)
    if state == 0 then
        -- No warm-up move or timer. The first input over a word can be the click itself.
        mp.commandv('mouse', x, y, 0, 'single')
        return
    end
    pending_click = true
    mp.commandv('mouse', x, y)
    mp.add_timeout(0.12, function()
        pending_click = false
        local current = box(cue, token)
        if not current then return end
        local mouse = mp.get_property_native('mouse-pos', {})
        -- A fullscreen transition can still be resizing; move again before clicking its new hitbox.
        if current.x0 ~= item.x0 or current.y0 ~= item.y0 or current.x1 ~= item.x1
            or mouse.hover == false or mouse.x ~= x or mouse.y ~= y then
            click(cue, token, mode, check_hover)
            return
        end
        if check_hover and current.draw_tint ~= 'FFFFFF' then
            return fail('hover must highlight the learning word before any click')
        end
        mp.commandv('mouse', x, y, 0, mode or 'single')
    end)
end

-- Drive stages only after durable acknowledgements; e.g. no timing-only pass conditions.
mp.add_periodic_timer(0.1, function()
    local saved, feedback = inspect('last-save'), inspect('word-feedback')
    if mp.get_time() > deadline then
        mp.commandv('script-message', 'vocab-test-result', (utils.format_json({state = state, timeout = true,
            mouse = mp.get_property_native('mouse-pos'), saved = saved, feedback = feedback,
            boxes = inspect('word-boxes')})))
        mp.commandv('quit', 1)
    elseif state == 0 and box(1, 3) then
        click(1, 3)
        state = 1
    elseif state == 1 and saved.request == 1 and saved.saved then
        if #feedback ~= 1 or feedback[1].text ~= '1/1 · ...' or feedback[1].meaning ~= '' then
            return fail('pending feedback must show compact counts and dots')
        end
        first_tint = feedback[1].tint
        if not first_tint or box(1, 3).draw_tint ~= first_tint then
            return fail('the clicked word must pick up the row color while the lookup runs')
        end
        click(1, 3, 'double')
        state = 2
    elseif state == 2 and saved.request == 2 and saved.saved then
        if #feedback ~= 1 or feedback[1].text ~= '2/1 · ...' or feedback[1].tint ~= first_tint then
            return fail('repeated clicks must update one pending row and keep its color')
        end
        mp.commandv('mouse', 2, 2, 0, 'single')
        -- Windows can defer resizing a minimized player until the window is restored.
        mp.set_property_bool('window-minimized', false)
        mp.set_property_number('window-scale', 2 / 3)
        state = 3
    elseif state == 3 and select(1, mp.get_osd_size()) == 640 and box(1, 4) then
        click(1, 4, nil, true)
        state = 4
    elseif state == 4 and saved.request == 3 and saved.saved then
        if #feedback ~= 2 or feedback[1].text ~= '2/1 · ...' or feedback[2].text ~= '1/1 · ...' then
            return fail('different clicks on one cue must show two pending rows')
        end
        click(1, 2)
        state = 4.25
    elseif state == 4.25 and saved.request == 4 and saved.saved then
        mp.commandv('script-message', 'vocab-test-release')
        state = 4.5
    elseif state == 4.5 and saved.request == 4 and saved.state == 'ready' then
        if #feedback ~= 3 or feedback[1].text ~= '2/1' or feedback[1].meaning ~= 'interested'
            or feedback[1].note ~= 'Adjective describing interest.' or feedback[2].meaning ~= 'in'
            or feedback[3].meaning ~= 'am' then
            return fail('translations must update in place with their own counts and notes')
        end
        local interested, in_tint, am = feedback[1].tint, feedback[2].tint, feedback[3].tint
        if interested ~= first_tint or interested == in_tint or interested == am or in_tint == am
            or box(1, 3).draw_tint ~= interested or box(1, 4).draw_tint ~= in_tint
            or box(1, 2).draw_tint ~= am or box(1, 3, 1).draw_tint ~= interested
            or box(1, 4, 1).draw_tint ~= in_tint or box(1, 1, 1).linked or box(1, 5, 1).linked then
            return fail('each translation must match its clicked word and corresponding reference text')
        end
        local shared = box(1, 2, 1).tints
        if #shared ~= 2 or shared[1] ~= interested or shared[2] ~= am then
            return fail('a shared reference word must show both colors')
        end
        if os.getenv('LEXIFLUENT_MPV_PREVIEW') then
            mp.commandv('screenshot-to-file', os.getenv('LEXIFLUENT_MPV_PREVIEW'), 'window')
        end
        after_minimum = mp.get_time() + 6.25
        state = 5
    elseif state == 5 and mp.get_time() >= after_minimum then
        if #feedback ~= 3 then return fail('translations must survive the timer on the same cue') end
        mp.commandv('seek', 6.4, 'absolute+exact')
        state = 5.5
    elseif state == 5.5 and not box(1, 3) then
        if #feedback ~= 3 then return fail('a subtitle gap must keep the previous translations') end
        mp.commandv('seek', 8, 'absolute+exact')
        state = 6
    elseif state == 6 and box(2, 2) then
        if #feedback ~= 0 then return fail('the next cue must dismiss rows past their minimum') end
        click(2, 2)
        state = 7
    elseif state == 7 and saved.request == 5 and saved.state == 'ready' then
        term_tint = feedback[1].tint
        if feedback[1].text ~= '1/1 · opstaan' or box(2, 4).draw_tint ~= term_tint or not box(2, 4).saved
            or box(2, 3).saved then
            return fail('a separable verb must be named and marked on both of its parts')
        end
        mp.commandv('seek', 2, 'absolute+exact')
        after_minimum = mp.get_time() + 6.25
        state = 7.5
    elseif state == 7.5 and box(1, 3) then
        if #feedback ~= 1 or feedback[1].meaning ~= 'get up' then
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
        local boxes = inspect('word-boxes')
        if #boxes == 0 and mp.get_property_bool('secondary-sub-visibility') then
            mp.commandv('keypress', 'Ctrl+Shift+v')
            mp.set_property_bool('fullscreen', true)
            mp.set_property_bool('window-minimized', true)
            state = 10
        end
    elseif state == 10 and mp.get_property_bool('fullscreen') and box(2, 4) then
        click(2, 4)
        state = 11
    elseif state == 11 and saved.request == 6 and saved.saved then
        if #feedback ~= 1 or feedback[1].tint ~= term_tint or box(2, 2, 1).draw_tint ~= term_tint then
            return fail('the other half of a clicked verb must reuse the same color for the term and its match')
        end
        if feedback[1].word ~= 'op' or box(2, 4).display ~= 'op.' then
            return fail('the feedback must name the word without the punctuation of its sentence')
        end
        -- Reproduce X11 delivering a button with valid coordinates but no pointer entry.
        local ref = box(2, 2, 1)
        mp.commandv('mouse', math.floor((ref.x0 + ref.x1) / 2), math.floor((ref.y0 + ref.y1) / 2))
        mp.commandv('keypress', 'MOUSE_LEAVE')
        mp.commandv('keypress', 'MBTN_LEFT')
        state = 11.5
    elseif state == 11.5 and saved.request == 7 and saved.saved then
        mp.commandv('keypress', 'v')
        state = 12
    elseif state == 12 then
        local only_secondary = true
        for _, item in ipairs(inspect('word-boxes')) do
            if item.track == 1 then only_secondary = false end
        end
        if only_secondary then
            mp.commandv('keypress', 'Alt+v')
            state = 13
        end
    elseif state == 13 then
        local boxes = inspect('word-boxes')
        if #boxes == 0 then
            mp.set_property_bool('fullscreen', false)
            mp.commandv('script-message', 'vocab-test-result', (utils.format_json({state = state, passed = true})))
            mp.commandv('quit', 0)
        end
    end
end)
