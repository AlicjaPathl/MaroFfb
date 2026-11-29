--
-- maroFfb.lua
-- Core logic for MaroFFB mod in Farming Simulator 25
--

MaroFFB = {}
MaroFFB.MOD_NAME = g_currentModName
MaroFFB.SPEC_NAME = g_currentModName .. ".MaroFFB"

MaroFFB.splitterOffset = 0      -- 0, 6, 12, 18
MaroFFB.currentPhysicalGear = 0 -- 0 (Neutral), 1..8
MaroFFB.isMenuOpen = false

-- Shared Music State (Multiplayer Synchronized)
MaroFFB.musicTrack = ""
MaroFFB.musicUrl = ""
MaroFFB.musicTimeSec = 0
MaroFFB.musicIsPlaying = false
MaroFFB.musicSender = ""
MaroFFB.musicLastUpdate = 0

-- Ultra-low latency telemetry file path in RAM
MaroFFB.shmPath = "/dev/shm/maroffb_telemetry.json"
MaroFFB.lastTelemetryTime = 0

function MaroFFB.prerequisitesPresent(specializations)
    return true
end

function MaroFFB.registerEventListeners(vehicleType)
    SpecializationUtil.registerEventListener(vehicleType, "onLoad", MaroFFB)
    SpecializationUtil.registerEventListener(vehicleType, "onUpdate", MaroFFB)
    SpecializationUtil.registerEventListener(vehicleType, "onDraw", MaroFFB)
    SpecializationUtil.registerEventListener(vehicleType, "onRegisterActionEvents", MaroFFB)
end

function MaroFFB:onLoad(savegame)
    self.spec_maroFfb = {}
end

-- ==========================================
-- REGISTRATION OF INPUT ACTION EVENTS
-- ==========================================
function MaroFFB:onRegisterActionEvents(isActiveForInput, isActiveForInputIgnoreSelection)
    if self.isClient and isActiveForInputIgnoreSelection then
        local spec = self.spec_maroFfb
        if spec == nil then
            self.spec_maroFfb = {}
            spec = self.spec_maroFfb
        end

        if spec.actionEvents == nil then
            spec.actionEvents = {}
        else
            self:clearActionEventsTable(spec.actionEvents)
        end

        -- Splitter UP / DOWN
        local _, actionEventId = self:addActionEvent(spec.actionEvents, InputAction.MARO_SHIFT_UP, self, MaroFFB.actionEventSplitterUp, false, true, false, true, nil)
        g_inputBinding:setActionEventTextVisibility(actionEventId, false)

        _, actionEventId = self:addActionEvent(spec.actionEvents, InputAction.MARO_SHIFT_DOWN, self, MaroFFB.actionEventSplitterDown, false, true, false, true, nil)
        g_inputBinding:setActionEventTextVisibility(actionEventId, false)

        -- Menu toggle (Ctrl + /)
        _, actionEventId = self:addActionEvent(spec.actionEvents, InputAction.MARO_OPEN_MENU, self, MaroFFB.actionEventToggleMenu, false, true, false, true, nil)
        g_inputBinding:setActionEventTextVisibility(actionEventId, false)

        -- 8 Physical Shifter positions
        for i = 1, 8 do
            local actionName = InputAction["MARO_GEAR_" .. i]
            if actionName ~= nil then
                _, actionEventId = self:addActionEvent(spec.actionEvents, actionName, self, MaroFFB.actionEventPhysicalGear, true, true, true, true, i)
                g_inputBinding:setActionEventTextVisibility(actionEventId, false)
            end
        end
    end
end

-- ==========================================
-- ACTION EVENT HANDLERS
-- ==========================================
function MaroFFB:actionEventSplitterUp(actionName, keyStatus, arg3, arg4, arg5)
    -- Cycles: 0 -> 6 -> 12 -> 18 -> 0
    MaroFFB.splitterOffset = MaroFFB.splitterOffset + 6
    if MaroFFB.splitterOffset > 18 then
        MaroFFB.splitterOffset = 0
    end
    MaroFFB.applyTargetGear(self)
end

