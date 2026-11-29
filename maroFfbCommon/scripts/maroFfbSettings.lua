--
-- maroFfbSettings.lua
-- Shared mod settings state, XML persistence, and ESC-menu settings integration (FS22 & FS25)
--

MaroFFBSettings = {}

MaroFFBSettings.SPLITTER_VALUES = { 0, 6, 12, 18 }
MaroFFBSettings.SPLITTER_TEXTS = { "+0", "+6", "+12", "+18" }
MaroFFBSettings.CHANNEL_VALUES = { "1.00", "1.50", "2.00", "2.50", "3.00" }

MaroFFBSettings.data = {
    shifterEnabled = true,
    autoDnrEnabled = true,
    telemetryEnabled = true,
    showHud = true,
    splitterOffset = 0,
    channel = "1.00",
    isHost = false,
}

MaroFFBSettings.uiControls = {}
MaroFFBSettings.isInjected = false
MaroFFBSettings.isHooked = false

local function getTextSafe(key, fallback)
    if g_i18n ~= nil and g_i18n.hasText ~= nil and g_i18n:hasText(key) then
        return g_i18n:getText(key)
    end
    if g_i18n ~= nil and g_i18n.getText ~= nil then
        local val = g_i18n:getText(key)
        if val ~= nil and val ~= "" and val:sub(1, 8) ~= "Missing " then
            return val
        end
    end
    return fallback
end

function MaroFFBSettings.getSettingsFilePath()
    if MaroFFBPort ~= nil and MaroFFBPort.getSettingsFilePath ~= nil then
        return MaroFFBPort.getSettingsFilePath()
    end
    if getUserProfileAppPath ~= nil then
        return getUserProfileAppPath() .. "modSettings/maroFfb.xml"
    end
    return nil
end

function MaroFFBSettings.load()
    local path = MaroFFBSettings.getSettingsFilePath()
    if path == nil or fileExists == nil or not fileExists(path) then
        MaroFFBSettings.applyToMod()
        return
    end

    if loadXMLFile == nil then
        MaroFFBSettings.applyToMod()
        return
    end

    local xmlFile = loadXMLFile("MaroFFBSettingsXML", path)
    if xmlFile ~= nil and xmlFile ~= 0 then
        if getXMLBool ~= nil then
            local b = getXMLBool(xmlFile, "maroFfb.shifter#enabled")
            if b ~= nil then MaroFFBSettings.data.shifterEnabled = b end
            b = getXMLBool(xmlFile, "maroFfb.shifter#autoDnr")
            if b ~= nil then MaroFFBSettings.data.autoDnrEnabled = b end
            b = getXMLBool(xmlFile, "maroFfb.telemetry#enabled")
            if b ~= nil then MaroFFBSettings.data.telemetryEnabled = b end
            b = getXMLBool(xmlFile, "maroFfb.hud#enabled")
            if b ~= nil then MaroFFBSettings.data.showHud = b end
            b = getXMLBool(xmlFile, "maroFfb.radio#isHost")
            if b ~= nil then MaroFFBSettings.data.isHost = b end
        end
        if getXMLInt ~= nil then
            local offset = getXMLInt(xmlFile, "maroFfb.shifter#splitterOffset")
            if offset ~= nil and (offset == 0 or offset == 6 or offset == 12 or offset == 18) then
                MaroFFBSettings.data.splitterOffset = offset
            end
        end
        if getXMLString ~= nil then
            local ch = getXMLString(xmlFile, "maroFfb.radio#channel")
            if ch ~= nil and ch ~= "" then
                MaroFFBSettings.data.channel = ch
            end
        end
        if delete ~= nil then
            delete(xmlFile)
        end
    end

    MaroFFBSettings.applyToMod()
end

function MaroFFBSettings.save()
    local path = MaroFFBSettings.getSettingsFilePath()
    if path == nil or createXMLFile == nil or saveXMLFile == nil then
        return
    end

    if getUserProfileAppPath ~= nil and createFolder ~= nil then
        createFolder(getUserProfileAppPath() .. "modSettings")
    end

    local xmlFile = createXMLFile("MaroFFBSettingsXML", path, "maroFfb")
    if xmlFile ~= nil and xmlFile ~= 0 then
        if setXMLBool ~= nil then
            setXMLBool(xmlFile, "maroFfb.shifter#enabled", MaroFFBSettings.data.shifterEnabled)
            setXMLBool(xmlFile, "maroFfb.shifter#autoDnr", MaroFFBSettings.data.autoDnrEnabled)
            setXMLBool(xmlFile, "maroFfb.telemetry#enabled", MaroFFBSettings.data.telemetryEnabled)
            setXMLBool(xmlFile, "maroFfb.hud#enabled", MaroFFBSettings.data.showHud)
            setXMLBool(xmlFile, "maroFfb.radio#isHost", MaroFFBSettings.data.isHost)
        end
        if setXMLInt ~= nil then
            setXMLInt(xmlFile, "maroFfb.shifter#splitterOffset", MaroFFBSettings.data.splitterOffset)
        end
        if setXMLString ~= nil then
            setXMLString(xmlFile, "maroFfb.radio#channel", MaroFFBSettings.data.channel)
        end
        saveXMLFile(xmlFile)
        if delete ~= nil then
            delete(xmlFile)
        end
    end
