--
-- maroFfb.lua
-- Shared core logic for MaroFFB mod (FS22 & FS25)
-- Uses MaroFFBPort for version-specific hooks and MaroFFBSettings for ESC settings tab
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
MaroFFB.lastCmdTimestamp = 0
MaroFFB.lastRadioCmdTimestamp = 0
MaroFFB.lastCmdReadTime = 0

-- Radio telemetria odwrotna (do GUI klienta przez plik)
MaroFFB.lastRadioReportTime = 0
MaroFFB.radioReportInterval = 1000  -- co 1000 ms (1s)

-- Stan reklamy
MaroFFB.adActive = false
MaroFFB.adByPlayer = ""
MaroFFB.adDurationMs = 0
MaroFFB.adStartTime = 0

-- Audio handle for in-game radio playback
MaroFFB.streamSampleId = nil
MaroFFB.currentPlayedUrl = ""

-- Ultra-low latency telemetry timing
MaroFFB.lastTelemetryTime = 0
MaroFFB.settingsInitialized = false
MaroFFB.resolvedTelemetryPath = nil

function MaroFFB.getGameVersion()
    if MaroFFBPort ~= nil and MaroFFBPort.GAME_NAME ~= nil then
        return MaroFFBPort.GAME_NAME
    end
    return "FS22"
end

function MaroFFB.escapeJson(str)
    if str == nil then
        return ""
    end
    local s = tostring(str)
    s = s:gsub("\\", "\\\\")
    s = s:gsub('"', '\\"')
    s = s:gsub("\r", "")
    s = s:gsub("\n", " ")
    s = s:gsub("\t", " ")
    return s
end

function MaroFFB.removeFileSafe(path)
    if deleteFile ~= nil then
        deleteFile(path)
    elseif os ~= nil and os.remove ~= nil then
        os.remove(path)
    end
end

function MaroFFB.prerequisitesPresent(specializations)
    return true
end

function MaroFFB.registerEventListeners(vehicleType)
    SpecializationUtil.registerEventListener(vehicleType, "onLoad", MaroFFB)
    SpecializationUtil.registerEventListener(vehicleType, "onDelete", MaroFFB)
    SpecializationUtil.registerEventListener(vehicleType, "onUpdate", MaroFFB)
    SpecializationUtil.registerEventListener(vehicleType, "onDraw", MaroFFB)
    SpecializationUtil.registerEventListener(vehicleType, "onRegisterActionEvents", MaroFFB)
end

function MaroFFB:onLoad(savegame)
    self.spec_maroFfb = {}
    if not MaroFFB.settingsInitialized then
        MaroFFB.settingsInitialized = true
        if MaroFFBSettings ~= nil then
            MaroFFBSettings.load()
            MaroFFBSettings.setupEscMenu()
        end
    end
end

function MaroFFB:onDelete()
    if self.isClient and g_currentMission ~= nil and g_currentMission.controlledVehicle == self then
        if MaroFFB.streamSampleId ~= nil and stopStreamedSample ~= nil then
            stopStreamedSample(MaroFFB.streamSampleId)
            MaroFFB.streamSampleId = nil
            MaroFFB.currentPlayedUrl = ""
        end
    end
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

        local _, actionEventId = self:addActionEvent(spec.actionEvents, InputAction.MARO_SHIFT_UP, self, MaroFFB.actionEventSplitterUp, false, true, false, true, nil)
        if actionEventId ~= nil then
            g_inputBinding:setActionEventTextVisibility(actionEventId, false)
        end

        _, actionEventId = self:addActionEvent(spec.actionEvents, InputAction.MARO_SHIFT_DOWN, self, MaroFFB.actionEventSplitterDown, false, true, false, true, nil)
        if actionEventId ~= nil then
            g_inputBinding:setActionEventTextVisibility(actionEventId, false)
        end

        _, actionEventId = self:addActionEvent(spec.actionEvents, InputAction.MARO_OPEN_MENU, self, MaroFFB.actionEventToggleMenu, false, true, false, true, nil)
        if actionEventId ~= nil then
            g_inputBinding:setActionEventTextVisibility(actionEventId, false)
        end

        for i = 1, 8 do
            local actionName = InputAction["MARO_GEAR_" .. i]
            if actionName ~= nil then
                _, actionEventId = self:addActionEvent(spec.actionEvents, actionName, self, MaroFFB.actionEventPhysicalGear, true, true, true, true, i)
                if actionEventId ~= nil then
                    g_inputBinding:setActionEventTextVisibility(actionEventId, false)
                end
            end
        end
    end