function MaroFFB:actionEventSplitterDown(actionName, keyStatus, arg3, arg4, arg5)
    -- Cycles: 18 -> 12 -> 6 -> 0 -> 18
    MaroFFB.splitterOffset = MaroFFB.splitterOffset - 6
    if MaroFFB.splitterOffset < 0 then
        MaroFFB.splitterOffset = 18
    end
    MaroFFB.applyTargetGear(self)
end

function MaroFFB:actionEventToggleMenu(actionName, keyStatus, arg3, arg4, arg5)
    MaroFFB.isMenuOpen = not MaroFFB.isMenuOpen
end

function MaroFFB:actionEventPhysicalGear(actionName, inputValue, gearIndex, isAnalog)
    -- If key is pressed down (inputValue > 0.5)
    if inputValue > 0.5 then
        MaroFFB.currentPhysicalGear = gearIndex
    else
        -- If released, return to Neutral (0)
        if MaroFFB.currentPhysicalGear == gearIndex then
            MaroFFB.currentPhysicalGear = 0
        end
    end
    MaroFFB.applyTargetGear(self)
end

-- ==========================================
-- GEAR & DIRECTION RESOLVER (MANUAL + AUTOMATIC)
-- ==========================================
function MaroFFB.applyTargetGear(vehicle)
    if vehicle == nil or vehicle.spec_motorized == nil then
        return
    end

    local motor = vehicle.spec_motorized.motor
    if motor == nil then
        return
    end

    local isAutomatic = vehicle:getGearShiftMode() == VehicleMotor.SHIFT_MODE_AUTOMATIC
    local physGear = MaroFFB.currentPhysicalGear

    if isAutomatic then
        -- AUTOMATIC MODE:
        -- Gear 1 = D (Drive, Direction = 1)
        -- Gear 2 = N (Neutral, Clutch / Disengage)
        -- Gear 3 = R (Reverse, Direction = -1)
        if physGear == 1 then
            -- D (Drive)
            if vehicle.setDirectionChange ~= nil then
                vehicle:setDirectionChange(1)
            elseif motor.changeDirection ~= nil then
                motor:changeDirection(1)
            end
        elseif physGear == 2 then
            -- N (Neutral)
            if motor.selectGear ~= nil then
                motor:selectGear(0, true)
            end
        elseif physGear == 3 then
            -- R (Reverse)
            if vehicle.setDirectionChange ~= nil then
                vehicle:setDirectionChange(-1)
            elseif motor.changeDirection ~= nil then
                motor:changeDirection(-1)
            end
        end
    else
        -- MANUAL MODE:
        -- Effective gear = splitterOffset + physicalGear
        -- If physGear == 0 (Neutral), shift to 0
        local targetGear = 0
        if physGear > 0 then
            targetGear = MaroFFB.splitterOffset + physGear
        end

        if motor.selectGear ~= nil then
            motor:selectGear(targetGear, targetGear ~= 0)
        end
        if MotorGearShiftEvent ~= nil and MotorGearShiftEvent.sendEvent ~= nil then
            MotorGearShiftEvent.sendEvent(vehicle, MotorGearShiftEvent.TYPE_SELECT_GEAR, targetGear)
        end
    end
end

function MaroFFB.onMusicSyncReceived(trackName, ytUrl, trackPositionSec, isPlaying, senderName)
    MaroFFB.musicTrack = trackName or ""
    MaroFFB.musicUrl = ytUrl or ""
    MaroFFB.musicTimeSec = trackPositionSec or 0
    MaroFFB.musicIsPlaying = isPlaying and true or false
    MaroFFB.musicSender = senderName or ""
    MaroFFB.musicLastUpdate = g_time
    print(string.format("MaroFFB Sync: '%s' [%.0fs] from %s (playing: %s)", trackName, trackPositionSec, senderName, tostring(isPlaying)))
end

