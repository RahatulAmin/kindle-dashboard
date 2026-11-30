local Device = require("device")
local PluginShare = require("pluginshare")
local UIManager = require("ui/uimanager")
local logger = require("logger")

local Power = {}
local RESET_INTERVAL = 4 * 60
local POWERD = "com.lab126.powerd"
local KEEP_ALIVE = "preventScreenSaver"

function Power.acquire()
    local original_pause = PluginShare.pause_auto_suspend
    PluginShare.pause_auto_suspend = true

    local kindle_power = Device:isKindle() and Device:getPowerDevice()
    local lipc = kindle_power and kindle_power.lipc_handle
    local restore_keep_alive
    if lipc then
        local ok, value = pcall(lipc.get_int_property, lipc, POWERD, KEEP_ALIVE)
        if (ok and value == 1) or ((not ok or value == nil) and PluginShare.keepalive) then
            local written, result = pcall(lipc.set_int_property, lipc, POWERD, KEEP_ALIVE, 0)
            if written and result ~= false then
                restore_keep_alive = true
            else
                logger.warn("Kindle Dashboard: could not temporarily disable native Keep alive")
            end
        end
    end

    local active, awake = true, false
    local function reset()
        if not active or not awake then return end
        if not Device.screen_saver_mode then
            local ok = pcall(kindle_power.resetT1Timeout, kindle_power)
            if not ok then logger.warn("Kindle Dashboard: native idle timer reset failed") end
        end
        UIManager:scheduleIn(RESET_INTERVAL, reset)
    end
    local function pause()
        awake = false
        UIManager:unschedule(reset)
    end
    local function resume()
        if not active or awake then return end
        awake = true
        if kindle_power and type(kindle_power.resetT1Timeout) == "function" then reset() end
    end
    local function release()
        if not active then return end
        active = false
        pause()
        PluginShare.pause_auto_suspend = original_pause
        if restore_keep_alive then
            local ok, result = pcall(lipc.set_int_property, lipc, POWERD, KEEP_ALIVE, 1)
            if not ok or result == false then
                logger.warn("Kindle Dashboard: could not restore native Keep alive")
            end
        end
    end
    resume()
    return { pause = pause, resume = resume, release = release }
end

return Power