end

-- ==========================================
-- ACTION EVENT HANDLERS
-- ==========================================
function MaroFFB:actionEventSplitterUp(actionName, keyStatus, arg3, arg4, arg5)
    if MaroFFBSettings ~= nil and not MaroFFBSettings.data.shifterEnabled then
        return
    end
    MaroFFB.splitterOffset = MaroFFB.splitterOffset + 6
    if MaroFFB.splitterOffset > 18 then
        MaroFFB.splitterOffset = 0
    end
    if MaroFFBSettings ~= nil then
        MaroFFBSettings.data.splitterOffset = MaroFFB.splitterOffset
    end
    MaroFFB.applyTargetGear(self)
end

function MaroFFB:actionEventSplitterDown(actionName, keyStatus, arg3, arg4, arg5)
    if MaroFFBSettings ~= nil and not MaroFFBSettings.data.shifterEnabled then
        return
    end
    MaroFFB.splitterOffset = MaroFFB.splitterOffset - 6
    if MaroFFB.splitterOffset < 0 then
        MaroFFB.splitterOffset = 18
    end
    if MaroFFBSettings ~= nil then
        MaroFFBSettings.data.splitterOffset = MaroFFB.splitterOffset
    end
    MaroFFB.applyTargetGear(self)
end

function MaroFFB:actionEventToggleMenu(actionName, keyStatus, arg3, arg4, arg5)
    MaroFFB.isMenuOpen = not MaroFFB.isMenuOpen
end

function MaroFFB:actionEventPhysicalGear(actionName, inputValue, gearIndex, isAnalog)
    if MaroFFBSettings ~= nil and not MaroFFBSettings.data.shifterEnabled then
        return
    end
    local previousGear = MaroFFB.currentPhysicalGear
    if inputValue > 0.5 then
        MaroFFB.currentPhysicalGear = gearIndex
    else
        if MaroFFB.currentPhysicalGear == gearIndex then
            MaroFFB.currentPhysicalGear = 0
        end
    end

    if MaroFFB.currentPhysicalGear ~= previousGear then
        MaroFFB.applyTargetGear(self)
    end
end

-- ==========================================
-- GEAR & DIRECTION RESOLVER (MANUAL + AUTOMATIC)
-- ==========================================
function MaroFFB.applyTargetGear(vehicle)
    if MaroFFBSettings ~= nil and not MaroFFBSettings.data.shifterEnabled then
        return
    end
    if vehicle == nil or vehicle.spec_motorized == nil then
        return
    end

    local motor = vehicle.spec_motorized.motor
    if motor == nil then
        return
    end

    local isAutomatic = false
    if vehicle.getGearShiftMode ~= nil and VehicleMotor ~= nil then
        isAutomatic = vehicle:getGearShiftMode() == VehicleMotor.SHIFT_MODE_AUTOMATIC
    end

    local physGear = MaroFFB.currentPhysicalGear

    if isAutomatic then
        if MaroFFBSettings ~= nil and not MaroFFBSettings.data.autoDnrEnabled then
            return
        end
        if physGear == 1 then
            if MaroFFBPort ~= nil and MaroFFBPort.setAutomaticDirection ~= nil then
                MaroFFBPort.setAutomaticDirection(vehicle, motor, 1)
            elseif vehicle.setDirectionChange ~= nil then
                vehicle:setDirectionChange(1)
            elseif motor.changeDirection ~= nil then
                motor:changeDirection(1)
            end
        elseif physGear == 2 then
            if motor.selectGear ~= nil then
                motor:selectGear(0, true)
            end
        elseif physGear == 3 then
            if MaroFFBPort ~= nil and MaroFFBPort.setAutomaticDirection ~= nil then
                MaroFFBPort.setAutomaticDirection(vehicle, motor, -1)
            elseif vehicle.setDirectionChange ~= nil then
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

        if MaroFFBPort ~= nil and MaroFFBPort.selectManualGear ~= nil then
            MaroFFBPort.selectManualGear(vehicle, motor, targetGear)
        else
            if motor.selectGear ~= nil then
                motor:selectGear(targetGear, targetGear ~= 0)
            end
            if MotorGearShiftEvent ~= nil and MotorGearShiftEvent.sendEvent ~= nil then
                MotorGearShiftEvent.sendEvent(vehicle, MotorGearShiftEvent.TYPE_SELECT_GEAR, targetGear)
            end
        end
    end
