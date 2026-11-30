local mode, pending_wifi, offline, fail_fetch, fail_render = 0, nil, false, false, false
local requests, paints, layouts, completed_refreshes = {}, 0, 0, 0
local scheduled, next_ticks, logs = {}, {}, {}
local suspend_calls, fail_suspend = 0, false
local idle_resets, native_keep_alive = 0, 0
local plugin_share = {}
local booklet_launch = false
local real_getenv = os.getenv
os.getenv = function(name)
    if name == "KINDLE_DASHBOARD_BOOKLET" then return booklet_launch and "1" or nil end
    return real_getenv(name)
end
local light_on, brightness, topmost = true, 12, nil
local stock_shows, client_shows = 0, 0
local light = {
    getCapacity = function() return 71 end,
    isFrontlightOn = function() return light_on end,
    frontlightIntensity = function() return light_on and brightness or 0 end,
    turnOffFrontlight = function() light_on = false end,
    turnOnFrontlight = function() light_on = true end,
    setIntensity = function(_, value) brightness = value end,
}
light.resetT1Timeout = function() idle_resets = idle_resets + 1 end
light.lipc_handle = {
    get_int_property = function(_, service, property)
        assert(service == "com.lab126.powerd" and property == "preventScreenSaver")
        return native_keep_alive
    end,
    set_int_property = function(_, service, property, value)
        assert(service == "com.lab126.powerd" and property == "preventScreenSaver")
        native_keep_alive = value
        return true
    end,
}
local function runNextTick()
    local callback = table.remove(next_ticks, 1)
    assert(callback)
    callback()
end
local width, height = 1024, 758
local task = { x = 40, y = 115, w = 85, h = 81, action = "complete",
    task_id = 9, completed = true, capability = "test-capability" }
local tabs = {}
for index, page in ipairs({ "todo", "calendar", "pomodoro", "muse" }) do
    tabs[index] = { x = (index-1)*230, y = 666, w = 230, h = 92,
        action = "navigate", page = page, number = 1 }
end

local power = { x = 920, y = 666, w = 104, h = 92, action = "suspend" }
local next_page = { x = 780, y = 530, w = 200, h = 60, action = "navigate", number = 2 }
local function stub(name, value)
    package.loaded[name] = value
end

