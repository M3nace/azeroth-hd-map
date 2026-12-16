-- "Report a problem" (settings page button, /ahd report).
--
-- Addons can't reach the internet, so the window builds a link with the report in it: the player
-- copies it (Ctrl+C) and pastes it in a browser's address bar. Opening the link stores the report
-- as a row in the author's Google Sheet (a Google Apps Script web app) and shows a thank-you page.
-- Without REPORT_URL it falls back to plain text to paste in a CurseForge comment.
local ADDON, ns = ...

local REPORT_URL = "https://script.google.com/macros/s/AKfycbyRCdghq2-AOAhdeUVcUsqvDcFEx2SjqUxCr0GY2xZh7TQ-sFXkHnn6D_MweCKgoYy5/exec"   -- the web app's .../exec URL (empty: copy-text fallback)
local COMMENTS_URL = "https://www.curseforge.com/wow/addons/azeroth-hd-map-core"
local MAX_URL = 1900    -- browsers and Google take longer links, but stay well inside the limits

local function Loaded(name)
    local f = (C_AddOns and C_AddOns.IsAddOnLoaded) or IsAddOnLoaded
    return f and f(name) and true or false
end

local function Meta(name, field)
    local f = (C_AddOns and C_AddOns.GetAddOnMetadata) or GetAddOnMetadata
    return f and f(name, field) or nil
end