end

-- ==========================================
-- RADIO & MULTIPLAYER CHANNEL SYNCHRONIZATION
-- ==========================================
function MaroFFB.onChannelSyncReceived(channel, trackName, streamUrl, trackPositionSec, isPlaying, hostPlayerName)
    if channel ~= MaroFFB.currentChannel then
        return
    end

    local cleanTrack = trackName or ""
    if cleanTrack == "" and (streamUrl or "") ~= "" then
        cleanTrack = "YouTube Music"
    end
    MaroFFB.channelTrack = cleanTrack
    MaroFFB.channelStreamUrl = streamUrl or ""
    MaroFFB.channelPosSec = trackPositionSec or 0
    MaroFFB.channelIsPlaying = isPlaying and true or false
    MaroFFB.channelHostName = hostPlayerName or ""
    MaroFFB.channelLastUpdate = g_time or 0

    MaroFFB.updateInGameAudio()
end

function MaroFFB.updateInGameAudio()
    if not MaroFFB.channelIsPlaying or MaroFFB.channelStreamUrl == "" then
        if MaroFFB.streamSampleId ~= nil and stopStreamedSample ~= nil then
            stopStreamedSample(MaroFFB.streamSampleId)
        end
        return
    end

    if MaroFFB.currentPlayedUrl ~= MaroFFB.channelStreamUrl then
        MaroFFB.currentPlayedUrl = MaroFFB.channelStreamUrl
        if MaroFFB.streamSampleId ~= nil and stopStreamedSample ~= nil then
            stopStreamedSample(MaroFFB.streamSampleId)
            MaroFFB.streamSampleId = nil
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
            MaroFFB.removeFileSafe(p)

            if content ~= nil and content ~= "" then
                local ts = tonumber(content:match('"timestamp"%s*:%s*([%d%.]+)')) or 0
                if ts == 0 or ts > MaroFFB.lastCmdTimestamp then
                    if ts > 0 then
                        MaroFFB.lastCmdTimestamp = ts
                    end
                    local channel = content:match('"channel"%s*:%s*"([^"]*)"') or "1.00"
                    local track = content:match('"track"%s*:%s*"([^"]*)"') or ""
                    local url = content:match('"url"%s*:%s*"([^"]*)"') or ""
                    local pos = tonumber(content:match('"pos"%s*:%s*([%d%.]+)')) or 0
                    local playing = content:find('"playing"%s*:%s*true') ~= nil
                    local isHost = content:find('"isHost"%s*:%s*true') ~= nil
                    local sender = (g_currentMission ~= nil and g_currentMission.playerNickname) or "Host"

                    MaroFFB.currentChannel = channel
                    MaroFFB.isHost = isHost

                    -- Zaktualizuj lokalne channelTrack natychmiast (HUD hosta)
                    MaroFFB.onChannelSyncReceived(channel, track, url, pos, playing, sender)

                    -- Rozgłoś do klientów przez FS event
                    if isHost and MaroMusicSyncEvent ~= nil and MaroMusicSyncEvent.sendEvent ~= nil then
                        MaroMusicSyncEvent.sendEvent(channel, track, url, pos, playing, sender)
                    end
                end
                break
            end
        end
    end
end

-- ==========================================
-- AD EVENT HANDLER (MaroAdEvent callback)
-- ==========================================
function MaroFFB.onAdEvent(eventType, channel, byPlayer, durationMs, resumePosMs)
    if channel ~= MaroFFB.currentChannel then
        return
    end

    if eventType == 1 then  -- TYPE_PAUSE
        MaroFFB.adActive = true
        MaroFFB.adByPlayer = byPlayer or "?"
        MaroFFB.adDurationMs = durationMs or 30000
        MaroFFB.adStartTime = g_time or 0
        MaroFFB.channelIsPlaying = false

        -- Zatrzymaj lokalny stream audio
        if MaroFFB.streamSampleId ~= nil and stopStreamedSample ~= nil then
            stopStreamedSample(MaroFFB.streamSampleId)
        end

        -- Zapisz info do pliku radio_state dla GUI klienta
        MaroFFB.writeRadioState()

    elseif eventType == 2 then  -- TYPE_RESUME
        MaroFFB.adActive = false
        MaroFFB.channelPosSec = (resumePosMs or 0) / 1000.0
        MaroFFB.channelLastUpdate = g_time or 0
        MaroFFB.channelIsPlaying = true

        -- Wznów audio
        MaroFFB.updateInGameAudio()

        -- Zapisz info dla GUI
        MaroFFB.writeRadioState()
    end
