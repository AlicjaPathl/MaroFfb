--
-- maroFfbRegister.lua
-- Shared specialization & ESC menu registration (FS22 & FS25)
--

local modName = g_currentModName
local specName = modName .. ".MaroFFB"

print(string.format("MaroFFB (%s) -- Registering Specialization", (MaroFFBPort and MaroFFBPort.GAME_NAME) or "FS"))

if g_specializationManager:getSpecializationByName(specName) == nil and g_specializationManager:getSpecializationByName("MaroFFB") == nil then
    g_specializationManager:addSpecialization("MaroFFB", "MaroFFB", g_currentModDirectory .. "scripts/maroFfb.lua", nil)
end

if MaroFFBPort ~= nil and MaroFFBPort.registerSpecializations ~= nil then
    MaroFFBPort.registerSpecializations(specName)
end

if MaroFFBSettings ~= nil then
    MaroFFBSettings.load()
    MaroFFBSettings.setupEscMenu()
end
