--
-- MaroMusicSyncEvent.lua
-- Shared multiplayer radio channel sync event (FS22 & FS25)
--

MaroMusicSyncEvent = {}
local MaroMusicSyncEvent_mt = Class(MaroMusicSyncEvent, Event)

InitEventClass(MaroMusicSyncEvent, "MaroMusicSyncEvent")

function MaroMusicSyncEvent.emptyNew()
    local self = Event.new(MaroMusicSyncEvent_mt)
    return self
end

function MaroMusicSyncEvent.new(channel, trackName, streamUrl, trackPositionSec, isPlaying, hostPlayerName)
    local self = MaroMusicSyncEvent.emptyNew()
    self.channel = channel or "1.00"
    self.trackName = trackName or ""
    self.streamUrl = streamUrl or ""
    self.trackPositionSec = trackPositionSec or 0
    self.isPlaying = isPlaying and true or false
    self.hostPlayerName = hostPlayerName or ""
    return self
end

function MaroMusicSyncEvent:readStream(streamId, connection)
    self.channel = streamReadString(streamId)
    self.trackName = streamReadString(streamId)
    self.streamUrl = streamReadString(streamId)
    self.trackPositionSec = streamReadFloat32(streamId)
    self.isPlaying = streamReadBool(streamId)
    self.hostPlayerName = streamReadString(streamId)
    self:run(connection)
end

function MaroMusicSyncEvent:writeStream(streamId, connection)
    streamWriteString(streamId, self.channel or "1.00")
    streamWriteString(streamId, self.trackName or "")
    streamWriteString(streamId, self.streamUrl or "")
    streamWriteFloat32(streamId, self.trackPositionSec or 0)
    streamWriteBool(streamId, self.isPlaying and true or false)
    streamWriteString(streamId, self.hostPlayerName or "")
end

function MaroMusicSyncEvent:run(connection)
    if not connection:getIsServer() and g_server ~= nil then
        g_server:broadcastEvent(
            MaroMusicSyncEvent.new(self.channel, self.trackName, self.streamUrl, self.trackPositionSec, self.isPlaying, self.hostPlayerName),
            nil,
            connection
        )
    end

    if MaroFFB ~= nil then
        MaroFFB.onChannelSyncReceived(self.channel, self.trackName, self.streamUrl, self.trackPositionSec, self.isPlaying, self.hostPlayerName)
    end
end

function MaroMusicSyncEvent.sendEvent(channel, trackName, streamUrl, trackPositionSec, isPlaying, hostPlayerName)
    if g_server ~= nil then
        g_server:broadcastEvent(
            MaroMusicSyncEvent.new(channel, trackName, streamUrl, trackPositionSec, isPlaying, hostPlayerName)
        )
    elseif g_client ~= nil then
        g_client:getServerConnection():sendEvent(
            MaroMusicSyncEvent.new(channel, trackName, streamUrl, trackPositionSec, isPlaying, hostPlayerName)
        )
    end

    if MaroFFB ~= nil then
        MaroFFB.onChannelSyncReceived(channel, trackName, streamUrl, trackPositionSec, isPlaying, hostPlayerName)
    end
end