end

-- ==========================================
-- RADIO STATE REPORTER (do GUI klienta, co 1s)
-- ==========================================
function MaroFFB.writeRadioState()
    local currentTrackPos = MaroFFB.channelPosSec
    if MaroFFB.channelIsPlaying and MaroFFB.channelLastUpdate > 0 and g_time ~= nil then
        currentTrackPos = currentTrackPos + ((g_time - MaroFFB.channelLastUpdate) / 1000.0)
    end

    local adInfo = ""
    if MaroFFB.adActive then
        local elapsed = ((g_time or 0) - MaroFFB.adStartTime)
        local remaining = math.max(0, MaroFFB.adDurationMs - elapsed)
        adInfo = string.format(
            ', "ad": true, "adBy": "%s", "adRemainingMs": %.0f',
            MaroFFB.escapeJson(MaroFFB.adByPlayer),
            remaining
        )
    else
        adInfo = ', "ad": false'
    end

    local jsonStr = string.format(
        '{"type": "radio_sync", "channel": "%s", "track": "%s", "url": "%s", "pos_ms": %.0f, "playing": %s, "host": "%s", "isHost": %s, "gtime": %d%s}',
        MaroFFB.escapeJson(MaroFFB.currentChannel),
        MaroFFB.escapeJson(MaroFFB.channelTrack),
        MaroFFB.escapeJson(MaroFFB.channelStreamUrl),
        currentTrackPos * 1000.0,
        tostring(MaroFFB.channelIsPlaying),
        MaroFFB.escapeJson(MaroFFB.channelHostName),
        tostring(MaroFFB.isHost),
        (g_time or 0),
        adInfo
    )

    local paths = {}
    if getUserProfileAppPath ~= nil then
        table.insert(paths, getUserProfileAppPath() .. "modSettings/maroffb_radio_state.json")
    end
    table.insert(paths, "Z:/dev/shm/maroffb_radio_state.json")

    for _, p in ipairs(paths) do
        local parent = p:match("^(.+)[/\\][^/\\]+$")
        if parent ~= nil and createFolder ~= nil then
            createFolder(parent)
        end
        local f = io.open(p, "w")
        if f ~= nil then
            f:write(jsonStr)
            f:close()
            break
        end
    end
end