function MaroFFB.readAppMusicCommand()
    -- Checks if local ffbGui YT tab requested to broadcast a song to all players
    local cmdPaths = {
        "Z:/dev/shm/maroffb_music_cmd.json",
        "/dev/shm/maroffb_music_cmd.json"
    }
    if getUserProfileAppPath ~= nil then
        table.insert(cmdPaths, getUserProfileAppPath() .. "modSettings/maroffb_music_cmd.json")
    end

    for _, p in ipairs(cmdPaths) do
        local f = io.open(p, "r")
        if f ~= nil then
            local content = f:read("*all")
            f:close()
            os.remove(p) -- Remove command once consumed

            if content ~= nil and content ~= "" then
                -- Parse simple JSON fields
                local track = content:match('"track"%s*:%s*"([^"]+)"') or ""
                local url = content:match('"url"%s*:%s*"([^"]+)"') or ""
                local pos = tonumber(content:match('"pos"%s*:%s*([%d%.]+)')) or 0
                local playing = content:find('"playing"%s*:%s*true') ~= nil
                local sender = g_currentMission.playerNickname or "Driver"

                if MaroMusicSyncEvent ~= nil and MaroMusicSyncEvent.sendEvent ~= nil then
                    MaroMusicSyncEvent.sendEvent(track, url, pos, playing, sender)
                end
                break
            end
        end
    end
end

-- ==========================================
-- UPDATE: TELEMETRY STREAMING (~1 ms Latency)
-- ==========================================
function MaroFFB:onUpdate(dt)
    if self.isClient and g_currentMission.controlledVehicle == self then
        local currentTime = g_time
        -- Update telemetry every ~20ms (50 Hz)
        if currentTime - MaroFFB.lastTelemetryTime >= 20 then
            MaroFFB.lastTelemetryTime = currentTime
            MaroFFB.readAppMusicCommand()
            MaroFFB.exportTelemetry(self)
        end
    end
end

function MaroFFB.exportTelemetry(vehicle)
    if vehicle == nil or vehicle.spec_motorized == nil then
        return
    end

    local speed = vehicle:getLastSpeed() -- km/h
    local motor = vehicle.spec_motorized.motor
    local rpm = motor ~= nil and motor:getLastMotorRpm() or 0
    local gear = motor ~= nil and motor.gear or 0
    local mass = vehicle:getTotalMass() or 1.0

    -- Extract wheel slip and terrain contact
    local avgSlip = 0
    local wheelCount = 0
    if vehicle.getWheels ~= nil then
        for _, wheel in pairs(vehicle:getWheels()) do
            if wheel.netInfo ~= nil and wheel.netInfo.slip ~= nil then
                avgSlip = avgSlip + math.abs(wheel.netInfo.slip)
                wheelCount = wheelCount + 1
            end
        end
    end
    if wheelCount > 0 then
        avgSlip = avgSlip / wheelCount
    end

    -- Advance position locally if playing
    local currentTrackPos = MaroFFB.musicTimeSec
    if MaroFFB.musicIsPlaying and MaroFFB.musicLastUpdate > 0 then
        currentTrackPos = currentTrackPos + ((g_time - MaroFFB.musicLastUpdate) / 1000.0)
    end

    local jsonStr = string.format(
        '{"speed": %.2f, "rpm": %.0f, "gear": %d, "physGear": %d, "splitter": %d, "mass": %.1f, "slip": %.3f, "time": %d, "game": "FS22", "musicTrack": "%s", "musicUrl": "%s", "musicPos": %.1f, "musicPlaying": %s, "musicSender": "%s"}\n',
        speed, rpm, gear, MaroFFB.currentPhysicalGear, MaroFFB.splitterOffset, mass, avgSlip, g_time,
        MaroFFB.musicTrack, MaroFFB.musicUrl, currentTrackPos, tostring(MaroFFB.musicIsPlaying), MaroFFB.musicSender
    )

    -- Try multiple paths: Z:/dev/shm (Wine/Proton to Linux RAM), /dev/shm (native Linux), and modSettings
    local paths = {
        "Z:/dev/shm/maroffb_telemetry.json",
        "/dev/shm/maroffb_telemetry.json"
    }
    if getUserProfileAppPath ~= nil then
        table.insert(paths, getUserProfileAppPath() .. "modSettings/maroffb_telemetry.json")
    end

    for _, path in ipairs(paths) do
        local f = io.open(path, "w")
        if f ~= nil then
            f:write(jsonStr)
            f:close()
            break
        end
    end