local function screenWidth() return mode % 2 == 1 and 512 or 379 end
local function screenHeight() return mode % 2 == 1 and 379 or 512 end
local screen = {
    DEVICE_ROTATED_COUNTER_CLOCKWISE = 3, getWidth = screenWidth, getHeight = screenHeight,
    getRotationMode = function() return mode end,
    setRotationMode = function(_, target) mode = target end,
    getSize = function() return { w = screenWidth(), h = screenHeight() } end,
}
local device = { screen = screen, isTouchDevice = function() return true end,
    hasBattery = function() return true end,
    canSuspend = function() return true end,
    hasFrontlight = function() return true end,
    isKindle = function() return true end,
    getPowerDevice = function() return light end,
}
stub("device", device)
local constructor = { new = function(_, spec) return spec end }
stub("ffi/blitbuffer", { COLOR_WHITE = 255 })
stub("ui/widget/container/centercontainer", constructor)
stub("ui/widget/screensaverwidget", constructor)
stub("ui/geometry", constructor)
stub("ui/widget/imagewidget", constructor)
stub("ui/event", { new = function(_, name) return name end })
stub("ui/network/manager", {
    runWhenConnected = function(_, callback)
        assert(not pending_wifi, "Overlapping Wi-Fi requests")
        if offline then pending_wifi = callback else callback() end
    end,
    afterWifiAction = function() end,
    isConnected = function() return true end,
    getBeforeActionFlag = function() return false end,
})
stub("pluginshare", plugin_share)
stub("ui/uimanager", {
    scheduleIn = function(_, seconds, callback)
        assert((seconds == 30 or seconds == 8 or seconds == 240) and not scheduled[callback])
        scheduled[callback] = seconds
    end,
    unschedule = function(_, callback) scheduled[callback] = nil end,
    nextTick = function(_, callback) next_ticks[#next_ticks + 1] = callback end,
    suspend = function()
        suspend_calls = suspend_calls + 1
        assert(native_keep_alive == 0)
        if fail_suspend then error("test suspend failure") end
    end,
    show = function(_, widget)
        assert(widget.background == 255 and widget.modal and widget.widget[1].file:match("sleep%.png$"))
        client_shows = client_shows + 1
        topmost = widget
    end,
    close = function(_, widget)
        if topmost == widget then topmost = nil end
        widget.closed = true
    end,
    setDirty = function() end,
    forceRePaint = function() paints = paints + 1 end,
    waitForVSync = function() completed_refreshes = completed_refreshes + 1 end,
})
local screensaver = {
    setup = function(self, event) self.event = event or "sleep" end,
    show = function(self)
        stock_shows = stock_shows + 1
        self.screensaver_widget = { stock = true }
        topmost = self.screensaver_widget
        device.screen_saver_mode = true
    end,
    close = function(self)
        if self.screensaver_widget then self:close_widget() end
        return true
    end,
    close_widget = function(self)
        package.loaded["ui/uimanager"]:close(self.screensaver_widget)
        self.screensaver_widget = nil
        device.screen_saver_mode = false
    end,
}
local stock_setup, stock_show, stock_close = screensaver.setup, screensaver.show, screensaver.close
stub("ui/screensaver", screensaver)
stub("socketutil", { set_timeout = function() end, reset_timeout = function() end })
stub("ltn12", { source = { string = function(body) return function() return body end end } })
local function log(...)
    local fields = { ... }
    for index, value in ipairs(fields) do fields[index] = tostring(value) end
    logs[#logs+1] = table.concat(fields, " ")
end
stub("logger", { info = log, warn = log })
stub("version", { getCurrentRevision = function() return "fixture-version" end })
local png = "\137PNG\r\n\26\n\0\0\0\13IHDR\0\0\4\0\0\0\2\246"
stub("mime", { unb64 = function() return png end })
stub("json", {
    encode = function(data)
        assert(data.completed == true and data.capability == "test-capability")
        return "completion"
    end,
    decode = function(body)
        local page, number = body:match("page=(%a+)&number=(%d+)&ui=2$")
        number = tonumber(number)
        local regions = { tabs[1], tabs[2], tabs[3], tabs[4], power }
        if page == "todo" then regions[6] = task end
        if (page == "todo" or page == "muse") and number == 1 then
            regions[#regions + 1] = setmetatable({ page = page }, { __index = next_page })
        end
        return {
            page = page, number = number, width = width, height = height, filename = "landscape-abcd.png",
            png = "test-fixture", regions = regions, refresh_rate = 30,
        }
    end,
})
stub("socket.http", { request = function(options)
    requests[#requests+1] = options
    assert(options.headers["access-token"] == "test-credential" and options.redirect == false)
    if options.method == "PUT" then
        assert(options.url:match("/tasks/9/completion$") and options.source() == "completion")
        return 1, 204
    end
    assert(options.headers["percent-charged"] == "71" and options.headers["dashboard-wifi"] == "connected")
    if fail_fetch then return nil, "timeout" end
    options.sink(assert(options.url:match("(page=%a+&number=%d+&ui=2)$")))
    return 1, 200
end })

local landscape = dofile("kindle-koreader/landscape.lua")
local prototype = {
    getPluginDir = function() return "kindle-koreader/" end,
    addToMainMenu = function(_, menu) menu.trmnl = { sub_item_table = {} } end,
    onSuspend = function() end, onResume = function() end,
    onCloseWidget = function(self) self.normal_plugin_closed = true end,
    fetchAndDisplay = function(self) self.portrait = true end,
    startAutoRefresh = function(self) self.auto_refresh_enabled = true end,
    showError = function(self) self.error = true end,
    displayImage = function(self, _, interaction)
        assert(interaction.png == png)
        if fail_render then return false end
        if self.image_widget then self.image_widget.closed = true end
        self.image_widget = {
            dimen = { x = 0, y = 0, w = screenWidth(), h = screenHeight() },
            tap = interaction.tap, exit = interaction.close, lifecycle = interaction.lifecycle,
        }
        return true
    end,
}
local unpatched = {}
for name, member in pairs(prototype) do unpatched[name] = member end
local function attach()
    for name, member in pairs(unpatched) do prototype[name] = member end
    landscape.attach(prototype)
end
attach()

local function plugin(base)
    return setmetatable({
        settings = { base_url = base or "http://192.168.10.11:8765", api_key = "test-credential" },
        ui = { onClose = function(self) self.closed = true end, handleEvent = function(_, event)
            if event == "SetDimensions" then layouts = layouts + 1 end
        end },
    }, { __index = prototype })
end

local function idleTask()
    for callback, seconds in pairs(scheduled) do
        if seconds == 240 then return callback end
    end
end

local p = plugin()
native_keep_alive = 1
plugin_share.keepalive = true
p:fetchAndDisplay()
assert(p.portrait)
p:startLandscape()
assert(mode == 3 and p.landscape_session.frame.page == "todo" and paints == 1)
assert(plugin_share.pause_auto_suspend and plugin_share.keepalive and native_keep_alive == 0)
local idle_task = assert(idleTask())
-- Advance simulated idle time beyond both 30 minutes and a 45-minute
-- KOReader timeout. Native resets are independent of frame refreshes.
for _ = 1, 12 do
    assert(scheduled[idle_task] == 240)
    scheduled[idle_task] = nil
    idle_task()
end
assert(idle_resets == 13 and suspend_calls == 0 and plugin_share.pause_auto_suspend)
p:startAutoRefresh()
assert(not p.auto_refresh_enabled)

local function tap(x, y, widget)
    widget = widget or p.image_widget
    widget.tap(widget, { pos = { x = x, y = y } })
end

tap(100, 100) -- Empty area.
assert(#requests == 1)
local stale_widget = p.image_widget
tap(27, 70)
assert(#requests == 3 and paints == 2 and stale_widget.closed)
tap(27, 70, stale_widget)
assert(#requests == 3)
tap(222, 350)
assert(p.landscape_session.frame.page == "calendar")
tap(280, 350)
assert(p.landscape_session.frame.page == "pomodoro")
fail_fetch = true
tap(22, 350)
assert(p.landscape_session.frame.page == "pomodoro" and not p.image_widget.closed)
fail_fetch = false
fail_render = true
tap(22, 350)
assert(p.landscape_session.frame.page == "pomodoro" and not p.image_widget.closed)
fail_render = false
local session = p.landscape_session
scheduled[session.refresh] = nil
session.refresh()
assert(p.landscape_session.frame.page == "pomodoro")
tap(22, 350)
assert(p.landscape_session.frame.page == "todo")
tap(420, 275)
assert(session.frame.number == 2)
tap(390, 350)
assert(session.frame.page == "muse" and session.frame.number == 1)
tap(420, 275)
assert(session.frame.page == "muse" and session.frame.number == 2)
scheduled[session.refresh] = nil
session.refresh()
assert(session.frame.page == "muse" and session.frame.number == 2)
local before_power = #requests
fail_suspend = true
tap(460, 333)
assert(suspend_calls == 1 and not session.suspend_requested and scheduled[session.refresh] == 30)
assert(light_on and brightness == 12 and not topmost and not session.sleep)
fail_suspend = false
tap(460, 333)
tap(511, 378)
assert(suspend_calls == 2 and #requests == before_power and scheduled[session.suspend_timeout] == 8)
assert(not scheduled[session.refresh] and light_on and not topmost)
session.suspend_timeout()
assert(not session.suspend_requested and scheduled[session.refresh] == 30)
assert(light_on and brightness == 12 and not topmost and not session.sleep)

for _, entry in ipairs({ "screen", "physical", "physical", "screen" }) do
    local shows_before = client_shows
    local was_on = light_on
    local prior_brightness = brightness
    if entry == "screen" then tap(511, 378) end
    -- Both entries converge on KOReader's native setup/show before Suspend.
    screensaver:setup()
    screensaver:show()
    assert(screensaver.screensaver_widget == topmost and mode == 3)
    assert(topmost.widget.dimen.w == 512 and topmost.widget.dimen.h == 379)
    assert(not light_on and client_shows == shows_before + 1 and stock_shows == 0)
    p.image_widget.lifecycle(p.image_widget, true)
    p:onSuspend()
    assert(not scheduled[session.refresh] and session.suspended and not scheduled[session.suspend_timeout])
    assert(not idleTask() and native_keep_alive == 0)
    assert(#next_ticks == 0 and #requests == before_power)
    assert(screensaver:close()) -- The native wake path closes exactly the owned widget.
    assert(not topmost and not device.screen_saver_mode)
    if was_on then brightness = 5 else light_on = true end
    p.image_widget.lifecycle(p.image_widget, false)
    p:onResume()
    assert(scheduled[session.refresh] == 30 and not session.suspended and light_on == was_on)
    assert(brightness == prior_brightness and idleTask())
    runNextTick()
    assert(not session.sleep and not topmost and mode == 3)
    light_on = not light_on -- Cover both original light states for each button.
end
assert(suspend_calls == 4 and #requests == before_power)
scheduled[session.refresh] = nil
session.refresh()
assert(session.frame.page == "muse" and session.frame.number == 2)
tap(22, 350)
assert(session.frame.page == "todo" and session.frame.number == 2)
offline = true
tap(27, 70)
local before = #requests
tap(27, 70)
assert(#requests == before and pending_wifi)
p:onSuspend()
assert(not scheduled[session.refresh])
runNextTick() -- Fallback for firmware paths that omit the native setup/show call.
assert(topmost == screensaver.screensaver_widget and not light_on)
local callback = pending_wifi
pending_wifi = nil
callback() -- Late callback after suspension must have no effect.
assert(#requests == before)
p:onResume()
assert(scheduled[session.refresh])
runNextTick()
assert(not topmost)
local current_widget = p.image_widget
stale_widget.exit(stale_widget, { ges = "hold" })
assert(#next_ticks == 0 and p.landscape_session == session)
current_widget.exit(current_widget, { ges = "hold_release" })
current_widget.exit(current_widget, { ges = "hold" })
assert(#next_ticks == 1 and p.landscape_session == session)
runNextTick()
assert(completed_refreshes == paints)
assert(mode == 0 and layouts == 2 and not p.landscape_session and not p.image_widget)
assert(not scheduled[session.refresh] and not idleTask())
assert(plugin_share.pause_auto_suspend == nil and plugin_share.keepalive and native_keep_alive == 1)
assert(not p.ui.closed)
assert(screensaver.setup == stock_setup and screensaver.show == stock_show and screensaver.close == stock_close)
screensaver:setup()
screensaver:show()
assert(topmost.stock and stock_shows == 1)
assert(screensaver:close() and not topmost)
local captured = table.concat(logs, "\n")
for _, message in ipairs({
    "fixture-version", "power button tapped", "requesting UIManager suspend", "suspend request rejected",
    "no Suspend event", "Suspend event image widget", "Resume event image widget",
    "long-press event hold_release", "orientation restored 0",
    "native moon screensaver shown 3", "frontlight off for sleep", "frontlight state restored",
}) do
    assert(captured:find(message, 1, true), message)
end

local invalid = plugin("http://example.com")
invalid:startLandscape()
assert(invalid.error and not invalid.landscape_session)
local edge = { x = 10, y = 10, w = 512, h = 379 }
local frame = { width = 1024, height = 758, regions = { task } }
assert(landscape.hit(frame, edge, 30, 68) == task)
assert(not landscape.hit(frame, edge, 30, 108))
assert(not landscape.hit(frame, edge, 9, 68))


-- The booklet starts the landscape session once even with portrait refresh
-- configured. Exiting closes its file manager and leaves the preference intact.
offline = false
booklet_launch = true
attach()
local standalone = plugin()
standalone.auto_refresh_enabled = true
assert(standalone:queueDashboardLaunch())
assert(not plugin():queueDashboardLaunch())
runNextTick()
assert(standalone.dashboard_booklet and standalone.landscape_session.frame.page == "todo")
local standalone_frame = standalone.image_widget
standalone_frame.exit(standalone_frame, { ges = "hold" })
runNextTick()
assert(standalone.ui.closed and not standalone.landscape_session)
standalone:onCloseWidget()
assert(standalone.auto_refresh_enabled and not standalone.normal_plugin_closed)
assert(not idleTask() and native_keep_alive == 1 and plugin_share.pause_auto_suspend == nil)

-- A cold offline launch keeps the stock file manager available and does not
-- hold the power override until a real frame is available.
attach()
local cold = plugin()
offline = true
assert(cold:queueDashboardLaunch())
runNextTick()
assert(cold.landscape_session and pending_wifi and not cold.image_widget and not idleTask())
local late = pending_wifi
pending_wifi = nil
cold:onCloseWidget()
late()
assert(not cold.landscape_session and not idleTask())

-- Keep alive already off should stay off, and a prior pause value is restored.
native_keep_alive = 0
plugin_share.keepalive = false
plugin_share.pause_auto_suspend = false
local policy = dofile("kindle-koreader/power.lua").acquire()
assert(plugin_share.pause_auto_suspend and native_keep_alive == 0)
policy.release()
assert(plugin_share.pause_auto_suspend == false and native_keep_alive == 0 and not idleTask())
