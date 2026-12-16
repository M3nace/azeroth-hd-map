-- Diagnostic log, kept while you play (a small cousin of QuestieTrace).
--
-- Records only what helps fix the addon: which maps you opened and whether a style pack was
-- found for them, and errors that come from this addon. No names, chat, positions or anything
-- about your character. It stays in WTF\Account\<account>\SavedVariables\AzerothHDMap.lua;
-- nothing is sent anywhere. "Report a problem" (Report.lua) adds a summary of it to the text
-- the player copies. Turn it off on the settings page ("Keep a diagnostic log").
local ADDON, ns = ...

local MAX_SESSIONS = 5        -- oldest dropped first
local MAX_ERRORS = 20         -- distinct error messages per session
local session                 -- this session's record (in AzerothHDMapLog.sessions)
local lastMap

local function On() return AzerothHDMapDB and AzerothHDMapDB.keepLog ~= false end

local function Loaded(name)
    local f = (C_AddOns and C_AddOns.IsAddOnLoaded) or IsAddOnLoaded
    return f and f(name) and true or false
end

local function Packs()
    local out = {}
    for style, zones in pairs(AHD_MANIFEST or {}) do
        local n = 0
        for _ in pairs(zones) do n = n + 1 end
        out[#out + 1] = style .. "=" .. n
    end
    table.sort(out)
    return table.concat(out, ",")
end

local function Start()
    if session or not On() then return end
    AzerothHDMapLog = AzerothHDMapLog or {}
    local log = AzerothHDMapLog
    if log.v ~= 1 then wipe(log); log.v = 1 end
    log.sessions = log.sessions or {}
    local ver, build = GetBuildInfo()
    session = {
        date = date("%Y-%m-%d %H:%M"),
        ver = ns.VERSION,
        client = tostring(ver) .. "." .. tostring(build),
        locale = GetLocale(),
        style = AzerothHDMapDB.style,
        openMap = Loaded("OpenMap") or nil,
        packs = Packs(),
        maps = {},        -- [mapID] = { n = name, t = mapType, c = times opened, k = pack key or false, s = style }
        errors = {},      -- [message] = { c = count, at = "file:line ..." }
        nErrors = 0,
    }
    tinsert(log.sessions, session)
    while #log.sessions > MAX_SESSIONS do tremove(log.sessions, 1) end
end

-- the world map shows `mapID`: was there art for it? (called from Core's map refresh)
function ns.LogMap(mapID)
    if not (session and mapID and On()) or mapID == lastMap then return end
    lastMap = mapID
    local db = AzerothHDMapDB
    local e = session.maps[mapID]
    if not e then
        local info = C_Map.GetMapInfo(mapID)
        e = { n = info and info.name or "?", t = info and info.mapType, c = 0 }
        session.maps[mapID] = e
    end
    e.c = e.c + 1
    e.s = db.style
    local key
    if db.style ~= "original" then
        local _, k = ns.PackCount(db.style, mapID, 1)
        if not k and db.style ~= "hd" then _, k = ns.PackCount("hd", mapID, 1) end
        key = k
    end
    e.k = key and tostring(key) or false
end

function ns.LogStyle(style)
    if session and On() then session.styleChanges = (session.styleChanges or 0) + 1; session.style = style end
end

-- errors from this addon's own files (passed on untouched to whatever handles errors)
local function RecordError(msg)
    if not (session and On()) or type(msg) ~= "string" or not msg:find("AzerothHDMap", 1, true) then return end
    msg = msg:sub(1, 300)
    local e = session.errors[msg]
    if not e then
        if session.nErrors >= MAX_ERRORS then return end
        session.nErrors = session.nErrors + 1
        local stack = debugstack and debugstack(4, 4, 0) or ""
        e = { c = 0, at = stack:gsub("Interface[/\\]AddOns[/\\]", ""):sub(1, 400) }
        session.errors[msg] = e
    end
    e.c = e.c + 1
end
if geterrorhandler and seterrorhandler then
    local prev = geterrorhandler()
    seterrorhandler(function(msg, ...)
        pcall(RecordError, msg)
        return prev(msg, ...)
    end)
end

function ns.ClearLog()
    AzerothHDMapLog = { v = 1, sessions = {} }
    session, lastMap = nil, nil
    Start()
end

-- the log gathered over its sessions: session lines, zones without art, errors (most first).
-- nil when the log is off or empty.
function ns.LogSummary()
    if not On() then return end
    local log = AzerothHDMapLog
    if not (log and log.sessions and #log.sessions > 0) then return end
    local out = { sessions = {}, misses = {}, errors = {} }
    local misses, errors = {}, {}
    for _, s in ipairs(log.sessions) do
        local n, miss = 0, 0
        for mapID, e in pairs(s.maps or {}) do
            n = n + 1
            -- a zone-type map (3) opened with a style on, and no art for it
            if e.k == false and e.s ~= "original" and (e.t == nil or e.t == 3) then
                miss = miss + 1
                local m = misses[mapID] or { id = mapID, n = e.n, c = 0 }
                m.c = m.c + e.c
                misses[mapID] = m
            end
        end
        local ne = 0
        for msg, e in pairs(s.errors or {}) do
            ne = ne + e.c
            local x = errors[msg] or { msg = msg, c = 0, at = e.at, ver = s.ver }
            x.c = x.c + e.c
            errors[msg] = x
        end
        out.sessions[#out.sessions + 1] = ("%s v%s %s %s style=%s%s packs=%s | maps %d, no art %d, errors %d"):format(
            s.date or "?", tostring(s.ver), tostring(s.client), tostring(s.locale), tostring(s.style),
            s.openMap and " +OpenMap" or "", tostring(s.packs), n, miss, ne)
    end
    for _, m in pairs(misses) do out.misses[#out.misses + 1] = m end
    table.sort(out.misses, function(a, b) return a.c > b.c end)
    for _, e in pairs(errors) do out.errors[#out.errors + 1] = e end
    table.sort(out.errors, function(a, b) return a.c > b.c end)
    return out
end

-- the log as plain text (the player sees exactly what they share)
function ns.LogText()
    if not On() then return "Log: off" end
    local sum = ns.LogSummary()
    if not sum then return "Log: empty" end
    local L = { ("Log (%d sessions):"):format(#sum.sessions) }
    for _, line in ipairs(sum.sessions) do L[#L + 1] = "  " .. line end
    if #sum.misses > 0 then
        L[#L + 1] = "Zones shown without style art:"
        for i = 1, math.min(#sum.misses, 30) do
            local m = sum.misses[i]
            L[#L + 1] = ("  %d %s (x%d)"):format(m.id, m.n, m.c)
        end
    end
    if #sum.errors > 0 then
        L[#L + 1] = "Errors:"
        for i = 1, math.min(#sum.errors, 10) do
            local e = sum.errors[i]
            L[#L + 1] = ("  x%d (v%s) %s"):format(e.c, tostring(e.ver), e.msg)
            for line in (e.at or ""):gmatch("[^\n]+") do L[#L + 1] = "      " .. line end
        end
    end
    return table.concat(L, "\n")
end

local ev = CreateFrame("Frame")
ev:RegisterEvent("PLAYER_LOGIN")
ev:SetScript("OnEvent", function() Start() end)
