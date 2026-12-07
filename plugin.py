import asyncio
import logging
import locale
import threading
import time
import zmq
import zmq.asyncio
import tempfile
import argparse
import sys
import textwrap

from utils import str_utils

__author__ = "tigge"

plugin_argparser = argparse.ArgumentParser(description="Start a platinumshrimp plugin")
plugin_argparser.add_argument(
    "--socket_path",
    type=str,
    default=tempfile.gettempdir(),
    help="The path to the location where platinumshrimp stores the IPC socket",
    dest="socket_path",
)


class Plugin:
    """
    Base class for plugins. This class runs in its own separate process,
    spawned by the main bot process.
    """

    HEARTBEAT_INTERVAL_SECONDS = 1
    HEARTBEAT_TIMEOUT_SECONDS = 30

    def __init__(self, name):

        locale.setlocale(locale.LC_ALL, "")
        logging.basicConfig(
            filename=name + ".log",
            level=logging.DEBUG,
            format="%(asctime)s - %(levelname)s - %(message)s",
        )

        self._context = zmq.asyncio.Context.instance()

        args, _ = plugin_argparser.parse_known_args()
        self.socket_base_path = args.socket_path

        self._socket_bot = self._context.socket(zmq.PAIR)
        self._socket_bot.connect("ipc://" + self.socket_base_path + "/ipc_plugin_" + name)

        self._socket_workers = self._context.socket(zmq.PULL)
        self._socket_workers.bind(
            "ipc://" + self.socket_base_path + "/ipc_plugin_" + name + "_workers"
        )

        self._poller = zmq.asyncio.Poller()
        self._poller.register(self._socket_bot, zmq.POLLIN)
        self._poller.register(self._socket_workers, zmq.POLLIN)

        self.name = name
        self.last_bot_heartbeat = time.monotonic()
        self.heartbeat_timeout_seconds = self.HEARTBEAT_TIMEOUT_SECONDS

        self.main_thread_ident = threading.current_thread().ident
        logging.info(f"Plugin.init {self.main_thread_ident}, ipc://ipc_plugin_{name}")
        self.threading_data = threading.local()
        self.threading_data.call_socket = self._socket_bot

    def close(self):
        """Close ZMQ sockets and context."""
        if hasattr(self, "_socket_bot"):
            self._socket_bot.close()
        if hasattr(self, "_socket_workers"):
            self._socket_workers.close()
        # We don't term the shared context here as it's a singleton

    def __del__(self):
        self.close()

    def _recieve(self, data):
        func_name = data["function"]
        if func_name == "_heartbeat":
            self.last_bot_heartbeat = time.monotonic()
            if data["params"]:
                self.heartbeat_timeout_seconds = data["params"][0]
            return

        if func_name.startswith("on_") or func_name in ["started", "update", "shutdown"]:
            try:
                func = getattr(self, func_name)
            except AttributeError as e:
                pass  # Not all plugins implements all functions, therefore silencing if not found.
            else:
                func(*data["params"])

        else:
            logging.warning("Unsupported call to plugin function with name " + func_name)

    def shutdown(self):
        logging.info("Plugin.shutdown")
        asyncio.get_event_loop().stop()

    def _call(self, function, *args):
        logging.info("Plugin.call %s", self.threading_data.__dict__)
        socket = self.threading_data.call_socket
        socket.send_json({"function": function, "params": args})

    async def _heartbeat_loop(self):
        while True:
            if time.monotonic() - self.last_bot_heartbeat > self.heartbeat_timeout_seconds:
                logging.error("Plugin %s lost contact with bot; exiting", self.name)
                self.shutdown()
                return

            self._call("_heartbeat")
            await asyncio.sleep(self.HEARTBEAT_INTERVAL_SECONDS)

    def _thread(self, function, *args, **kwargs):
        logging.info("Plugin._thread %r", function)

        def starter():
            context = zmq.Context.instance()
            sock = context.socket(zmq.PUSH)
            sock.connect("ipc://" + self.socket_base_path + "/ipc_plugin_" + self.name + "_workers")
            self.threading_data.call_socket = sock

            try:
                function(*args, **kwargs)
            finally:
                sock.close()

        thread = threading.Thread(target=starter)
        thread.start()

    async def _run(self):
        while True:
            socks = dict(await self._poller.poll())

            if self._socket_bot in socks:
                self._recieve(await self._socket_bot.recv_json())

            if self._socket_workers in socks:
                self._socket_bot.send(await self._socket_workers.recv())

    @classmethod
    def run(cls):

        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

        instance = cls()
        logging.info("Plugin.run %s, %s", cls, instance)

        loop.create_task(instance._run())
        loop.create_task(instance._heartbeat_loop())
        try:
            loop.run_forever()
        except:
            logging.exception("Plugin.run aborted")
        finally:
            tasks = asyncio.all_tasks(loop)
            for task in tasks:
                task.cancel()
            loop.run_until_complete(asyncio.gather(*tasks, return_exceptions=True))
            instance.close()

        loop.close()
        sys.exit(1)

    def __getattr__(self, name):
        # List covers available commands to be sent to the IRC server
        if name in [
            "action",
            "admin",
            "cap",
            "ctcp",
            "ctcp_reply",
            "globops",
            "info",
            "invite",
            "ison",
            "join",
            "kick",
            "links",
            "list",
            "lusers",
            "mode",
            "motd",
            "names",
            "nick",
            "notice",
            "oper",
            "part",
            "pass_",
            "ping",
            "pong",
            "privmsg",
            "quit",
            "squit",
            "stats",
            "time",
            "topic",
            "trace",
            "user",
            "userhost",
            "users",
            "version",
            "wallops",
            "who",
            "whois",
            "whowas",
            "_save_settings",
        ]:

            def call(*args, **kwarg):
                self._call(name, *args)

            return call
        else:
            raise AttributeError("Unsupported internal function call to function: " + name)

    def safe_privmsg(self, server, target, message):
        if threading.current_thread().ident == self.main_thread_ident:
            logging.info("Plugin.safe_privmsg on main thread, pushing to new thread")
            self._thread(self.safe_privmsg, server, target, message)
            return
        # Even though the standard should be "up to 512" characters, various clients and servers
        # impose a much stricter limit.  Let's use 400 as a "safe" upper bound.
        max_length = 400 - len(f"PRIVMSG {target} ")
        for unescaped_line in str_utils.unescape_entities(message).splitlines():
            wrapped = textwrap.wrap(unescaped_line, width=max_length, fix_sentence_endings=True)
            for safe_line in wrapped:
                try:
                    self.privmsg(server, target, safe_line)
                except Exception as e:
                    logging.warning(f"Unable to send message {message} to {target} on {server}")