end

function MaroFFBSettings.applyToMod()
    if MaroFFB == nil then
        return
    end
    MaroFFB.splitterOffset = MaroFFBSettings.data.splitterOffset
    MaroFFB.currentChannel = MaroFFBSettings.data.channel
    MaroFFB.isHost = MaroFFBSettings.data.isHost
end

function MaroFFBSettings.syncFromMod()
    if MaroFFB == nil then
        return
    end
    MaroFFBSettings.data.splitterOffset = MaroFFB.splitterOffset or 0
    MaroFFBSettings.data.channel = MaroFFB.currentChannel or "1.00"
    MaroFFBSettings.data.isHost = MaroFFB.isHost and true or false
end

local function findIndexByValue(list, val, defaultIdx)
    for idx, item in ipairs(list) do
        if item == val then
            return idx
        end
    end
    return defaultIdx or 1
end

function MaroFFBSettings.refreshGuiControls()
    MaroFFBSettings.syncFromMod()
    local c = MaroFFBSettings.uiControls
    if c.shifter ~= nil and c.shifter.setIsChecked ~= nil then
        c.shifter:setIsChecked(MaroFFBSettings.data.shifterEnabled)
    end
    if c.autoDnr ~= nil and c.autoDnr.setIsChecked ~= nil then
        c.autoDnr:setIsChecked(MaroFFBSettings.data.autoDnrEnabled)
    end
    if c.splitter ~= nil and c.splitter.setState ~= nil then
        c.splitter:setState(findIndexByValue(MaroFFBSettings.SPLITTER_VALUES, MaroFFBSettings.data.splitterOffset, 1))
    end
    if c.telemetry ~= nil and c.telemetry.setIsChecked ~= nil then
        c.telemetry:setIsChecked(MaroFFBSettings.data.telemetryEnabled)
    end
    if c.hud ~= nil and c.hud.setIsChecked ~= nil then
        c.hud:setIsChecked(MaroFFBSettings.data.showHud)
    end
    if c.channel ~= nil and c.channel.setState ~= nil then
        c.channel:setState(findIndexByValue(MaroFFBSettings.CHANNEL_VALUES, MaroFFBSettings.data.channel, 1))
    end
    if c.radioRole ~= nil and c.radioRole.setState ~= nil then
        c.radioRole:setState(MaroFFBSettings.data.isHost and 2 or 1)
    end
end

local function isCheckedState(state)
    if CheckedOptionElement ~= nil and CheckedOptionElement.STATE_CHECKED ~= nil and state == CheckedOptionElement.STATE_CHECKED then
        return true
    end
    if BinaryOptionElement ~= nil and BinaryOptionElement.STATE_RIGHT ~= nil and state == BinaryOptionElement.STATE_RIGHT then
        return true
    end
    return state == 2 or state == true
end

local function configureOptionElement(elem, titleText, tooltipText, textsTable, callbackFn)
    if elem == nil then
        return nil
    end

    elem.id = nil

    -- Ustawienie etykiety oraz podpowiedzi (działa w FS22 i FS25)
    for _, child in ipairs(elem.elements or {}) do
        if child.setText ~= nil and child.profile ~= nil then
            local p = tostring(child.profile)
            if p:find("Title") or p:find("Header") or child.name == "title" then
                child:setText(titleText)
            elseif p:find("ToolTip") or child.name == "toolTipText" then
                child:setText(tooltipText)
            end
        end
    end

    if elem.labelElement ~= nil and elem.labelElement.setText ~= nil then
        elem.labelElement:setText(titleText)
    end
    if elem.toolTipText ~= nil then
        elem.toolTipText = tooltipText
    end
    if elem.setTexts ~= nil and textsTable ~= nil then
        elem:setTexts(textsTable)
    end

    elem.onClickCallback = callbackFn
    elem.target = MaroFFBSettings
    return elem
end

