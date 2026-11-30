import logging
import asyncio
from homeassistant.helpers import aiohttp_client,entity_registry
import attr
import aiohttp
import datetime
import re
import json
import ssl

_LOGGER = logging.getLogger(__name__)

# Hue bridge root CAs, from openHAB's huebridge_cacert.pem: "root-bridge" (Philips Hue) and "Hue Root CA 01" (Signify).
HUE_ROOT_CAS = """
-----BEGIN CERTIFICATE-----
MIICMjCCAdigAwIBAgIUO7FSLbaxikuXAljzVaurLXWmFw4wCgYIKoZIzj0EAwIw
OTELMAkGA1UEBhMCTkwxFDASBgNVBAoMC1BoaWxpcHMgSHVlMRQwEgYDVQQDDAty
b290LWJyaWRnZTAiGA8yMDE3MDEwMTAwMDAwMFoYDzIwMzgwMTE5MDMxNDA3WjA5
MQswCQYDVQQGEwJOTDEUMBIGA1UECgwLUGhpbGlwcyBIdWUxFDASBgNVBAMMC3Jv
b3QtYnJpZGdlMFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAEjNw2tx2AplOf9x86
aTdvEcL1FU65QDxziKvBpW9XXSIcibAeQiKxegpq8Exbr9v6LBnYbna2VcaK0G22
jOKkTqOBuTCBtjAPBgNVHRMBAf8EBTADAQH/MA4GA1UdDwEB/wQEAwIBhjAdBgNV
HQ4EFgQUZ2ONTFrDT6o8ItRnKfqWKnHFGmQwdAYDVR0jBG0wa4AUZ2ONTFrDT6o8
ItRnKfqWKnHFGmShPaQ7MDkxCzAJBgNVBAYTAk5MMRQwEgYDVQQKDAtQaGlsaXBz
IEh1ZTEUMBIGA1UEAwwLcm9vdC1icmlkZ2WCFDuxUi22sYpLlwJY81Wrqy11phcO
MAoGCCqGSM49BAMCA0gAMEUCIEBYYEOsa07TH7E5MJnGw557lVkORgit2Rm1h3B2
sFgDAiEA1Fj/C3AN5psFMjo0//mrQebo0eKd3aWRx+pQY08mk48=
-----END CERTIFICATE-----
-----BEGIN CERTIFICATE-----
MIIBzDCCAXOgAwIBAgICEAAwCgYIKoZIzj0EAwIwPDELMAkGA1UEBhMCTkwxFDAS
BgNVBAoMC1NpZ25pZnkgSHVlMRcwFQYDVQQDDA5IdWUgUm9vdCBDQSAwMTAgFw0y
NTAyMjUwMDAwMDBaGA8yMDUwMTIzMTIzNTk1OVowPDELMAkGA1UEBhMCTkwxFDAS
BgNVBAoMC1NpZ25pZnkgSHVlMRcwFQYDVQQDDA5IdWUgUm9vdCBDQSAwMTBZMBMG
ByqGSM49AgEGCCqGSM49AwEHA0IABFfOO0jfSAUXGQ9kjEDzyBrcMQ3ItyA5krE+
cyvb1Y3xFti7KlAad8UOnAx0FBLn7HZrlmIwm1QnX0fK3LPM13mjYzBhMB0GA1Ud
DgQWBBTF1pSpsCASX/z0VHLigxU2CAaqoTAfBgNVHSMEGDAWgBTF1pSpsCASX/z0
VHLigxU2CAaqoTAPBgNVHRMBAf8EBTADAQH/MA4GA1UdDwEB/wQEAwIBBjAKBggq
hkjOPQQDAgNHADBEAiAk7duT+IHbOGO4UUuGLAEpyYejGZK9Z7V9oSfnvuQ5BQIg
IYSgwwxHXm73/JgcU9lAM6c8Bmu3UE3kBIUwBs1qXFw=
-----END CERTIFICATE-----
"""

HUE_TIMEOUT = aiohttp.ClientTimeout(total=10)

_hue_ssl_context = None

entity_prefix_thermo = "thermostat_"