function MaroFFB.readAppRadioCommand()
    local cmdPaths = {}
    if getUserProfileAppPath ~= nil then
        table.insert(cmdPaths, getUserProfileAppPath() .. "modSettings/maroffb_radio_cmd.json")
    end
    table.insert(cmdPaths, "Z:/dev/shm/maroffb_radio_cmd.json")

    for _, p in ipairs(cmdPaths) do
        local f = io.open(p, "r")
        if f ~= nil then
            local content = f:read("*all")
            f:close()
            MaroFFB.removeFileSafe(p)

            if content ~= nil and content ~= "" then
                local cmdType = content:match('"cmd"%s*:%s*"([^"]*)"') or ""

                if cmdType == "ad_start" then
                    -- GUI klienta wykrył reklamę
                    local duration = tonumber(content:match('"duration_ms"%s*:%s*([%d%.]+)')) or 30000
                    local channel = content:match('"channel"%s*:%s*"([^"]*)"') or MaroFFB.currentChannel
                    local sender = (g_currentMission ~= nil and g_currentMission.playerNickname) or "Gracz"
                    if MaroAdEvent ~= nil then
                        MaroAdEvent.sendPause(channel, sender, duration)
                    end

                elseif cmdType == "ad_resume" then
                    -- GUI hosta wysyła RESUME po reklamie
                    local resumePos = tonumber(content:match('"pos_ms"%s*:%s*([%d%.]+)')) or 0
                    local channel = content:match('"channel"%s*:%s*"([^"]*)"') or MaroFFB.currentChannel
                    if MaroAdEvent ~= nil then
                        MaroAdEvent.sendResume(channel, resumePos)
                    end

                elseif cmdType == "radio_state" then
                    -- Host GUI aktualizuje stan muzyki
                    local ts = tonumber(content:match('"timestamp"%s*:%s*([%d%.]+)')) or 0
                    if ts == 0 or ts > MaroFFB.lastRadioCmdTimestamp then
                        if ts > 0 then MaroFFB.lastRadioCmdTimestamp = ts end
                        local channel = content:match('"channel"%s*:%s*"([^"]*)"') or "1.00"
                        local track = content:match('"track"%s*:%s*"([^"]*)"') or ""
                        local url = content:match('"url"%s*:%s*"([^"]*)"') or ""
                        local pos = tonumber(content:match('"pos_ms"%s*:%s*([%d%.]+)')) or 0
                        local playing = content:find('"playing"%s*:%s*true') ~= nil
                        local isHost = content:find('"isHost"%s*:%s*true') ~= nil
                        local sender = (g_currentMission ~= nil and g_currentMission.playerNickname) or "Host"

                        MaroFFB.currentChannel = channel
                        MaroFFB.isHost = isHost

                        -- Zaktualizuj lokalne channelTrack natychmiast (HUD hosta)
                        MaroFFB.onChannelSyncReceived(channel, track, url, pos / 1000.0, playing, sender)

                        -- Rozgłoś do klientów przez FS event (sieć multiplayer)
                        if isHost and MaroMusicSyncEvent ~= nil and MaroMusicSyncEvent.sendEvent ~= nil then
                            MaroMusicSyncEvent.sendEvent(channel, track, url, pos / 1000.0, playing, sender)
                        end
                    end
                end
                break
            end
        end
    end
end

-- ==========================================
-- CHAT GRUPOWY & GOSPODARSTWA (FS22 & FS25)
-- ==========================================
MaroFFB.chatHistory = {}

function MaroFFB.getPlayerAndFarmInfo()
    local playerName = "Gracz"
    local farmId = 0
    local farmName = ""

    if g_currentMission ~= nil then
        if g_currentMission.playerNickname ~= nil and g_currentMission.playerNickname ~= "" then
            playerName = tostring(g_currentMission.playerNickname)
        end
        if g_currentMission.getFarmId ~= nil then
            farmId = tonumber(g_currentMission:getFarmId()) or 0
        elseif g_currentMission.player ~= nil and g_currentMission.player.farmId ~= nil then
            farmId = tonumber(g_currentMission.player.farmId) or 0
        end
        if g_farmManager ~= nil and g_farmManager.getFarmById ~= nil and farmId > 0 then
            local farm = g_farmManager:getFarmById(farmId)
            if farm ~= nil and farm.name ~= nil then
                farmName = tostring(farm.name)
            end
        end
    end
    return playerName, farmId, farmName
end

function MaroFFB.writeChatInbox()
    local items = {}
    for _, m in ipairs(MaroFFB.chatHistory) do
        table.insert(items, string.format(
            '{"scope":"%s","farmId":%d,"sender":"%s","farmName":"%s","text":"%s","ts":%d}',
            MaroFFB.escapeJson(m.scope),
            m.farmId or 0,
            MaroFFB.escapeJson(m.sender),
            MaroFFB.escapeJson(m.farmName),
            MaroFFB.escapeJson(m.text),
            m.ts or 0
        ))
    end
    local jsonStr = "[" .. table.concat(items, ",") .. "]"

    local paths = {}
    if getUserProfileAppPath ~= nil then
        table.insert(paths, getUserProfileAppPath() .. "modSettings/maroffb_chat_in.json")
    end
    table.insert(paths, "Z:/dev/shm/maroffb_chat_in.json")

    for _, p in ipairs(paths) do
        local parent = p:match("^(.+)[/\\][^/\\]+$")
        if parent ~= nil and createFolder ~= nil then
            createFolder(parent)
        end
        local f = io.open(p, "w")
        if f ~= nil then
            f:write(jsonStr)
            f:close()
        end
    end
end