function MaroFFBSettings.injectIntoFrame(frame)
    if frame == nil or MaroFFBPort == nil then
        return
    end
    if frame.maroFfbInjected then
        MaroFFBSettings.refreshGuiControls()
        return
    end

    local container, headerTpl, binaryTpl, multiTpl = MaroFFBPort.findSettingsContainerAndTemplates(frame)
    if container == nil then
        return
    end

    -- Nagłówek sekcji MaroFFB w zakładce ustawień pod ESC
    if headerTpl ~= nil and headerTpl.clone ~= nil then
        local hdr = headerTpl:clone(container)
        if hdr ~= nil then
            hdr.id = nil
            if hdr.setText ~= nil then
                hdr:setText(getTextSafe("maroffb_settings_header", "MaroFFB — Shifter, Telemetria & Radio"))
            end
        end
    end

    -- Opcje binarne i wielowyborowe
    if binaryTpl ~= nil and binaryTpl.clone ~= nil then
        local elShifter = binaryTpl:clone(container)
        MaroFFBSettings.uiControls.shifter = configureOptionElement(
            elShifter,
            getTextSafe("maroffb_opt_shifter_title", "Fizyczny Shifter i Splitter"),
            getTextSafe("maroffb_opt_shifter_tooltip", "Włącza fizyczny shifter i zakresy splittera."),
            nil,
            function(_, state)
                MaroFFBSettings.data.shifterEnabled = isCheckedState(state)
                MaroFFBSettings.save()
            end
        )

        local elAutoDnr = binaryTpl:clone(container)
        MaroFFBSettings.uiControls.autoDnr = configureOptionElement(
            elAutoDnr,
            getTextSafe("maroffb_opt_auto_dnr_title", "Tryb Automatu D / N / R"),
            getTextSafe("maroffb_opt_auto_dnr_tooltip", "Bieg 1 = D, Bieg 2 = N, Bieg 3 = R w automacie."),
            nil,
            function(_, state)
                MaroFFBSettings.data.autoDnrEnabled = isCheckedState(state)
                MaroFFBSettings.save()
            end
        )
    end

    if multiTpl ~= nil and multiTpl.clone ~= nil then
        local elSplitter = multiTpl:clone(container)
        MaroFFBSettings.uiControls.splitter = configureOptionElement(
            elSplitter,
            getTextSafe("maroffb_opt_splitter_title", "Zakres Splittera"),
            getTextSafe("maroffb_opt_splitter_tooltip", "Zakres biegów shiftera (+0, +6, +12, +18)."),
            MaroFFBSettings.SPLITTER_TEXTS,
            function(_, state)
                local val = MaroFFBSettings.SPLITTER_VALUES[state] or 0
                MaroFFBSettings.data.splitterOffset = val
                MaroFFBSettings.applyToMod()
                MaroFFBSettings.save()
            end
        )
    end

    if binaryTpl ~= nil and binaryTpl.clone ~= nil then
        local elTelemetry = binaryTpl:clone(container)
        MaroFFBSettings.uiControls.telemetry = configureOptionElement(
            elTelemetry,
            getTextSafe("maroffb_opt_telemetry_title", "Mostek Telemetrii FFB (< 1 ms)"),
            getTextSafe("maroffb_opt_telemetry_tooltip", "Eksport danych FFB do MaroFFB Studio."),
            nil,
            function(_, state)
                MaroFFBSettings.data.telemetryEnabled = isCheckedState(state)
                MaroFFBSettings.save()
            end
        )

        local elHud = binaryTpl:clone(container)
        MaroFFBSettings.uiControls.hud = configureOptionElement(
            elHud,
            getTextSafe("maroffb_opt_hud_title", "Wskaźnik HUD w grze"),
            getTextSafe("maroffb_opt_hud_tooltip", "Wyświetla stan splittera i radia na ekranie."),
            nil,
            function(_, state)
                MaroFFBSettings.data.showHud = isCheckedState(state)
                MaroFFBSettings.save()
            end
        )
    end

    if multiTpl ~= nil and multiTpl.clone ~= nil then
        local elChannel = multiTpl:clone(container)
        local chLabels = {}
        for _, ch in ipairs(MaroFFBSettings.CHANNEL_VALUES) do
            table.insert(chLabels, ch .. " MHz")
        end
        MaroFFBSettings.uiControls.channel = configureOptionElement(
            elChannel,
            getTextSafe("maroffb_opt_channel_title", "Częstotliwość Kanału Radia"),
            getTextSafe("maroffb_opt_channel_tooltip", "Kanał radia multiplayer synchronizowany z YT Music."),
            chLabels,
            function(_, state)
                local ch = MaroFFBSettings.CHANNEL_VALUES[state] or "1.00"
                MaroFFBSettings.data.channel = ch
                MaroFFBSettings.applyToMod()
                MaroFFBSettings.save()
            end
        )

        local elRole = multiTpl:clone(container)
        MaroFFBSettings.uiControls.radioRole = configureOptionElement(
            elRole,
            getTextSafe("maroffb_opt_radio_role_title", "Rola Radia (Nadajnik / Odbiornik)"),
            getTextSafe("maroffb_opt_radio_role_tooltip", "Wybierz czy nadajesz czy słuchasz kanału."),
            {
                getTextSafe("maroffb_role_listener", "Odbiornik"),
                getTextSafe("maroffb_role_host", "Nadajnik (Host)"),
            },
            function(_, state)
                MaroFFBSettings.data.isHost = (state == 2)
                MaroFFBSettings.applyToMod()
                MaroFFBSettings.save()
            end
        )
    end

    if container.invalidateLayout ~= nil then
        container:invalidateLayout()
    end
    if frame.updateAlternatingButtons ~= nil then
        frame:updateAlternatingButtons()
    end

    frame.maroFfbInjected = true
    MaroFFBSettings.isInjected = true
    MaroFFBSettings.refreshGuiControls()
end

function MaroFFBSettings.setupEscMenu()
    if MaroFFBSettings.isHooked or MaroFFBPort == nil then
        return
    end
    MaroFFBSettings.isHooked = true
    MaroFFBPort.hookEscSettingsMenu(function(frame)
        MaroFFBSettings.injectIntoFrame(frame)
    end)
end
