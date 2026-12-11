import argparse
import multiprocessing
import socket
import threading

import uvicorn

from backend.service import app


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--control-port", type=int, required=True)
    args = parser.parse_args()
    server = uvicorn.Server(uvicorn.Config(
        app, host=args.host, port=args.port, ws="websockets-sansio",
        ws_per_message_deflate=False,
    ))
    control = socket.create_connection(("127.0.0.1", args.control_port), timeout=10)
    control.settimeout(None)

    def wait_for_parent():
        try:
            while control.recv(1):
                pass
        finally:
            control.close()
            server.should_exit = True

    threading.Thread(target=wait_for_parent, daemon=True).start()
    server.run()


if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
