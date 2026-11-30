--
-- MaroChatEvent.lua
-- Shared multiplayer group & farm chat event (FS22 & FS25)
--

MaroChatEvent = {}
local MaroChatEvent_mt = Class(MaroChatEvent, Event)

InitEventClass(MaroChatEvent, "MaroChatEvent")

function MaroChatEvent.emptyNew()
    local self = Event.new(MaroChatEvent_mt)
    return self
end

function MaroChatEvent.new(scope, farmId, senderName, farmName, text)
    local self = MaroChatEvent.emptyNew()
    self.scope = scope or "group"
    self.farmId = farmId or 0
    self.senderName = senderName or "Gracz"
    self.farmName = farmName or ""
    self.text = text or ""
    return self
end

function MaroChatEvent:readStream(streamId, connection)
    self.scope = streamReadString(streamId)
    self.farmId = streamReadUInt8(streamId)
    self.senderName = streamReadString(streamId)
    self.farmName = streamReadString(streamId)
    self.text = streamReadString(streamId)
    self:run(connection)
end

function MaroChatEvent:writeStream(streamId, connection)
    streamWriteString(streamId, self.scope or "group")
    streamWriteUInt8(streamId, math.max(0, math.min(255, tonumber(self.farmId) or 0)))
    streamWriteString(streamId, self.senderName or "Gracz")
    streamWriteString(streamId, self.farmName or "")
    streamWriteString(streamId, self.text or "")
end

function MaroChatEvent:run(connection)
    if not connection:getIsServer() and g_server ~= nil then
        g_server:broadcastEvent(
            MaroChatEvent.new(self.scope, self.farmId, self.senderName, self.farmName, self.text),
            nil,
            connection
        )
    end

    if MaroFFB ~= nil and MaroFFB.onChatMessageReceived ~= nil then
        MaroFFB.onChatMessageReceived(self.scope, self.farmId, self.senderName, self.farmName, self.text)
    end
end

function MaroChatEvent.sendEvent(scope, farmId, senderName, farmName, text)
    local evt = MaroChatEvent.new(scope, farmId, senderName, farmName, text)
    if g_server ~= nil then
        g_server:broadcastEvent(evt)
    elseif g_client ~= nil then
        g_client:getServerConnection():sendEvent(evt)
    end

    if MaroFFB ~= nil and MaroFFB.onChatMessageReceived ~= nil then
        MaroFFB.onChatMessageReceived(scope, farmId, senderName, farmName, text)
    end
end
