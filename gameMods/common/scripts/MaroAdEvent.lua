--
-- MaroAdEvent.lua
-- Zdarzenie multiplayer dla koordynacji pauzy reklamowej MaroRadio.
-- Rozgłaszane przez FS22/FS25 serwer do wszystkich graczy.
--

MaroAdEvent = {}
local MaroAdEvent_mt = Class(MaroAdEvent, Event)

InitEventClass(MaroAdEvent, "MaroAdEvent")

-- Typy zdarzeń
MaroAdEvent.TYPE_PAUSE  = 1   -- reklama zaczęła się u gracza X — wszyscy pauzują
MaroAdEvent.TYPE_RESUME = 2   -- reklama skończyła — wszyscy wznawiają od pos_ms

function MaroAdEvent.emptyNew()
    local self = Event.new(MaroAdEvent_mt)
    return self
end

function MaroAdEvent.new(eventType, channel, byPlayer, durationMs, resumePosMs)
    local self = MaroAdEvent.emptyNew()
    self.eventType    = eventType or MaroAdEvent.TYPE_PAUSE
    self.channel      = channel or "1.00"
    self.byPlayer     = byPlayer or ""
    self.durationMs   = durationMs or 30000
    self.resumePosMs  = resumePosMs or 0
    return self
end

function MaroAdEvent:readStream(streamId, connection)
    self.eventType   = streamReadUInt8(streamId)
    self.channel     = streamReadString(streamId)
    self.byPlayer    = streamReadString(streamId)
    self.durationMs  = streamReadFloat32(streamId)
    self.resumePosMs = streamReadFloat32(streamId)
    self:run(connection)
end

function MaroAdEvent:writeStream(streamId, connection)
    streamWriteUInt8(streamId, self.eventType or MaroAdEvent.TYPE_PAUSE)
    streamWriteString(streamId, self.channel or "1.00")
    streamWriteString(streamId, self.byPlayer or "")
    streamWriteFloat32(streamId, self.durationMs or 30000)
    streamWriteFloat32(streamId, self.resumePosMs or 0)
end

function MaroAdEvent:run(connection)
    -- Serwer rozgłasza dalej
    if not connection:getIsServer() and g_server ~= nil then
        g_server:broadcastEvent(
            MaroAdEvent.new(self.eventType, self.channel, self.byPlayer, self.durationMs, self.resumePosMs),
            nil,
            connection
        )
    end

    -- Przekaż do MaroFFB
    if MaroFFB ~= nil then
        MaroFFB.onAdEvent(self.eventType, self.channel, self.byPlayer, self.durationMs, self.resumePosMs)
    end
end

--- Wysyłanie zdarzenia PAUZY (klient wykrył reklamę)
function MaroAdEvent.sendPause(channel, byPlayer, durationMs)
    local evt = MaroAdEvent.new(MaroAdEvent.TYPE_PAUSE, channel, byPlayer, durationMs, 0)
    if g_server ~= nil then
        g_server:broadcastEvent(evt)
    elseif g_client ~= nil then
        g_client:getServerConnection():sendEvent(evt)
    end
    -- Lokalnie też
    if MaroFFB ~= nil then
        MaroFFB.onAdEvent(MaroAdEvent.TYPE_PAUSE, channel, byPlayer, durationMs, 0)
    end
end

--- Wysyłanie zdarzenia WZNOWIENIA (host decyduje kiedy wznawiać)
function MaroAdEvent.sendResume(channel, resumePosMs)
    local evt = MaroAdEvent.new(MaroAdEvent.TYPE_RESUME, channel, "", 0, resumePosMs)
    if g_server ~= nil then
        g_server:broadcastEvent(evt)
    elseif g_client ~= nil then
        g_client:getServerConnection():sendEvent(evt)
    end
    -- Lokalnie też
    if MaroFFB ~= nil then
        MaroFFB.onAdEvent(MaroAdEvent.TYPE_RESUME, channel, "", 0, resumePosMs)
    end
end

