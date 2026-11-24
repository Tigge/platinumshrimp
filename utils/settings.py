import json
import logging
import math
from os import path

DEFAULT_SETTINGS_FILE = "settings.json"
DEFAULT_PLUGIN_WATCHDOG = {"timeout_seconds": 30, "max_restarts": 3}
DEFAULT_RECONNECT = {"max_retries": None}
DEFAULT_OUTGOING_RATE_LIMIT = {"messages_per_second": 1, "burst": 4, "queue_size": 100}
DEFAULT_SETTINGS = {
    "nickname": "platinumshrimp",
    "realname": "Platinumshrimp",
    "username": "banned",
    "servers": {"chalmersit": {"host": "irc.chalmers.it", "port": 9999, "ssl": True}},
    "plugins": {"titlegiver": {}, "autojoiner": {"chalmersit": ["#platinumshrimp"]}},
    "plugin_watchdog": DEFAULT_PLUGIN_WATCHDOG.copy(),
    "reconnect": DEFAULT_RECONNECT.copy(),
    "outgoing_rate_limit": DEFAULT_OUTGOING_RATE_LIMIT.copy(),
}


def validate_settings(settings):
    if not settings:
        logging.error("No settings at all?")
        return False
    identity_fields = ("nickname", "realname", "username")
    for identity in identity_fields:
        if identity in settings and (
            not isinstance(settings[identity], str) or not settings[identity]
        ):
            logging.error("Settings has a misconfigured %s field", identity)
            return False
    if not settings["servers"]:
        logging.error("Settings is missing servers?")
        return False
    for server, server_settings in settings["servers"].items():
        if not server:
            logging.error("Got empty server in server settings")
            return False
        if not isinstance(server, str):
            logging.error("Missing name for server")
            return False
        for identity in identity_fields:
            if identity in server_settings:
                if not isinstance(server_settings[identity], str) or not server_settings[identity]:
                    logging.error("Server %s has a misconfigured %s setting", server, identity)
                    return False
            elif identity not in settings:
                logging.error(
                    "Server %s is missing %s and no global default is set", server, identity
                )
                return False
        if not server_settings["host"] or not isinstance(server_settings["host"], str):
            logging.error("Got misconfigured host setting")
            return False
        if not server_settings["port"] or not isinstance(server_settings["port"], int):
            logging.error("Got misconfigured ip setting")
            return False
    if not settings["plugins"]:
        logging.error("Got no plugin, bot will be useless?")
        return False
    for plugin, plugin_settings in settings["plugins"].items():
        if not plugin:
            logging.error("Settings found empty plugin")
            return False
        if not isinstance(plugin, str):
            logging.error("Settings got plugin with no name")
            return False
    watchdog_settings = settings.get("plugin_watchdog", {})
    if not isinstance(watchdog_settings, dict):
        logging.error("Plugin watchdog settings must be an object")
        return False
    timeout = watchdog_settings.get("timeout_seconds", DEFAULT_PLUGIN_WATCHDOG["timeout_seconds"])
    if (
        isinstance(timeout, bool)
        or not isinstance(timeout, (int, float))
        or (isinstance(timeout, float) and not math.isfinite(timeout))
        or timeout <= 1
    ):
        logging.error("Plugin watchdog timeout_seconds must be a number greater than 1")
        return False
    max_restarts = watchdog_settings.get("max_restarts", DEFAULT_PLUGIN_WATCHDOG["max_restarts"])
    if isinstance(max_restarts, bool) or not isinstance(max_restarts, int) or max_restarts < 0:
        logging.error("Plugin watchdog max_restarts must be a non-negative integer")
        return False
    reconnect_settings = settings.get("reconnect", {})
    if not isinstance(reconnect_settings, dict):
        logging.error("Reconnect settings must be an object")
        return False
    max_retries = reconnect_settings.get("max_retries", DEFAULT_RECONNECT["max_retries"])
    if max_retries is not None and (
        isinstance(max_retries, bool) or not isinstance(max_retries, int) or max_retries < 0
    ):
        logging.error("Reconnect max_retries must be a non-negative integer or null")
        return False
    outgoing_rate_limit = settings.get("outgoing_rate_limit", {})
    if not isinstance(outgoing_rate_limit, dict):
        logging.error("Outgoing rate limit settings must be an object")
        return False
    messages_per_second = outgoing_rate_limit.get(
        "messages_per_second", DEFAULT_OUTGOING_RATE_LIMIT["messages_per_second"]
    )
    if (
        isinstance(messages_per_second, bool)
        or not isinstance(messages_per_second, (int, float))
        or (isinstance(messages_per_second, float) and not math.isfinite(messages_per_second))
        or messages_per_second <= 0
    ):
        logging.error("Outgoing messages_per_second must be a finite number greater than 0")
        return False
    burst = outgoing_rate_limit.get("burst", DEFAULT_OUTGOING_RATE_LIMIT["burst"])
    if isinstance(burst, bool) or not isinstance(burst, int) or burst < 1:
        logging.error("Outgoing burst must be a positive integer")
        return False
    queue_size = outgoing_rate_limit.get("queue_size", DEFAULT_OUTGOING_RATE_LIMIT["queue_size"])
    if isinstance(queue_size, bool) or not isinstance(queue_size, int) or queue_size < 1:
        logging.error("Outgoing queue_size must be a positive integer")
        return False
    return True


def create_default_settings(settings_file):
    with open(settings_file, "w") as file:
        file.write(json.dumps(DEFAULT_SETTINGS, indent=2))


def load_settings(settings_file=DEFAULT_SETTINGS_FILE):
    if not path.isfile(settings_file):
        create_default_settings(settings_file)

    with open(settings_file, "r") as file:
        return json.load(file)


def save_settings(data, settings_file=DEFAULT_SETTINGS_FILE):
    with open(settings_file, "w") as file:
        return json.dump(data, file, indent=2)