function MaroFFB.onChatMessageReceived(scope, farmId, senderName, farmName, text)
    if (text or "") == "" then
        return
    end
    local _, myFarmId, _ = MaroFFB.getPlayerAndFarmInfo()
    if scope == "farm" and farmId ~= nil and farmId > 0 and myFarmId ~= farmId then
        return
    end

    table.insert(MaroFFB.chatHistory, {
        scope = scope or "group",
        farmId = farmId or 0,
        sender = senderName or "Gracz",
        farmName = farmName or "",
        text = text or "",
        ts = math.floor(g_time or 0),
    })
    if #MaroFFB.chatHistory > 50 then
        table.remove(MaroFFB.chatHistory, 1)
    end
    MaroFFB.writeChatInbox()
end

function MaroFFB.readAppChatCommand()
    local cmdPaths = {}
    if getUserProfileAppPath ~= nil then
        table.insert(cmdPaths, getUserProfileAppPath() .. "modSettings/maroffb_chat_out.json")
    end
    table.insert(cmdPaths, "Z:/dev/shm/maroffb_chat_out.json")

    for _, p in ipairs(cmdPaths) do
        local f = io.open(p, "r")
        if f ~= nil then
            local content = f:read("*all")
            f:close()
            MaroFFB.removeFileSafe(p)

            if content ~= nil and content ~= "" then
                local scope = content:match('"scope"%s*:%s*"([^"]*)"') or "group"
                local text = content:match('"text"%s*:%s*"([^"]*)"') or ""
                if text ~= "" and MaroChatEvent ~= nil and MaroChatEvent.sendEvent ~= nil then
                    local playerName, farmId, farmName = MaroFFB.getPlayerAndFarmInfo()
                    MaroChatEvent.sendEvent(scope, farmId, playerName, farmName, text)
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
    if self.isClient and g_currentMission ~= nil and g_currentMission.controlledVehicle == self then
        local currentTime = g_time or 0
        if currentTime - MaroFFB.lastTelemetryTime >= 20 then
            MaroFFB.lastTelemetryTime = currentTime
            if currentTime - MaroFFB.lastCmdReadTime >= 250 then
                MaroFFB.lastCmdReadTime = currentTime
                MaroFFB.readAppChannelCommand()
                MaroFFB.readAppRadioCommand()
                MaroFFB.readAppChatCommand()
            end
            if MaroFFBSettings == nil or MaroFFBSettings.data.telemetryEnabled then
                MaroFFB.exportTelemetry(self)
            end
            -- Co 1s wysyłaj stan radia do GUI klienta
            if currentTime - MaroFFB.lastRadioReportTime >= MaroFFB.radioReportInterval then
                MaroFFB.lastRadioReportTime = currentTime
                MaroFFB.writeRadioState()
            end
        end
    end
end

