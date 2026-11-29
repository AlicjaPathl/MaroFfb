--
-- MaroMusicSyncEvent.lua
-- Synchronizes music track name, YouTube URL, playback timestamp, and play state across multiplayer clients in FS22/FS25
--

MaroMusicSyncEvent = {}
local MaroMusicSyncEvent_mt = Class(MaroMusicSyncEvent, Event)

InitEventClass(MaroMusicSyncEvent, "MaroMusicSyncEvent")

function MaroMusicSyncEvent.emptyNew()
    local self = Event.new(MaroMusicSyncEvent_mt)
    return self
end

function MaroMusicSyncEvent.new(trackName, ytUrl, trackPositionSec, isPlaying, senderName)
    local self = MaroMusicSyncEvent.emptyNew()
    self.trackName = trackName or ""
    self.ytUrl = ytUrl or ""
    self.trackPositionSec = trackPositionSec or 0
    self.isPlaying = isPlaying and true or false
    self.senderName = senderName or ""
    return self
end

function MaroMusicSyncEvent:readStream(streamId, connection)
    self.trackName = streamReadString(streamId)
    self.ytUrl = streamReadString(streamId)
    self.trackPositionSec = streamReadFloat32(streamId)
    self.isPlaying = streamReadBool(streamId)
    self.senderName = streamReadString(streamId)
    self:run(connection)
end

function MaroMusicSyncEvent:writeStream(streamId, connection)
    streamWriteString(streamId, self.trackName)
    streamWriteString(streamId, self.ytUrl)
    streamWriteFloat32(streamId, self.trackPositionSec)
    streamWriteBool(streamId, self.isPlaying)
    streamWriteString(streamId, self.senderName)
end

function MaroMusicSyncEvent:run(connection)
    -- If executed on dedicated or host server, broadcast to all other players
    if not connection:getIsServer() then
        g_server:broadcastEvent(
            MaroMusicSyncEvent.new(self.trackName, self.ytUrl, self.trackPositionSec, self.isPlaying, self.senderName),
            nil,
            connection
        )
    end

    -- Update local client state
    if MaroFFB ~= nil then
        MaroFFB.onMusicSyncReceived(self.trackName, self.ytUrl, self.trackPositionSec, self.isPlaying, self.senderName)
    end
end

function MaroMusicSyncEvent.sendEvent(trackName, ytUrl, trackPositionSec, isPlaying, senderName)
    if g_client ~= nil then
        g_client:getServerConnection():sendEvent(
            MaroMusicSyncEvent.new(trackName, ytUrl, trackPositionSec, isPlaying, senderName)
        )
    elseif g_server ~= nil then
        g_server:broadcastEvent(
            MaroMusicSyncEvent.new(trackName, ytUrl, trackPositionSec, isPlaying, senderName)
        )
    end
    -- Local update for the sender
    if MaroFFB ~= nil then
        MaroFFB.onMusicSyncReceived(trackName, ytUrl, trackPositionSec, isPlaying, senderName)
    end
end
