--
-- maroFfbPort.lua (Farming Simulator 25 Port)
-- Version-specific adapters for FS25 vehicle types, physics, and ESC Settings tab
--

MaroFFBPort = {}
MaroFFBPort.GAME_NAME = "FS25"
MaroFFBPort.MOD_DESC_VERSION = 92

function MaroFFBPort.registerSpecializations(specName)
    local function inject(manager)
        if manager == nil or manager.types == nil then
            return
        end
        for typeName, typeEntry in pairs(manager.types) do
            if SpecializationUtil.hasSpecialization(Drivable, typeEntry.specializations)
                and SpecializationUtil.hasSpecialization(Enterable, typeEntry.specializations)
                and SpecializationUtil.hasSpecialization(Motorized, typeEntry.specializations)
                and not SpecializationUtil.hasSpecialization(Locomotive, typeEntry.specializations)
            then
                manager:addSpecialization(typeName, specName)
            end
        end
    end

    if TypeManager ~= nil and TypeManager.validateTypes ~= nil then
        TypeManager.validateTypes = Utils.appendedFunction(TypeManager.validateTypes, function(self)
            if self.typeName == "vehicle" then
                inject(self)
            end
        end)
    elseif g_vehicleTypeManager ~= nil and g_vehicleTypeManager.types ~= nil then
        inject(g_vehicleTypeManager)
    end
end

function MaroFFBPort.getWheelSlip(wheel)
    -- W FS25 dane fizyczne kół (w tym poślizg) przeniesiono do wheel.physics
    if wheel ~= nil and wheel.physics ~= nil and wheel.physics.slip ~= nil then
        return wheel.physics.slip
    end
    if wheel ~= nil and wheel.netInfo ~= nil and wheel.netInfo.slip ~= nil then
        return wheel.netInfo.slip
    end
    return nil
end

function MaroFFBPort.setAutomaticDirection(vehicle, motor, dir)
    if vehicle.setDirectionChange ~= nil then
        vehicle:setDirectionChange(dir)
    elseif vehicle.changeDirection ~= nil then
        vehicle:changeDirection(dir)
    elseif motor ~= nil and motor.changeDirection ~= nil then
        motor:changeDirection(dir)
    end
end

function MaroFFBPort.selectManualGear(vehicle, motor, targetGear)
    if motor ~= nil and motor.selectGear ~= nil then
        motor:selectGear(targetGear, targetGear ~= 0)
    end
    if MotorGearShiftEvent ~= nil and MotorGearShiftEvent.sendEvent ~= nil then
        MotorGearShiftEvent.sendEvent(vehicle, MotorGearShiftEvent.TYPE_SELECT_GEAR, targetGear)
    end
end

function MaroFFBPort.getSettingsFilePath()
    if getUserProfileAppPath ~= nil then
        return getUserProfileAppPath() .. "modSettings/maroFfb.xml"
    end
    return nil
end

function MaroFFBPort.hookEscSettingsMenu(onOpenFn)
    -- W FS25 ustawienia gry pod ESC znajdują się w InGameMenuSettingsFrame
    if InGameMenuSettingsFrame ~= nil and InGameMenuSettingsFrame.onFrameOpen ~= nil then
        InGameMenuSettingsFrame.onFrameOpen = Utils.appendedFunction(
            InGameMenuSettingsFrame.onFrameOpen,
            function(frame)
                onOpenFn(frame)
            end
        )
    elseif InGameMenuGeneralSettingsFrame ~= nil and InGameMenuGeneralSettingsFrame.onFrameOpen ~= nil then
        InGameMenuGeneralSettingsFrame.onFrameOpen = Utils.appendedFunction(
            InGameMenuGeneralSettingsFrame.onFrameOpen,
            function(frame)
                onOpenFn(frame)
            end
        )
    end
end

function MaroFFBPort.findSettingsContainerAndTemplates(frame)
    if frame == nil then
        return nil, nil, nil, nil
    end

    local container = frame.generalSettingsLayout or frame.gameSettingsLayout or frame.boxLayout or frame.scrollingLayout
    if container == nil or container.elements == nil then
        return nil, nil, nil, nil
    end

    local headerTpl = nil
    local binaryTpl = frame.checkUseEasyArmControl or frame.checkShowHelpIcons
    local multiTpl = frame.multiTimeScale or frame.multiAutoSaveInterval

    for _, el in ipairs(container.elements) do
        if headerTpl == nil and el.profile ~= nil and tostring(el.profile):find("SectionHeader") then
            headerTpl = el
        elseif headerTpl == nil and el.profile ~= nil and tostring(el.profile):find("settingsSectionHeader") then
            headerTpl = el
        end
        if binaryTpl == nil and BinaryOptionElement ~= nil and el:isa(BinaryOptionElement) then
            binaryTpl = el
        elseif binaryTpl == nil and CheckedOptionElement ~= nil and el:isa(CheckedOptionElement) then
            binaryTpl = el
        end
        if multiTpl == nil and MultiTextOptionElement ~= nil and el:isa(MultiTextOptionElement) then
            multiTpl = el
        end
    end

    return container, headerTpl, binaryTpl, multiTpl
end