function MaroFFB.exportTelemetry(vehicle)
    if vehicle == nil or vehicle.spec_motorized == nil then
        return
    end

    local speed = vehicle.getLastSpeed ~= nil and vehicle:getLastSpeed() or 0
    local motor = vehicle.spec_motorized.motor
    local rpm = (motor ~= nil and motor.getLastMotorRpm ~= nil) and motor:getLastMotorRpm() or 0
    local gear = (motor ~= nil and motor.gear ~= nil) and motor.gear or 0
    local mass = vehicle.getTotalMass ~= nil and vehicle:getTotalMass() or 1.0
    local steer = vehicle.rotatedTime or 0

    local avgSlip = 0
    local wheelCount = 0
    if vehicle.getWheels ~= nil then
        for _, wheel in pairs(vehicle:getWheels()) do
            local slipVal = nil
            if MaroFFBPort ~= nil and MaroFFBPort.getWheelSlip ~= nil then
                slipVal = MaroFFBPort.getWheelSlip(wheel)
            elseif wheel.netInfo ~= nil and wheel.netInfo.slip ~= nil then
                slipVal = wheel.netInfo.slip
            elseif wheel.physics ~= nil and wheel.physics.slip ~= nil then
                slipVal = wheel.physics.slip
            end
            if slipVal ~= nil then
                avgSlip = avgSlip + math.abs(slipVal)
                wheelCount = wheelCount + 1
            end
        end
    end
    if wheelCount > 0 then
        avgSlip = avgSlip / wheelCount
    end

    local currentTrackPos = MaroFFB.channelPosSec
    if MaroFFB.channelIsPlaying and MaroFFB.channelLastUpdate > 0 and g_time ~= nil then
        currentTrackPos = currentTrackPos + ((g_time - MaroFFB.channelLastUpdate) / 1000.0)
    end

    local playerName, farmId, farmName = MaroFFB.getPlayerAndFarmInfo()
    local jsonStr = string.format(
        '{"proto": 2, "type": "telemetry", "ts": %d, "speed": %.2f, "rpm": %.0f, "gear": %d, "physGear": %d, "splitter": %d, "mass": %.1f, "slip": %.3f, "steer": %.3f, "time": %d, "game": "%s", "playerName": "%s", "farmId": %d, "farmName": "%s", "channel": "%s", "isHost": %s, "musicTrack": "%s", "musicUrl": "%s", "musicPos": %.1f, "musicPlaying": %s, "musicHost": "%s", "musicSender": "%s"}\n',
        (g_time or 0), speed, rpm, gear, MaroFFB.currentPhysicalGear, MaroFFB.splitterOffset, mass, avgSlip, steer, (g_time or 0),
        MaroFFB.escapeJson(MaroFFB.getGameVersion()),
        MaroFFB.escapeJson(playerName),
        farmId,
        MaroFFB.escapeJson(farmName),
        MaroFFB.escapeJson(MaroFFB.currentChannel),
        tostring(MaroFFB.isHost),
        MaroFFB.escapeJson(MaroFFB.channelTrack),
        MaroFFB.escapeJson(MaroFFB.channelStreamUrl),
        currentTrackPos,
        tostring(MaroFFB.channelIsPlaying),
        MaroFFB.escapeJson(MaroFFB.channelHostName),
        MaroFFB.escapeJson(MaroFFB.channelHostName)
    )

    if MaroFFB.resolvedTelemetryPath ~= nil then
        local f = io.open(MaroFFB.resolvedTelemetryPath, "w")
        if f ~= nil then
            f:write(jsonStr)
            f:close()
            return
        end
        MaroFFB.resolvedTelemetryPath = nil
    end

    local paths = {
        "Z:/dev/shm/maroffb_telemetry.json",
        "/dev/shm/maroffb_telemetry.json"
    }
    if getUserProfileAppPath ~= nil then
        local settingsDir = getUserProfileAppPath() .. "modSettings"
        if createFolder ~= nil then
            createFolder(settingsDir)
        end
        table.insert(paths, settingsDir .. "/maroffb_telemetry.json")
    end

    for _, path in ipairs(paths) do
        local f = io.open(path, "w")
        if f ~= nil then
            MaroFFB.resolvedTelemetryPath = path
            f:write(jsonStr)
            f:close()
            break
        end
    end
end

-- ==========================================
-- DRAW: HUD IN BOTTOM RIGHT CORNER & QUICK INFO
-- ==========================================
function MaroFFB.getTrackDisplay(maxLen)
    if MaroFFB.adActive then
        return "[REKLAMA - WYCISZONO]"
    end
    if MaroFFB.channelTrack == nil or MaroFFB.channelTrack == "" then
        return "Brak audycji"
    end
    local track = MaroFFB.channelTrack
    if maxLen ~= nil and string.len(track) > maxLen then
        track = string.sub(track, 1, maxLen - 3) .. "..."
    end
    local prefix = MaroFFB.channelIsPlaying and "> " or "|| "
    return prefix .. track
end