state.persist("pyscript." + entity_prefix_thermo + "kontor", "off", {
    "icon": "mdi:thermostat-box",
    "device_class": "thermostat",
    "friendly_name": "Innstillinger for termostat på kontoret",
    "sensor_entity": "sensor.bad_temperature",
    "target_entity": "input_number.termostat_kontoret",
    "switches": [
        "light.varmeovn_kontoret"
    ]
})
state.persist("pyscript." + entity_prefix_thermo + "kjokken", "off", {
    "icon": "mdi:thermostat-box",
    "device_class": "thermostat",
    "friendly_name": "Innstillinger for termostat på kjøkkenet",
    "sensor_entity": "sensor.gang_nede_temperature",
    "target_entity": "input_number.termostat_kjokkenet",
    "switches": [
        "light.varmeovn_kjokkenet"
    ]
})
state.persist("pyscript." + entity_prefix_thermo + "stue", "off", {
    "icon": "mdi:thermostat-box",
    "device_class": "thermostat",
    "friendly_name": "Innstillinger for termostat på stua",
    "sensor_entity": "sensor.varmepumpe_stua_motion_sensor_temperature",
    "target_entity": "climate.varmepumpe_stua.temperature",
    "switches": [
        "climate.varmepumpe_stua"
    ]
})

HUE_SCENE_ENTITIES = {
    "huescenes.vanliglys": {"friendly_name": "Vanlig lys", "scene_name": "1. Vanlig lys", "icon": "hass:lightbulb"},
    "huescenes.dagslys": {"friendly_name": "Dagslys", "scene_name": "2. Dagslys", "icon": "hass:lightbulb"},
    "huescenes.koselys": {"friendly_name": "Kveldslys", "scene_name": "3. Koselys", "icon": "hass:lightbulb"},
    "huescenes.snartkveld": {"friendly_name": "Snart kveld", "scene_name": "4. Snart kveld", "icon": "hass:lightbulb"},
    "huescenes.arktisknordlys": {"friendly_name": "Arktisk nordlys", "scene_name": "Arktisk nordlys", "icon": "hass:lightbulb"},
}

ROOM_TOGGLE_ENTITIES = {
    "roomtoggles.badet": {"friendly_name": "Bad", "rooms": ["light.bad"], "icon": "mdi:home-lightbulb", "is_on": False},
    "roomtoggles.stua": {"friendly_name": "Stue", "rooms": ["light.stue"], "icon": "mdi:home-lightbulb", "is_on": False},
    "roomtoggles.kjokken": {"friendly_name": "Kjøkken", "rooms": ["light.kjokken"], "icon": "mdi:home-lightbulb", "is_on": False},
    "roomtoggles.kontor_gang": {"friendly_name": "Gang og kontor", "rooms": ["light.kontor", "light.gang_nede"], "icon": "mdi:home-lightbulb", "is_on": False},
}

@time_trigger("startup")
def create_scene_and_room_entities():
    """Creates the huescenes and roomtoggles entities used by toggle_room and turn_on_scene_for_active_rooms, keeping any current on/off state."""
    for entities in [HUE_SCENE_ENTITIES, ROOM_TOGGLE_ENTITIES]:
        for entity_id in entities:
            attributes = dict(entities[entity_id])
            value = "off"
            if state.exist(entity_id):
                value = state.get(entity_id)
            if "is_on" in attributes:
                attributes["is_on"] = value == "on"
            state.set(entity_id, value, new_attributes=attributes)

