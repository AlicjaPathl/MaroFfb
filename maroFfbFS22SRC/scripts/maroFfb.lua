--
-- maroFfb.lua
-- Core logic for MaroFFB mod in Farming Simulator 22
-- Includes Shifter ranges, automatic D/N/R, FFB telemetry, and In-Game Channel Radio (X.YZ)
--

MaroFFB = {}
MaroFFB.MOD_NAME = g_currentModName
MaroFFB.SPEC_NAME = g_currentModName .. ".MaroFFB"

MaroFFB.splitterOffset = 0      -- 0, 6, 12, 18
MaroFFB.currentPhysicalGear = 0 -- 0 (Neutral), 1..8
MaroFFB.isMenuOpen = false

-- Radio / Channel State (format X.YZ, e.g. 1.00, 2.50)
MaroFFB.currentChannel = "1.00"
MaroFFB.isHost = false
MaroFFB.channelTrack = ""
MaroFFB.channelStreamUrl = ""
MaroFFB.channelPosSec = 0
MaroFFB.channelIsPlaying = false
MaroFFB.channelHostName = ""
MaroFFB.channelLastUpdate = 0

-- Audio handle for in-game radio playback
MaroFFB.streamSampleId = nil
MaroFFB.currentPlayedUrl = ""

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
    MaroFFB.splitterOffset = MaroFFB.splitterOffset + 6
    if MaroFFB.splitterOffset > 18 then
        MaroFFB.splitterOffset = 0
    end
    MaroFFB.applyTargetGear(self)
end

function MaroFFB:actionEventSplitterDown(actionName, keyStatus, arg3, arg4, arg5)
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
    if inputValue > 0.5 then
        MaroFFB.currentPhysicalGear = gearIndex
    else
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
        -- Gear 1 = D (Drive), Gear 2 = N (Neutral), Gear 3 = R (Reverse)
        if physGear == 1 then
            if vehicle.setDirectionChange ~= nil then
                vehicle:setDirectionChange(1)
            elseif motor.changeDirection ~= nil then
                motor:changeDirection(1)
            end
        elseif physGear == 2 then
            if motor.selectGear ~= nil then
                motor:selectGear(0, true)
            end
        elseif physGear == 3 then
            if vehicle.setDirectionChange ~= nil then
                vehicle:setDirectionChange(-1)
            elseif motor.changeDirection ~= nil then
                motor:changeDirection(-1)
            end
        end
    else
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

-- ==========================================
-- RADIO & MULTIPLAYER CHANNEL SYNCHRONIZATION
-- ==========================================
function MaroFFB.onChannelSyncReceived(channel, trackName, streamUrl, trackPositionSec, isPlaying, hostPlayerName)
    -- Tylko jeśli gracz nasłuchuje na tym kanale (np. "1.00")
    if channel ~= MaroFFB.currentChannel then
        return
    end

    MaroFFB.channelTrack = trackName or ""
    MaroFFB.channelStreamUrl = streamUrl or ""
    MaroFFB.channelPosSec = trackPositionSec or 0
    MaroFFB.channelIsPlaying = isPlaying and true or false
    MaroFFB.channelHostName = hostPlayerName or ""
    MaroFFB.channelLastUpdate = g_time

    -- Jeśli FS ma odtwarzać dźwięk lokalnie w grze (dla graczy bez zewnętrznej aplikacji)
    MaroFFB.updateInGameAudio()
end

function MaroFFB.updateInGameAudio()
    if not MaroFFB.channelIsPlaying or MaroFFB.channelStreamUrl == "" then
        if MaroFFB.streamSampleId ~= nil then
            if stopStreamedSample ~= nil then
                stopStreamedSample(MaroFFB.streamSampleId)
            end
        end
        return
    end

    -- Jeśli URL/ścieżka się zmieniła, załaduj nowy strumień
    if MaroFFB.currentPlayedUrl ~= MaroFFB.channelStreamUrl then
        MaroFFB.currentPlayedUrl = MaroFFB.channelStreamUrl
        if MaroFFB.streamSampleId ~= nil and stopStreamedSample ~= nil then
            stopStreamedSample(MaroFFB.streamSampleId)
        end

        if loadStreamedSample ~= nil then
            MaroFFB.streamSampleId = loadStreamedSample(MaroFFB.channelStreamUrl, true, false)
            if MaroFFB.streamSampleId ~= nil and playStreamedSample ~= nil then
                playStreamedSample(MaroFFB.streamSampleId, 0, 0.7, 1.0)
            end
        end
    end
end

