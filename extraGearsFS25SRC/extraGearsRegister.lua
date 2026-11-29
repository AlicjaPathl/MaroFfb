--
-- Extra Gears for FS 25
--
-- BarryCarlyon
--

local modName = g_currentModName
local specName = modName .. ".ExtraGears"

print("ExtraGears -- Registering Specialization");
if g_specializationManager:getSpecializationByName(specName) == nil and g_specializationManager:getSpecializationByName("ExtraGears") == nil then
    g_specializationManager:addSpecialization("ExtraGears", "ExtraGears", g_currentModDirectory .. "extraGears.lua", nil)
end

local function injectSpecialization(manager)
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

