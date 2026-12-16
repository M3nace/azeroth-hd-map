-- Minimap button: left-click opens the settings, right-click switches to the next style,
-- drag moves it around the minimap. Hidden with the option or /ahd minimap.
local ADDON, ns = ...

local button
local function DB() return AzerothHDMapDB end

local function Place()
    local a = math.rad(DB().minimapAngle or 200)
    local c, s = math.cos(a), math.sin(a)
    local r = Minimap:GetWidth() / 2 + 5
    local shape = GetMinimapShape and GetMinimapShape()
    if shape == "SQUARE" then                       -- square minimaps: follow the edge
        local q = math.max(math.abs(c), math.abs(s))
        c, s = c / q, s / q
        r = r - 2
    end
    button:ClearAllPoints()
    button:SetPoint("CENTER", Minimap, "CENTER", c * r, s * r)
end

local function Atan2(y, x)
    if math.atan2 then return math.atan2(y, x) end
    return math.atan(y, x)
end

local function OnDragUpdate()
    local mx, my = Minimap:GetCenter()
    local px, py = GetCursorPosition()
    local scale = Minimap:GetEffectiveScale()
    DB().minimapAngle = math.deg(Atan2(py / scale - my, px / scale - mx)) % 360
    Place()
end

local function ShowTooltip(self)
    local db = DB()
    GameTooltip:SetOwner(self, "ANCHOR_LEFT")
    GameTooltip:AddLine("Azeroth HD Map")
    GameTooltip:AddDoubleLine("Style", ns.PrettyName(db.style), 0.8, 0.8, 0.8, 1, 1, 1)
    GameTooltip:AddDoubleLine("Fog of war", db.fog and ("On, " .. ns.FogStyleName(db.fogStyle)) or "Off",
        0.8, 0.8, 0.8, 1, 1, 1)
    GameTooltip:AddLine(" ")
    GameTooltip:AddLine("Left-click: settings", 0.6, 0.8, 1)
    GameTooltip:AddLine("Right-click: next style", 0.6, 0.8, 1)
    GameTooltip:AddLine("Drag: move", 0.6, 0.8, 1)
    GameTooltip:Show()
end

local function Create()
    if button or not Minimap then return end
    local b = CreateFrame("Button", "AzerothHDMapMinimapButton", Minimap)
    button = b
    b:SetSize(31, 31)
    b:SetFrameStrata("MEDIUM")
    b:SetFrameLevel(Minimap:GetFrameLevel() + 8)
    b:RegisterForClicks("LeftButtonUp", "RightButtonUp")
    b:RegisterForDrag("LeftButton")
    b:SetHighlightTexture("Interface\\Minimap\\UI-Minimap-ZoomButton-Highlight")

    local bg = b:CreateTexture(nil, "BACKGROUND")
    bg:SetTexture("Interface\\Minimap\\UI-Minimap-Background")
    bg:SetSize(20, 20)
    bg:SetPoint("TOPLEFT", 7, -5)
    local icon = b:CreateTexture(nil, "ARTWORK")
    icon:SetTexture("Interface\\AddOns\\AzerothHDMap\\Media\\icon")
    icon:SetSize(18, 18)
    icon:SetPoint("TOPLEFT", 7, -6)
    b.icon = icon
    local border = b:CreateTexture(nil, "OVERLAY")
    border:SetTexture("Interface\\Minimap\\MiniMap-TrackingBorder")
    border:SetSize(53, 53)
    border:SetPoint("TOPLEFT")

    b:SetScript("OnClick", function(self, which)
        if which == "RightButton" then
            ns.CycleStyle(1)
            if GameTooltip:IsOwned(self) then ShowTooltip(self) end
        elseif ns.OpenOptions then
            ns.OpenOptions()
        end
    end)
    b:SetScript("OnMouseDown", function() icon:SetPoint("TOPLEFT", 8, -7) end)
    b:SetScript("OnMouseUp", function() icon:SetPoint("TOPLEFT", 7, -6) end)
    b:SetScript("OnDragStart", function(self)
        self:LockHighlight()
        GameTooltip:Hide()
        self:SetScript("OnUpdate", OnDragUpdate)
    end)
    b:SetScript("OnDragStop", function(self)
        self:SetScript("OnUpdate", nil)
        self:UnlockHighlight()
        icon:SetPoint("TOPLEFT", 7, -6)
    end)
    b:SetScript("OnEnter", ShowTooltip)
    b:SetScript("OnLeave", GameTooltip_Hide)
    Place()
end

function ns.UpdateMinimapButton()
    if not DB() then return end
    if DB().showMinimap then Create() end
    if button then button:SetShown(DB().showMinimap and true or false); Place() end
end

function ns.ToggleMinimapButton()
    DB().showMinimap = not DB().showMinimap
    ns.UpdateMinimapButton()
    if ns.OnSettingsChanged then ns.OnSettingsChanged() end
    ns.print("minimap button " .. (DB().showMinimap and "shown" or "hidden (/ahd minimap to show it again)"))
end

local ev = CreateFrame("Frame")
ev:RegisterEvent("PLAYER_LOGIN")
ev:SetScript("OnEvent", function() ns.UpdateMinimapButton() end)