@service
def hue_event_trigger(trigger): # , event, hue_event, entity_id, switch_event_type, switch_id, switch_event_button_id
    """yaml
name: Trigger remote actions
fields:
    trigger:
        description: Trigger data from an automation
        required: true
"""
    # log.info("Original trigger: " + trigger)
    # Convert the text version of the trigger data back to something we can load as a JSON object
    trigger = re.compile("(\".*)(')([^\"]*)(')(\")").sub('\\g<1>\\\"\\g<3>\\\"\\g<5>',trigger)
    trigger = re.compile("(\\s*)([^=\\s]*?)(=)([^,>]*)").sub('\\g<1>\"\\g<2>\":\"\\g<4>\"',trigger)
    trigger = re.compile("(<Event hue_event\\[L\\]:)([^>]*)(>)").sub('{\\g<2>}',trigger)
    trigger = trigger.replace("'","\"")
    trigger = trigger.replace("None","null")
    # log.info("Cleaned trigger: " + trigger)
    # Load the JSON object and then get the event data
    trigger_data = json.loads(trigger)
    #log.info(trigger_data)
    event = trigger_data["event"]
    switch_id = event["id"].replace("_button", "")
    switch_event_button_id = int(event["subtype"])
    buttons = { 1: "On", 2: "DimUp", 3: "DimDown", 4: "Off" }
    # switch_button = buttons.get(switch_event // 1000)
    switch_button = buttons.get(switch_event_button_id)
    # initial_press: DON'T use this normally. It will trigger on ALL presses, whether short or long. Use short_release instead.
    # repeat: Triggers after the button has been held for about a second. Then (I believe) it will re-trigger (every second or half-second or something?), thus it can be used e.g. for dimming up while holding.
    # short_release: Triggers only if the button is released quickly
    # long_release: Triggers after a hold is done. Probably most useful for "finishing" tasks or something.
    switch_event_type = event["type"]
    # log.info("Hue Event triggered. switch_id: \"" + str(switch_id) + "\", switch_event_button_id: " + str(switch_event_button_id) + ", switch_button: " + str(switch_button) + ", switch_event_type: " + str(switch_event_type)) # + ", event_time: " + str(event_time)
    area_ids = []
    if switch_id == "bryterkontor":
        area_ids = ["kontor"]
    elif switch_id == "brytergang":
        area_ids = ["gang_nede", "kontor"]
    elif switch_id == "bryterkjokken":
        area_ids = ["kjokken"]
    elif switch_id == "brytersoverom":
        timer_id = "timer.natt_nedtelling"
        if switch_button == "DimUp" and switch_event_type == "short_release":
            pyscript.run_night_light(duration_mins=15)
        if switch_button == "DimDown" and switch_event_type == "short_release":
            pyscript.run_night_light(duration_mins=30)
        if switch_button == "Off" and switch_event_type == "short_release":
            if state.get(timer_id) == "active":
                timer.cancel(entity_id=timer_id)
    elif switch_id == "bryterkjeller":
        if switch_button == "On" and switch_event_type == "short_release":
            light.turn_on(entity_id="light.kjeller")
        if switch_button == "Off" and switch_event_type == "short_release":
            light.turn_off(entity_id="light.kjeller")
    if switch_button == "On" and switch_event_type == "short_release":
        for area_id in area_ids:
            pyscript.turn_on_ikea_lights_when_room_turned_on(area_id=area_id)
    elif switch_button == "Off" and switch_event_type == "short_release":
        for area_id in area_ids:
            pyscript.turn_off_ikea_lights_when_room_turned_off(area_id=area_id)
    # log.info("Done with event handling")

@service
def toggle_thermostat(thermostat):
    """yaml
name: Toggle thermostat
fields:
    thermostat:
        description: Entity with settings for this thermostat
        required: true
        example: pyscript.thermostat_kontor
        selector:
            entity:
                domain: pyscript
                device_class: thermostat
"""
    data = state.getattr(thermostat)
    current_temp = state.get(data["sensor_entity"])
    target_temp = state.get(data["target_entity"])
    target_state = "off" if current_temp > target_temp else "on"
    log.debug("Temperature: " + str(current_temp) + ", Target: " + str(target_temp) + ", Turning " + target_state + ": " + ",".join(data["switches"]))
    for switch in data["switches"]:
        if target_state == "off":
            light.turn_off(entity_id=switch)
        else:
            light.turn_on(entity_id=switch)
    state.set(thermostat, target_state)

@service
def toggle_thermostat_hvac(thermostat):
    """yaml
name: Toggle thermostat (HVAC)
fields:
    thermostat:
        description: Entity with settings for this thermostat
        required: true
        example: pyscript.thermostat_kontor
        selector:
            entity:
                domain: pyscript
                device_class: thermostat
"""
    log.debug("Trigger HVAC thermostat")
    data = state.getattr(thermostat)
    current_temp = state.get(data["sensor_entity"])
    # if data["sensor_entity"].count(".") == 1:
    target_temp = state.get(data["target_entity"])
    # if data["sensor_entity"].count(".") == 2:
    #     target_temp = state.get(data["target_entity"])
    diff = float(current_temp) - float(target_temp)
    log.debug("Temperature: " + str(current_temp) + ", Target: " + str(target_temp) + ", Diff: " + str(diff))
    if diff > 1:
        log.debug("Should not be this hot")
    if diff < -1:
        log.debug("Should not be this cold")
    return
    target_state = "off" if current_temp > target_temp else "on"
    log.debug("Temperature: " + str(current_temp) + ", Target: " + str(target_temp) + ", Turning " + target_state + ": " + ",".join(data["switches"]))
    for switch in data["switches"]:
        if target_state == "off":
            light.turn_off(entity_id=switch)
        else:
            light.turn_on(entity_id=switch)
    state.set(thermostat, target_state)