-- every loaded addon but Blizzard's own (other map addons are the usual suspects)
local function LoadedAddOns()
    local num = (C_AddOns and C_AddOns.GetNumAddOns) or GetNumAddOns
    local info = (C_AddOns and C_AddOns.GetAddOnInfo) or GetAddOnInfo
    local out = {}
    if not (num and info) then return out end
    for i = 1, num() do
        local name = info(i)
        if name and Loaded(name) and not name:find("^Blizzard_") then
            local v = Meta(name, "Version")
            out[#out + 1] = v and (name .. " " .. v) or name
        end
    end
    return out
end

-- one line of plain text: no colour codes or line breaks, the player's name hidden
local function Plain(s)
    if type(s) ~= "string" or (issecretvalue and issecretvalue(s)) then return "" end
    s = s:gsub("|c%x%x%x%x%x%x%x%x", ""):gsub("|r", ""):gsub("[\r\n]+", " ")
    local me = UnitName and UnitName("player")
    if type(me) == "string" and me ~= "" and not (issecretvalue and issecretvalue(me)) then
        s = s:gsub((me:gsub("%p", "%%%0")), "<name>")
    end
    return (s:gsub("^%s+", ""):gsub("%s+$", ""))
end

-- at most n bytes, not cut inside a UTF-8 letter
local function Cut(s, n)
    if #s <= n then return s end
    s = s:sub(1, n)
    return (s:gsub("[\192-\255][\128-\191]*$", ""))
end

local function UrlEncode(s)
    return (s:gsub("[^%w%-%._~]", function(c) return ("%%%02X"):format(c:byte()) end))
end

-- the report's parts: { key, label, text }, the same for the link and the copy-text
local function Gather()
    local db = AzerothHDMapDB or {}
    local ver, build = GetBuildInfo()
    local packs = {}
    for style, zones in pairs(AHD_MANIFEST or {}) do
        local n = 0
        for _ in pairs(zones) do n = n + 1 end
        packs[#packs + 1] = style .. "=" .. n
    end
    table.sort(packs)

    local map = ""
    local mapID = (WorldMapFrame and WorldMapFrame:IsShown() and WorldMapFrame:GetMapID())
        or (C_Map.GetBestMapForUnit and C_Map.GetBestMapForUnit("player"))
    if mapID then
        local info = C_Map.GetMapInfo(mapID)
        local have = {}
        for _, s in ipairs(ns.StyleList and ns.StyleList() or {}) do
            local n, key = ns.PackCount(s, mapID, 1)
            if n then have[#have + 1] = s .. ":" .. tostring(key) end
        end
        local layers = C_Map.GetMapArtLayers and C_Map.GetMapArtLayers(mapID)
        local l = layers and layers[1]
        map = ("%d %s (art %s, %s) packs: %s"):format(mapID, info and info.name or "?",
            tostring(C_Map.GetMapArtID and C_Map.GetMapArtID(mapID)),
            l and (l.layerWidth .. "x" .. l.layerHeight) or "?",
            #have > 0 and table.concat(have, ", ") or "none")
    end

    local sum = ns.LogSummary and ns.LogSummary()
    local missing, errors, sessions = {}, {}, ""
    if sum then
        for i = 1, math.min(#sum.misses, 40) do
            local m = sum.misses[i]
            missing[#missing + 1] = ("%d %s x%d"):format(m.id, m.n, m.c)
        end
        for i = 1, math.min(#sum.errors, 5) do
            local e = sum.errors[i]
            local at = (e.at or ""):match("[^\n]+") or ""
            errors[#errors + 1] = ("x%d v%s %s @ %s"):format(e.c, tostring(e.ver), e.msg, at)
        end
        sessions = table.concat(sum.sessions, " || ")
    end

    return {
        { "v", "Version", ns.VERSION or "0.0.0" },
        { "b", "Client", tostring(ver) .. "." .. tostring(build) },
        { "l", "Language", GetLocale() },
        { "s", "Style", tostring(db.style) .. (db.fog and (db.fogHide and " +fog(hidden)" or " +fog(haze)") or "") },
        { "om", "OpenMap", Loaded("OpenMap") and (Meta("OpenMap", "Version") or "yes") or "no" },
        { "p", "Packs", #packs > 0 and table.concat(packs, ",") or "NONE INSTALLED" },
        { "m", "Map", map },
        { "ms", "Zones without art", table.concat(missing, "; ") },
        { "e", "Errors", table.concat(errors, " | ") },
        { "ad", "Addons", table.concat(LoadedAddOns(), ", ") },
        { "ss", "Sessions", sessions },
    }
end

-- the link: long parts get shorter until it fits (the player's note keeps the most room)
local CUTS = { ms = true, e = true, ad = true, ss = true, n = true }
function ns.ReportURL(note)
    if REPORT_URL == "" then return nil end
    local parts = Gather()
    parts[#parts + 1] = { "n", "Note", note or "" }
    for _, limit in ipairs({ 600, 300, 150, 60 }) do
        local q = { "a=ahd" }
        for _, f in ipairs(parts) do
            local v = Plain(f[3])
            if CUTS[f[1]] then v = Cut(v, f[1] == "n" and limit * 2 or limit) end
            if v ~= "" then q[#q + 1] = f[1] .. "=" .. UrlEncode(v) end
        end
        local url = REPORT_URL .. "?" .. table.concat(q, "&")
        if #url <= MAX_URL or limit == 60 then return url end
    end
end

-- fallback without a report server: readable text for a CurseForge comment
function ns.ReportText(note)
    local L = { "Azeroth HD Map report" }
    for _, f in ipairs(Gather()) do
        if f[1] ~= "ms" and f[1] ~= "e" and f[1] ~= "ss" then L[#L + 1] = f[2] .. ": " .. Plain(f[3]) end
    end
    if ns.LogText then L[#L + 1] = ns.LogText() end
    if note and note ~= "" then L[#L + 1] = "Note: " .. Plain(note) end
    return table.concat(L, "\n")
end

---------------------------------------------------------------------------
-- the window
---------------------------------------------------------------------------
local frame

-- a multi-line text box with a dark background that scrolls, like an HTML <textarea>
local function TextArea(parent, width, height)
    local ok, box = pcall(CreateFrame, "Frame", nil, parent, "BackdropTemplate")
    if not ok or not box then box = CreateFrame("Frame", nil, parent) end
    box:SetSize(width, height)
    if box.SetBackdrop then
        box:SetBackdrop({ bgFile = "Interface\\ChatFrame\\ChatFrameBackground",
            edgeFile = "Interface\\Tooltips\\UI-Tooltip-Border", tile = true, tileSize = 16, edgeSize = 12,
            insets = { left = 3, right = 3, top = 3, bottom = 3 } })
        box:SetBackdropColor(0, 0, 0, 0.6)
        box:SetBackdropBorderColor(0.6, 0.6, 0.6, 1)
    else
        local bg = box:CreateTexture(nil, "BACKGROUND")
        bg:SetAllPoints(); bg:SetColorTexture(0, 0, 0, 0.6)
    end
    local scroll = CreateFrame("ScrollFrame", nil, box)
    scroll:SetPoint("TOPLEFT", 8, -6)
    scroll:SetPoint("BOTTOMRIGHT", -8, 6)
    local e = CreateFrame("EditBox", nil, scroll)
    e:SetMultiLine(true)
    e:SetAutoFocus(false)
    e:SetFontObject(ChatFontNormal or GameFontHighlightSmall)
    e:SetWidth(width - 16)
    e:SetScript("OnEscapePressed", function() frame:Hide() end)
    e:SetScript("OnCursorChanged", function(_, _, y, _, h)      -- keep the cursor in view
        local top, view = scroll:GetVerticalScroll(), scroll:GetHeight()
        y = -y
        if y < top then scroll:SetVerticalScroll(y)
        elseif y + h > top + view then scroll:SetVerticalScroll(y + h - view) end
    end)
    scroll:SetScrollChild(e)
    scroll:EnableMouseWheel(true)
    scroll:SetScript("OnMouseWheel", function(self, d)
        local range = self:GetVerticalScrollRange() or 0
        self:SetVerticalScroll(math.max(0, math.min(range, self:GetVerticalScroll() - d * 30)))
    end)
    box:EnableMouse(true)
    box:SetScript("OnMouseDown", function() e:SetFocus() end)
    return box, e
end

local function Label(f, text, anchor, y, color)
    local fs = f:CreateFontString(nil, "ARTWORK", "GameFontHighlight")
    fs:SetPoint("TOPLEFT", anchor, "BOTTOMLEFT", 0, y)
    fs:SetWidth(500); fs:SetJustifyH("LEFT")
    if color then fs:SetTextColor(unpack(color)) end
    fs:SetText(text)
    return fs
end

local function Build()
    local ok, f = pcall(CreateFrame, "Frame", "AzerothHDMapReport", UIParent, "BackdropTemplate")
    if not ok or not f then f = CreateFrame("Frame", "AzerothHDMapReport", UIParent) end
    frame = f
    f:SetSize(540, 470)
    f:SetPoint("CENTER", 0, 60)
    f:SetFrameStrata("DIALOG")
    f:SetToplevel(true)
    f:SetClampedToScreen(true)
    f:EnableMouse(true)
    f:SetMovable(true)
    f:RegisterForDrag("LeftButton")
    f:SetScript("OnDragStart", f.StartMoving)
    f:SetScript("OnDragStop", f.StopMovingOrSizing)
    if f.SetBackdrop then
        f:SetBackdrop({ bgFile = "Interface\\DialogFrame\\UI-DialogBox-Background",
                        edgeFile = "Interface\\DialogFrame\\UI-DialogBox-Border",
                        tile = true, tileSize = 32, edgeSize = 32,
                        insets = { left = 11, right = 12, top = 12, bottom = 11 } })
    else
        local bg = f:CreateTexture(nil, "BACKGROUND")
        bg:SetAllPoints(); bg:SetColorTexture(0.05, 0.05, 0.08, 0.95)
    end
    tinsert(UISpecialFrames, "AzerothHDMapReport")        -- Esc closes it

    local title = f:CreateFontString(nil, "ARTWORK", "GameFontNormalLarge")
    title:SetPoint("TOP", 0, -18)
    title:SetText("Azeroth HD Map - Report a problem")
    local top = f:CreateFontString(nil, "ARTWORK")
    top:SetPoint("TOPLEFT", 20, -40)
    top:SetSize(1, 1)

    local online = REPORT_URL ~= ""
    local l1 = Label(f, "1. What went wrong? (optional, in any language)", top, 0)
    local noteBox
    noteBox, f.note = TextArea(f, 500, 90)
    noteBox:SetPoint("TOPLEFT", l1, "BOTTOMLEFT", 0, -4)
    f.note:SetMaxLetters(600)

    local l2 = Label(f, online and "2. Press |cffffd100Ctrl+C|r to copy this link (already selected)"
        or "2. Press |cffffd100Ctrl+C|r to copy this report (already selected)", noteBox, -10)
    local copyBox
    copyBox, f.copy = TextArea(f, 500, online and 80 or 150)
    copyBox:SetPoint("TOPLEFT", l2, "BOTTOMLEFT", 0, -4)
    copyBox:SetScript("OnMouseDown", function() f.copy:SetFocus(); f.copy:HighlightText() end)

    local l3 = Label(f, online
        and "3. Paste it in your web browser's address bar and press Enter. The report is sent at once."
        or ("3. Paste it in a comment on " .. COMMENTS_URL), copyBox, -10)
    local privacy = Label(f, "Sent: addon and game version, game language, style, packs, the map you're on, "
        .. "zones that had no art, errors from this addon, your other addons' names and your note. "
        .. "No character, realm, guild or account names.", l3, -8, { 0.6, 0.8, 0.6 })
    f.privacy = privacy

    local function Line()
        local note = f.note:GetText() or ""
        return ns.ReportURL(note) or ns.ReportText(note)
    end
    f.Line = Line
    f.note:SetScript("OnTextChanged", function() f.copy:SetText(Line()) end)
    -- the text to copy can't be edited: typing puts it back
    f.copy:SetScript("OnTextChanged", function(self, user)
        if user then self:SetText(Line()); self:HighlightText() end
    end)
    f.copy:SetScript("OnEditFocusGained", function(self) self:HighlightText() end)
    f.copy:SetScript("OnMouseUp", function(self) self:HighlightText() end)

    local close = CreateFrame("Button", nil, f, "UIPanelButtonTemplate")
    close:SetSize(100, 22)
    close:SetPoint("BOTTOMRIGHT", -20, 16)
    close:SetText(CLOSE or "Close")
    close:SetScript("OnClick", function() f:Hide() end)

    local clear = CreateFrame("Button", nil, f, "UIPanelButtonTemplate")
    clear:SetSize(120, 22)
    clear:SetPoint("RIGHT", close, "LEFT", -8, 0)
    clear:SetText("Clear log")
    clear:SetScript("OnEnter", function(self)
        GameTooltip:SetOwner(self, "ANCHOR_TOP")
        GameTooltip:SetText("Forget the maps and errors recorded so far", 1, 1, 1)
        GameTooltip:Show()
    end)
    clear:SetScript("OnLeave", GameTooltip_Hide)
    clear:SetScript("OnClick", function()
        if ns.ClearLog then ns.ClearLog() end
        f.copy:SetText(Line())
    end)
end

function ns.OpenReport()
    if not frame then Build() end
    frame.note:SetText("")
    frame.copy:SetText(frame.Line())
    frame:Show()
    frame:Raise()
    frame.copy:SetFocus()
    frame.copy:HighlightText()
end
