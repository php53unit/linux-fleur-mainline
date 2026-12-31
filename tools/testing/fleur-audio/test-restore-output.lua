-- SPDX-License-Identifier: GPL-2.0-only
-- Запуск из tools/testing/fleur-audio с Lua 5.4, без доступа к звуковой карте.
local hooks, timers = {}, {}
function SimpleEventHook (spec)
  return { register = function () hooks[spec.name] = spec end }
end
Core = { timeout_add = function (delay, fn)
  timers[delay] = fn
  return { destroy = function () timers[delay] = nil end }
end }
local function fire (delay)
  local fn = assert (timers[delay])
  timers[delay] = nil
  fn ()
end
local function identity (t) return t end
Pod = { Array = identity, Object = identity }
function EventInterest (interest) return interest end
function Constraint (constraint) return constraint end
Log = { open_topic = function () return { notice = function () end } end }
package.loaded["common-utils"] = { parseParam = function (p) return p end }
package.loaded["device-info-cache"] = {
  get_device_info = function (_, dev) return dev.info end,
  find_route_info = function (info, route) return info.route_infos[route.index] end,
}
dofile ("miel-restore-output.lua")
local hook = hooks["miel/restore-output-on-profile-change"]
local init = assert (hooks["miel/init-output"])
assert (hook.before == "device/store-or-restore-routes")

local card = "alsa_card.platform-miel-audio-card"
local dev = { properties = { ["device.name"] = card }, info = { route_infos = {} } }
local event = { get_subject = function () return dev end }
-- Автовыбор профиля при появлении карты и повторном перечислении профилей.
local select_profile = assert (hooks["miel/select-hifi"])
assert (select_profile.after == "device/find-best-profile")
assert (select_profile.before == "device/apply-profile")
local function check_profiles ()
  local off = { name = "off", index = 0, priority = 0 }
  local speaker = { name = "HiFi (Mic, Speaker)", index = 11, priority = 8500 }
  local ear = { name = "HiFi (Earpiece, Mic)", index = 12, priority = 8300 }
  local call = { name = "Voice Call (Mic, Speaker)", index = 13, priority = 4500 }
  local handset = { name = "Voice Call (Earpiece, Mic)", index = 14, priority = 4300 }
  local choices = { off, call, ear, handset, speaker }
  local selected, stopped, current
  function dev:iterate_params (key)
    local params = key == "Profile" and {current} or choices
    return coroutine.wrap (function ()
      for _, profile in ipairs (params) do coroutine.yield (profile) end
    end)
  end
  function event:get_data (key)
    assert (key == "selected-profile")
    return selected
  end
  function event:set_data (key, value)
    assert (key == "selected-profile")
    selected = value
  end
  function event:stop_processing () stopped = true end
  local function auto (profile, active)
    selected, current, stopped = profile, active, false
    select_profile.execute (event)
    if stopped then return current end
    return selected
  end
  assert (auto (call, off) == speaker)
  assert (auto (handset, nil) == speaker)
  assert (auto (ear, off) == ear)
  assert (auto (speaker, off) == speaker)
  assert (auto (off, off) == off)
  -- Пересмотр EnumProfile не должен сбрасывать громкую связь или разговорный динамик.
  assert (auto (speaker, handset) == handset)
  assert (auto (handset, call) == call)
  speaker.available = "no"
  assert (auto (call, off) == ear)
  ear.available = "no"
  assert (auto (call, off) == off)
  dev.properties["device.name"] = "alsa_card.other"
  assert (auto (call, off) == call)
  dev.properties["device.name"] = card
end
check_profiles ()
print ("MIEL_HIFI_START_OK")

local param = "Route"
function event:get_properties () return { ["event.subject.param-id"] = param } end
local function change (index, name, id, volume, mute)
  local routes = dev.info.route_infos
  local ri = routes[index]
  local route = { index = index, name = name, device = id,
                  direction = index == 1 and "Input" or "Output",
                  props = { properties = { channelVolumes = volume, mute = mute } } }
  function dev:iterate_params (param)
    assert (param == "Route")
    return coroutine.wrap (function () coroutine.yield (route) end)
  end
  hook.execute (event)
  -- state-routes сохраняет значения активного маршрута, для нового берёт сохранённые.
  if not ri then
    ri = { active = false }
    routes[index] = ri
  end
  if ri.active or not ri.volume then
    ri.volume, ri.mute = volume, mute
  end
  ri.active = true
  return ri
