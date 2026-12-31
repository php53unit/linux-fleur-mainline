-- SPDX-License-Identifier: GPL-2.0-only
-- WirePlumber 0.5, карта Miel. Громкость и mute хранит штатный state-routes.
local cutils = require ("common-utils")
local devinfo = require ("device-info-cache")
local log = Log.open_topic ("miel-routes")

local card_name = "alsa_card.platform-miel-audio-card"

-- Автовыбор WirePlumber выполняется до создания выходов. Прямой выбор
-- профиля через wpctl при звонке не проходит через select-profile.
SimpleEventHook {
  name = "miel/select-hifi",
  after = "device/find-best-profile",
  before = "device/apply-profile",
  interests = {
    EventInterest { Constraint { "event.type", "=", "select-profile" } },
  },
  execute = function (event)
    local device = event:get_subject ()
    if device.properties["device.name"] ~= card_name then return end

    -- Повторное событие EnumProfile во время звонка не меняет его маршрут.
    for p in device:iterate_params ("Profile") do
      local current = cutils.parseParam (p, "Profile")
      if current and current.name:match ("^Voice Call ") then
        event:stop_processing ()
        return
      end
    end

    local selected = event:get_data ("selected-profile")
    if not selected then return end
    if selected.name:match ("^Voice Call ") then
      local best
      for p in device:iterate_params ("EnumProfile") do
        local profile = cutils.parseParam (p, "EnumProfile")
        if profile and profile.name:match ("^HiFi ") and profile.available ~= "no" and
            (not best or profile.priority > best.priority) then
          best = profile
        end
      end
      if not best then
        event:stop_processing ()
        return
      end
      selected = best
      event:set_data ("selected-profile", selected)
    end
    log:notice (device, "Automatic profile: " .. selected.name)
  end
}:register ()

local function same_levels (a, b)
  if not a or not b or a.mute ~= b.mute then return false end
  local x, y = a.channelVolumes, b.channelVolumes
  if not x or not y or #x ~= #y then return false end
  for i, v in ipairs (x) do
    if math.abs (v - y[i]) > 0.000001 then return false end
  end
  return true
end

local function ensure_output (device, source)
  for p in device:iterate_params ("Profile") do
    local profile = cutils.parseParam (p, "Profile")
    if not profile or not (profile.name:match ("^HiFi ") or
        profile.name:match ("^Voice Call ")) then return end

    for _, class in ipairs (profile.classes or {}) do
      if type (class) == "table" and class[1] == "Audio/Sink" and
          class[3] == "card.profile.devices" and class[4] and class[4][1] then
        local id = class[4][1]
        for value in device:iterate_params ("Route") do
          local route = cutils.parseParam (value, "Route")
          if route and route.direction == "Output" and route.device == id then return end
        end
        log:notice (device, "Reselect output for " .. profile.name)
        source:call ("push-event", "select-routes", device, {
          ["profile.changed"] = true,
          ["profile.name"] = profile.name,
          ["profile.active-device-ids"] = Json.Array { id }:to_string (),
        })
        return
      end
    end
  end
end

SimpleEventHook {
  name = "miel/restore-output-on-profile-change",
  before = "device/store-or-restore-routes",
  interests = {
    EventInterest {
      Constraint { "event.type", "=", "device-params-changed" },
      Constraint { "event.subject.param-id", "=", "Profile" },
    },
    EventInterest {
      Constraint { "event.type", "=", "device-params-changed" },
      Constraint { "event.subject.param-id", "=", "Route" },
    },
  },
  execute = function (event)
    local device = event:get_subject ()
    if device.properties["device.name"] ~= card_name then
      return
    end

    local info = devinfo:get_device_info (device)
    -- При смене профиля список выходов может остаться прежним. Без EnumRoute
    -- штатный select-routes пропускает выбор маршрута для нового устройства.
    if event:get_properties ()["event.subject.param-id"] == "Profile" then
      local source = event:get_source ()
      if info.miel_check then info.miel_check:destroy () end
      info.miel_check = Core.timeout_add (20, function ()
        info.miel_check = nil
        ensure_output (device, source)
        return false
      end)
      return
    end

    for p in device:iterate_params ("Route") do
      local route = cutils.parseParam (p, "Route")
      if route and route.direction == "Output" and route.device ~= nil and
          (route.name == "[Out] Speaker" or route.name == "[Out] Earpiece") then
        local ri = devinfo.find_route_info (info, route, false)
        -- У HiFi и Voice Call совпадает индекс маршрута, но меняется ID выхода.
        -- При первом событии нового выхода надо восстановить прежние уровни,
        -- иначе state-routes запомнит начальные 100% вместо выбора пользователя.
        local props = route.props and route.props.properties
        if ri and info.miel_output ~= nil and info.miel_output ~= route.device then
          ri.active = false
          -- При создании выхода громкость и mute могут прийти в разных событиях.
          if ri.miel_guard then ri.miel_guard:destroy () end
          ri.miel_guard = Core.timeout_add (140, function ()
            ri.miel_guard = nil
            return false
          end)
        elseif ri and ri.miel_guard and ri.miel_levels and not same_levels (props, ri.miel_levels) then
          ri.active = false
        elseif ri and ri.active and props then
          ri.miel_levels = props
        end
        info.miel_output = route.device
      end
    end
  end
}:register()

-- Параметры маршрута и самого узла PipeWire применяются раздельно.
local function apply_output (node, device, info)
  local id = tonumber (node.properties["card.profile.device"])
  for p in device:iterate_params ("Route") do
    local route = cutils.parseParam (p, "Route")
    if route and route.direction == "Output" and route.device == id and route.props then
      local ri = devinfo.find_route_info (info, route, false)
      local props = route.props.properties
      if ri and ri.miel_guard and ri.miel_levels then props = ri.miel_levels end
      local volumes = props.channelVolumes
      if not volumes or #volumes == 0 or props.mute == nil then return end
      node:set_param ("Props", Pod.Object {
        "Spa:Pod:Object:Param:Props", "Props",
        mute = props.mute,
        softMute = props.mute,
        channelVolumes = Pod.Array { "Spa:Float", table.unpack (volumes) },
        softVolumes = Pod.Array { "Spa:Float", table.unpack (props.softVolumes or volumes) },
      })
      log:notice (node, "Applied " .. route.name .. " levels")
      return
    end
  end
end

SimpleEventHook {
  name = "miel/init-output",
  interests = {
    EventInterest {
      Constraint { "event.type", "=", "node-added" },
      Constraint { "media.class", "=", "Audio/Sink" },
    },
  },
  execute = function (event)
    local node = event:get_subject ()
    local name = node.properties["node.name"] or ""
    if not name:match ("^alsa_output%.platform%-miel%-audio%-card%.") then return end
    log:notice (node, "Output added: " .. name)
    local id = tonumber (node.properties["device.id"])
    local devices = event:get_source ():call ("get-object-manager", "device")
    for device in devices:iterate () do
      if device["bound-id"] == id and
          device.properties["device.name"] == card_name then
        local info = devinfo:get_device_info (device)
        if info.miel_init then info.miel_init:destroy () end
        info.miel_init = Core.timeout_add (70, function ()
          info.miel_init = nil
          apply_output (node, device, info)
          return false
        end)
        return
      end
    end
  end
}:register ()
