--
-- maroFfbRegister.lua
-- Registers MaroFFB specialization into vehicle types in Farming Simulator 22
--

local modName = g_currentModName
local specName = modName .. ".MaroFFB"

print("MaroFFB (FS22) -- Registering Specialization");
if g_specializationManager:getSpecializationByName(specName) == nil and g_specializationManager:getSpecializationByName("MaroFFB") == nil then
    g_specializationManager:addSpecialization("MaroFFB", "MaroFFB", g_currentModDirectory .. "scripts/maroFfb.lua", nil)
end

-- Compatibility for both early and late FS22 patches (TypeManager and g_vehicleTypeManager)
local function injectSpecialization(manager)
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
            injectSpecialization(self)
        end
    end)
else
    if g_vehicleTypeManager ~= nil and g_vehicleTypeManager.types ~= nil then
        injectSpecialization(g_vehicleTypeManager)
    end
end