function MaroFFB.readAppChannelCommand()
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
            os.remove(p)

            if content ~= nil and content ~= "" then
                local channel = content:match('"channel"%s*:%s*"([^"]+)"') or "1.00"
                local track = content:match('"track"%s*:%s*"([^"]+)"') or ""
                local url = content:match('"url"%s*:%s*"([^"]+)"') or ""
                local pos = tonumber(content:match('"pos"%s*:%s*([%d%.]+)')) or 0
                local playing = content:find('"playing"%s*:%s*true') ~= nil
                local isHost = content:find('"isHost"%s*:%s*true') ~= nil
                local sender = g_currentMission.playerNickname or "Host"

                MaroFFB.currentChannel = channel
                MaroFFB.isHost = isHost

                -- Jeśli jesteśmy hostem tego kanału, rozsyłamy muzykę przez serwer FS do reszty graczy
                if isHost and MaroMusicSyncEvent ~= nil and MaroMusicSyncEvent.sendEvent ~= nil then
                    MaroMusicSyncEvent.sendEvent(channel, track, url, pos, playing, sender)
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
        if currentTime - MaroFFB.lastTelemetryTime >= 20 then
            MaroFFB.lastTelemetryTime = currentTime
            MaroFFB.readAppChannelCommand()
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

    local currentTrackPos = MaroFFB.channelPosSec
    if MaroFFB.channelIsPlaying and MaroFFB.channelLastUpdate > 0 then
        currentTrackPos = currentTrackPos + ((g_time - MaroFFB.channelLastUpdate) / 1000.0)
    end

    local jsonStr = string.format(
        '{"speed": %.2f, "rpm": %.0f, "gear": %d, "physGear": %d, "splitter": %d, "mass": %.1f, "slip": %.3f, "time": %d, "game": "FS22", "channel": "%s", "isHost": %s, "musicTrack": "%s", "musicUrl": "%s", "musicPos": %.1f, "musicPlaying": %s, "musicHost": "%s"}\n',
        speed, rpm, gear, MaroFFB.currentPhysicalGear, MaroFFB.splitterOffset, mass, avgSlip, g_time,
        MaroFFB.currentChannel, tostring(MaroFFB.isHost), MaroFFB.channelTrack, MaroFFB.channelStreamUrl, currentTrackPos, tostring(MaroFFB.channelIsPlaying), MaroFFB.channelHostName
    )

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

    -- 1. HUD W PRAWYM DOLNYM ROGU EKRANU (FS22)
    local hudText = string.format("+%d", MaroFFB.splitterOffset)
    local physText = MaroFFB.currentPhysicalGear > 0 and tostring(MaroFFB.currentPhysicalGear) or "N"
    local totalGear = MaroFFB.currentPhysicalGear > 0 and (MaroFFB.splitterOffset + MaroFFB.currentPhysicalGear) or 0
    local fullDisplay = string.format("Splitter: %s | Fiz: %s (Bieg %d)", hudText, physText, totalGear)

    setTextColor(0.22, 0.74, 0.97, 1.0)
    setTextAlignment(RenderText.ALIGN_RIGHT)
    renderText(0.97, 0.02, 0.022, fullDisplay)

    setTextAlignment(RenderText.ALIGN_LEFT)
    setTextColor(1, 1, 1, 1)

    -- 2. RADIO KANAŁOWE (Wskaźnik pasma i odtwarzania)
    local radioText = string.format("📻 Kanał [%s MHz]: %s", MaroFFB.currentChannel, (MaroFFB.channelTrack ~= "" and MaroFFB.channelTrack or "Brak audycji"))
    if MaroFFB.isHost then
        radioText = radioText .. " (NADAJESZ)"
    end
    setTextColor(0.94, 0.27, 0.27, 1.0)
    setTextAlignment(RenderText.ALIGN_RIGHT)
    renderText(0.97, 0.045, 0.018, radioText)

    setTextAlignment(RenderText.ALIGN_LEFT)
    setTextColor(1, 1, 1, 1)

    -- 3. MENU USTAWIEŃ POD CTRL + / (FS22)
    if MaroFFB.isMenuOpen then
        MaroFFB.drawSettingsMenu()
    end
end

function MaroFFB.drawSettingsMenu()
    local x = 0.35
    local y = 0.32
    local w = 0.32
    local h = 0.36

    drawFilledRect(x, y, w, h, 0.07, 0.09, 0.13, 0.92)

    setTextColor(0.22, 0.74, 0.97, 1.0)
    setTextAlignment(RenderText.ALIGN_CENTER)
    renderText(x + w * 0.5, y + h - 0.035, 0.024, "=== MaroFFB Ustawienia (FS22) ===")

    setTextColor(1, 1, 1, 1)
    setTextAlignment(RenderText.ALIGN_LEFT)
    local lineY = y + h - 0.08
    renderText(x + 0.02, lineY, 0.018, string.format("1. Splitter Offset: +%d (Klawisz: MARO_SHIFT_UP/DOWN)", MaroFFB.splitterOffset))
    lineY = lineY - 0.03
    renderText(x + 0.02, lineY, 0.018, string.format("2. Fizyczny Bieg Shiftera: %d", MaroFFB.currentPhysicalGear))
    lineY = lineY - 0.03
    renderText(x + 0.02, lineY, 0.018, "3. Automatyk D/N/R: Bieg 1 = D, Bieg 2 = N, Bieg 3 = R")
    lineY = lineY - 0.03
    renderText(x + 0.02, lineY, 0.018, string.format("4. Kanał Radia FS: %s MHz (Status: %s)", MaroFFB.currentChannel, MaroFFB.isHost and "HOST NADAJNIK" or "ODBIORNIK"))
    lineY = lineY - 0.03
    renderText(x + 0.02, lineY, 0.018, "5. Telemetria RAM: /dev/shm/maroffb_telemetry.json (< 1ms)")
    lineY = lineY - 0.045
    setTextColor(0.58, 0.64, 0.72, 1.0)
    renderText(x + 0.02, lineY, 0.015, "Wcisnij [Ctrl + /], aby zamknac to okno.")

    setTextColor(1, 1, 1, 1)
    setTextAlignment(RenderText.ALIGN_LEFT)
end