end

-- ==========================================
-- DRAW: HUD IN BOTTOM RIGHT CORNER & MENU
-- ==========================================
function MaroFFB:onDraw(dt)
    if not self.isClient then
        return
    end

    local vehicle = g_currentMission.controlledVehicle
    if vehicle ~= self or not vehicle:getIsSynchronized() then
        return
    end

    -- 1. HUD W PRAWYM DOLNYM ROGU EKRANU
    -- Pozycja: X = 0.94, Y = 0.02
    local hudText = string.format("+%d", MaroFFB.splitterOffset)
    local physText = MaroFFB.currentPhysicalGear > 0 and tostring(MaroFFB.currentPhysicalGear) or "N"
    local totalGear = MaroFFB.currentPhysicalGear > 0 and (MaroFFB.splitterOffset + MaroFFB.currentPhysicalGear) or 0
    local fullDisplay = string.format("Splitter: %s | Fiz: %s (Bieg %d)", hudText, physText, totalGear)

    setTextColor(0.22, 0.74, 0.97, 1.0) -- Light Blue (#38bdf8)
    setTextAlignment(RenderText.ALIGN_RIGHT)
    renderText(0.97, 0.02, 0.022, fullDisplay)

    -- Reset state
    setTextAlignment(RenderText.ALIGN_LEFT)
    setTextColor(1, 1, 1, 1)

    -- Wspólne radio / muzyka synchronizowana
    if MaroFFB.musicTrack ~= "" then
        local radioText = string.format("♪ Radio: %s (od %s) [%.0fs]", MaroFFB.musicTrack, MaroFFB.musicSender, currentTrackPos)
        setTextColor(0.94, 0.27, 0.27, 1.0)
        setTextAlignment(RenderText.ALIGN_RIGHT)
        renderText(0.97, 0.045, 0.018, radioText)
        setTextAlignment(RenderText.ALIGN_LEFT)
        setTextColor(1, 1, 1, 1)
    end

    -- 2. MENU USTAWIEŃ POD CTRL + / (Styl Courseplay / Dark Overlay)
    if MaroFFB.isMenuOpen then
        MaroFFB.drawSettingsMenu()
    end
end

function MaroFFB.drawSettingsMenu()
    local x = 0.35
    local y = 0.35
    local w = 0.30
    local h = 0.30

    -- Background Overlay Box
    drawFilledRect(x, y, w, h, 0.07, 0.09, 0.13, 0.92)

    -- Header
    setTextColor(0.22, 0.74, 0.97, 1.0)
    setTextAlignment(RenderText.ALIGN_CENTER)
    renderText(x + w * 0.5, y + h - 0.035, 0.024, "=== MaroFFB Ustawienia ===")

    -- Options
    setTextColor(1, 1, 1, 1)
    setTextAlignment(RenderText.ALIGN_LEFT)
    local lineY = y + h - 0.08
    renderText(x + 0.02, lineY, 0.018, string.format("1. Splitter Offset: +%d (Klawisz: MARO_SHIFT_UP/DOWN)", MaroFFB.splitterOffset))
    lineY = lineY - 0.03
    renderText(x + 0.02, lineY, 0.018, string.format("2. Fizyczny Bieg Shiftera: %d", MaroFFB.currentPhysicalGear))
    lineY = lineY - 0.03
    renderText(x + 0.02, lineY, 0.018, "3. Automatyk D/N/R: Bieg 1 = D, Bieg 2 = N, Bieg 3 = R")
    lineY = lineY - 0.03
    renderText(x + 0.02, lineY, 0.018, "4. Telemetria RAM: /dev/shm/maroffb_telemetry.json (< 1ms)")
    lineY = lineY - 0.045
    setTextColor(0.58, 0.64, 0.72, 1.0)
    renderText(x + 0.02, lineY, 0.015, "Wcisnij [Ctrl + /], aby zamknac to okno.")

    -- Reset
    setTextColor(1, 1, 1, 1)
    setTextAlignment(RenderText.ALIGN_LEFT)
end