@service
def start_wakeup_light():
    """yaml
name: Start wakeup light
description: Start the wakeup light routine
"""
    log.warning("This method is no longer used, returning")
    return
    url = 'http://'+pyscript.config["hue_ip"]+'/api/'+pyscript.config["hue_user"]+'/sensors/143/state'
    body = '{"status": 1}'
    async with aiohttp.ClientSession() as session:
        async with session.put(url,data=body) as response:
            log.debug("Response from Hue: Status "+str(response.status)+", reply: "+response.text())

@service
async def turn_on_scene_by_id(scene_id, group_id=None, transitionhours=0, transitionmins=0, transitionsecs=0, transitionms=400, no_logging=False):
    """yaml
name: Turn on scene by ID
description: Turn on a Hue scene based on the scene ID (will use group 0 if no group is specified)
fields:
    scene_id:
        description: ID of the scene to trigger
        required: true
        example: bzJVKN6HRpYcaaw
        selector:
            text:
    group_id:
        description: ID of group (if omitted, the "all lights group" will be used)
        required: false
        example: light.kontor
        selector:
            entity:
                domain: light
    transitionhours:
        description: Optional (default is 0). Number of hours for the transition to last. If the total time of the transition is above 1:49:13, it will be set to that.
        required: false
        example: 0
        selector:
            number:
                min: 0
                max: 2
                mode: box
                step: 1
    transitionmins:
        description: Optional (default is 0). Number of minutes for the transition to last. If the total time of the transition is above 1:49:13, it will be set to that.
        required: false
        example: 0
        selector:
            number:
                min: 0
                max: 60
                mode: box
                step: 1
    transitionsecs:
        description: Optional (default is 0). Number of seconds for the transition to last. If the total time of the transition is above 1:49:13, it will be set to that.
        required: false
        example: 0
        selector:
            number:
                min: 0
                max: 60
                mode: box
                step: 1
    transitionms:
        description: Optional (default is 400). Number of milliseconds for the transition to last.
        required: false
        example: 400
        selector:
            number:
                min: 0
                max: 1000
                mode: box
                step: 100
"""
    friendly_name=None
    if(group_id != None):
        friendly_name=state.getattr(group_id)["friendly_name"]
    transition = int(round(((transitionhours*60*60)+(transitionmins*60)+(transitionsecs)+(transitionms/1000))*10,0))

    try:
        async with aiohttp.ClientSession(timeout=HUE_TIMEOUT) as session:
            scene = await hue_request(session, "GET", "scenes/" + scene_id)
            error = hue_error(scene)
            if error:
                log.warning(f"No scene found with ID {scene_id}: {error}")
                return

            hue_group_id = "0"
            hue_group_name = "all lights"
            if(friendly_name != None):
                groups = await hue_request(session, "GET", "groups")
                error = hue_error(groups)
                if error:
                    log.error(f"Hue bridge refused group list, scene {scene_id} (group {group_id}) not triggered: {error}")
                    return
                matches = [gid for gid in groups if groups[gid].get("name") == friendly_name]
                if len(matches) > 1:
                    _LOGGER.warning("Found multiple matches with name: " + friendly_name + ", check bridge for e.g. zones with duplicate names")
                if matches:
                    hue_group_id = matches[-1]
                    hue_group_name = friendly_name

            if not no_logging:
                _LOGGER.debug("Triggering scene. Group: " + hue_group_name + ", Scene: " + str(scene.get("name")) + ", Transition time: " + str(datetime.timedelta(seconds=round(transition/10,1))) + " (submitted as: " + str(transition) + ")")
            result = await hue_request(session, "PUT", "groups/" + hue_group_id + "/action", {"scene": scene_id, "transitiontime": transition})
            error = hue_error(result)
            if error:
                log.error(f"Hue bridge rejected scene {scene_id} (group {group_id}): {error}")
    except (aiohttp.ClientError, TimeoutError) as err:
        log.error(f"Hue bridge unreachable, scene {scene_id} (group {group_id}) not triggered: {type(err).__name__}: {err}")