end

local speaker, ear = "[Out] Speaker", "[Out] Earpiece"
local quiet = { 0, 0 }
local stereo = { 0.008, 0.004 }
local full = { 1, 1 }
change (0, speaker, 3, quiet, true)
change (0, speaker, 3, quiet, true)
local s = change (0, speaker, 0, full, false)
assert (s.volume == quiet and s.mute)
-- Повторное событие нового выхода ещё не содержит правильного mute.
change (0, speaker, 0, quiet, false)
assert (s.volume == quiet and s.mute)
fire (140)
change (0, speaker, 0, stereo, false)
assert (s.volume == stereo and not s.mute)
change (1, "[In] Mic", 1, full, false)
change (0, speaker, 3, full, true)
assert (s.volume == stereo and not s.mute)
fire (140)

local mono = { 0.04 }
change (2, ear, 5, mono, true)
local e = change (2, ear, 2, { 1 }, false)
assert (e.volume == mono and e.mute)
fire (140)
assert (s.volume == stereo and not s.mute)

local mic = change (1, "[In] Mic", 4, quiet, true)
assert (mic.volume == quiet and mic.mute)
dev.properties["device.name"] = "alsa_card.other"
change (0, speaker, 0, full, true)
assert (s.volume == full and s.mute)
-- При пропуске EnumRoute повторно запускается штатный выбор маршрута.
dev.properties["device.name"] = card
param = "Profile"
local scans = 0
Json = { Array = function (values) return { to_string = function () return values end } end }
function event:get_source () return self end
function event:call (op, kind, subject, props)
  assert (op == "push-event" and kind == "select-routes" and subject == dev)
  local ids = props["profile.active-device-ids"]
  assert (#ids == 1 and ids[1] == 3)
  scans = scans + 1
end

local profile = { index = 1, name = "HiFi (Mic, Speaker)", classes = {
  2, { "Audio/Source", 1, "card.profile.devices", { 4 } },
  { "Audio/Sink", 1, "card.profile.devices", { 3 } },
} }
local output = { direction = "Output", device = 0 }
function dev:iterate_params (key)
  return coroutine.wrap (function () coroutine.yield (key == "Profile" and profile or output) end)
end
hook.execute (event)
fire (20)
assert (scans == 1)
hook.execute (event)
output.device = 3
fire (20)
assert (scans == 1)

-- Настройка после создания узла не затрагивает чужие карты и старый профиль.
dev["bound-id"] = 48
local node = { properties = {
  ["device.id"] = "48", ["card.profile.device"] = "3",
  ["node.name"] = "alsa_output.platform-miel-audio-card.HiFi__Speaker__sink",
} }
local applied
function node:set_param (key, value)
  assert (key == "Props")
  applied = value
end
function event:get_subject () return node end
function event:call (op, kind)
  assert (op == "get-object-manager" and kind == "device")
  return { iterate = function () return coroutine.wrap (function () coroutine.yield (dev) end) end }
end
s.miel_guard = Core.timeout_add (140, function () s.miel_guard = nil end)
output.index, output.name = 0, speaker
output.props = { properties = { channelVolumes = full, mute = true } }
init.execute (event)
fire (70)
assert (applied.channelVolumes[2] == stereo[1] and applied.softVolumes[3] == stereo[2])
assert (not applied.mute and not applied.softMute)
fire (140)
applied = nil
output.device = 0
init.execute (event)
fire (70)
assert (not applied)
output.device = 3
output.props.properties = { channelVolumes = quiet, mute = true }
init.execute (event)
fire (70)
assert (applied.mute and applied.softMute and applied.channelVolumes[2] == 0)
node.properties["device.id"] = "17"
init.execute (event)
assert (not timers[70])
print ("MIEL_ROUTE_LEVELS_OK")