function MaroFFB:onDraw(dt)
    if not self.isClient or g_currentMission == nil then
        return
    end

    local vehicle = g_currentMission.controlledVehicle
    if vehicle ~= self or not vehicle:getIsSynchronized() then
        return
    end

    if MaroFFBSettings == nil or MaroFFBSettings.data.showHud then
        local hudText = string.format("+%d", MaroFFB.splitterOffset)
        local physText = MaroFFB.currentPhysicalGear > 0 and tostring(MaroFFB.currentPhysicalGear) or "N"
        local totalGear = MaroFFB.currentPhysicalGear > 0 and (MaroFFB.splitterOffset + MaroFFB.currentPhysicalGear) or 0
        local fullDisplay = string.format("Splitter: %s | Fiz: %s (Bieg %d)", hudText, physText, totalGear)

        local hudX = 0.982
        local gearY = 0.260
        local radioY = 0.286

        local trackDisplay = MaroFFB.getTrackDisplay(52)
        local radioText = string.format("[RADIO %s MHz] %s", MaroFFB.currentChannel, trackDisplay)
        if MaroFFB.isHost then
            radioText = radioText .. " (NADAJESZ)"
        end

        -- Cień pod tekstem dla czytelności nad prędkościomierzem
        setTextAlignment(RenderText.ALIGN_RIGHT)
        setTextBold(true)
        setTextColor(0.0, 0.0, 0.0, 0.75)
        renderText(hudX + 0.0012, gearY - 0.0015, 0.021, fullDisplay)
        renderText(hudX + 0.0012, radioY - 0.0015, 0.017, radioText)

        setTextColor(0.22, 0.74, 0.97, 1.0)
        renderText(hudX, gearY, 0.021, fullDisplay)

        setTextColor(0.94, 0.27, 0.27, 1.0)
        renderText(hudX, radioY, 0.017, radioText)

        setTextBold(false)
        setTextAlignment(RenderText.ALIGN_LEFT)
        setTextColor(1, 1, 1, 1)
    end

    if MaroFFB.isMenuOpen then
        MaroFFB.drawSettingsMenu()
    end
end

function MaroFFB.drawSettingsMenu()
    local x = 0.31
    local y = 0.27
    local w = 0.40
    local h = 0.45

    drawFilledRect(x, y, w, h, 0.07, 0.09, 0.13, 0.93)

    setTextColor(0.22, 0.74, 0.97, 1.0)
    setTextAlignment(RenderText.ALIGN_CENTER)
    renderText(x + w * 0.5, y + h - 0.038, 0.023, string.format("MaroFFB — Podgląd (%s)", MaroFFB.getGameVersion()))

    setTextColor(1, 1, 1, 1)
    setTextAlignment(RenderText.ALIGN_LEFT)
    local lineY = y + h - 0.085
    renderText(x + 0.02, lineY, 0.017, string.format("1. Splitter Offset: +%d (MARO_SHIFT_UP / DOWN)", MaroFFB.splitterOffset))
    lineY = lineY - 0.032
    renderText(x + 0.02, lineY, 0.017, string.format("2. Fizyczny Bieg Shiftera: %s", MaroFFB.currentPhysicalGear > 0 and tostring(MaroFFB.currentPhysicalGear) or "N (Luz)"))
    lineY = lineY - 0.032
    renderText(x + 0.02, lineY, 0.017, "3. Automatyk D/N/R: Bieg 1 = D, Bieg 2 = N, Bieg 3 = R")
    lineY = lineY - 0.032
    renderText(x + 0.02, lineY, 0.017, string.format("4. Kanał Radia FS: %s MHz (%s)", MaroFFB.currentChannel, MaroFFB.isHost and "HOST NADAJNIK" or "ODBIORNIK"))
    lineY = lineY - 0.030
    local trackDisplay = MaroFFB.getTrackDisplay(44)
    if MaroFFB.channelTrack ~= "" and not MaroFFB.adActive then
        setTextColor(0.29, 0.87, 0.50, 1.0)
    elseif MaroFFB.adActive then
        setTextColor(0.98, 0.75, 0.14, 1.0)
    else
        setTextColor(0.58, 0.64, 0.72, 1.0)
    end
    renderText(x + 0.035, lineY, 0.016, string.format("Teraz gra: %s", trackDisplay))
    if MaroFFB.channelHostName ~= "" and not MaroFFB.isHost then
        lineY = lineY - 0.026
        setTextColor(0.75, 0.80, 0.86, 1.0)
        renderText(x + 0.035, lineY, 0.015, string.format("Nadawca: %s", MaroFFB.channelHostName))
    end
    setTextColor(1, 1, 1, 1)
    lineY = lineY - 0.036
    renderText(x + 0.02, lineY, 0.017, "5. Pełne ustawienia moda: ESC -> Ustawienia -> MaroFFB")
    lineY = lineY - 0.048
    setTextColor(0.58, 0.64, 0.72, 1.0)
    renderText(x + 0.02, lineY, 0.015, "Wcisnij [Ctrl + /], aby zamknac ten podglad.")

    setTextColor(1, 1, 1, 1)
    setTextAlignment(RenderText.ALIGN_LEFT)
end