@service
def toggle_room(room_entity):
    """yaml
name: Toggle room selector state
description: Toggle a room selector state between on/off
fields:
    room_entity:
        description: Name of the room toogle
        required: true
        example: huescenes.vanliglys
        selector:
            entity:
                domain: roomtoggles
"""
    current_state = state.get(room_entity)
    if(current_state == "on"):
        state.set(room_entity, value = "off")
        state.setattr(room_entity+".is_on", False)
    else:
        state.set(room_entity, value = "on")
        state.setattr(room_entity+".is_on", True)

@service
async def turn_on_scene_for_active_rooms(scene_entity):
    """yaml
name: Turn on scene for active rooms
description: Turn on a Hue scene based on the scene name for active rooms (as defined in my input_booleans)
fields:
    scene_entity:
        description: Name of the scene to trigger
        required: true
        example: huescenes.vanliglys
        selector:
            entity:
                domain: huescenes
"""
    scene_name = state.getattr(scene_entity)["scene_name"]
    group_names = []
    for entity_id in state.names(domain="roomtoggles"):
        if(state.get(entity_id) == "on"):
            for group in state.getattr(entity_id)["rooms"]:
                group_names.append(state.getattr(group)["friendly_name"])
    if not group_names:
        return

    try:
        async with aiohttp.ClientSession(timeout=HUE_TIMEOUT) as session:
            groups = await hue_request(session, "GET", "groups")
            scenes = await hue_request(session, "GET", "scenes")
            error = hue_error(groups) or hue_error(scenes)
            if error:
                log.error(f"Hue bridge refused group or scene list, scene \"{scene_name}\" not triggered: {error}")
                return
            for group_name in group_names:
                group_ids = [gid for gid in groups if groups[gid].get("name") == group_name]
                if not group_ids:
                    log.warning(f"No Hue group named \"{group_name}\", scene \"{scene_name}\" not triggered there")
                    continue
                gid = group_ids[-1]
                group_lights = sorted(groups[gid].get("lights", []))
                # Scene names repeat across rooms, so match the scene to this group by group id or by its exact set of lights.
                scene_ids = [sid for sid in scenes if scenes[sid].get("name") == scene_name and (scenes[sid].get("group") == gid or sorted(scenes[sid].get("lights", [])) == group_lights)]
                if not scene_ids:
                    log.warning(f"No scene named \"{scene_name}\" for Hue group \"{group_name}\"")
                    continue
                result = await hue_request(session, "PUT", "groups/" + gid + "/action", {"scene": scene_ids[0]})
                error = hue_error(result)
                if error:
                    log.error(f"Hue bridge rejected scene \"{scene_name}\" (group \"{group_name}\"): {error}")
                    continue
                for entity in state.names(domain="huescenes"):
                    state.set(entity, value = "off")
                state.set(scene_entity,value = "on")
    except (aiohttp.ClientError, TimeoutError) as err:
        log.error(f"Hue bridge unreachable, scene \"{scene_name}\" not triggered: {type(err).__name__}: {err}")

async def hue_ssl_context():
    """Returns an SSL context trusting only the Hue root CAs, built off the event loop on first use."""
    global _hue_ssl_context
    if _hue_ssl_context is None:
        _hue_ssl_context = task.executor(ssl.create_default_context, cadata=HUE_ROOT_CAS)
    return _hue_ssl_context

async def hue_request(session, method, path, payload=None):
    """Calls the Hue v1 REST API over HTTPS; returns the parsed JSON, or a Hue-style error list on a non-200 status."""
    url = "https://" + pyscript.config["hue_ip"] + "/api/" + pyscript.config["hue_user"] + "/" + path
    ssl_context = await hue_ssl_context()
    # The bridge certificate is issued to the bridge id, not the IP, so the TLS hostname check uses the id.
    async with session.request(method, url, json=payload, ssl=ssl_context, server_hostname=pyscript.config["hue_bridge_id"]) as response:
        if response.status != 200:
            return [{"error": {"description": f"HTTP {response.status}"}}]
        return await response.json()

def hue_error(data):
    """Returns the first error description in a Hue v1 response, or None."""
    if isinstance(data, list):
        for item in data:
            if isinstance(item, dict) and "error" in item:
                return item["error"].get("description", "unknown error")
    return None
