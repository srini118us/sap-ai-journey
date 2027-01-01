"""Ask the running server a question, the way another program would:

    python client.py "What changed on order 3842?"

It sends one A2A message and prints the answer. Start server.py first.
"""
import argparse
import json
import sys
import uuid
from urllib.error import URLError
from urllib.request import ProxyHandler, Request, build_opener


def ask(question, port=5000):
    message = {"kind": "message", "messageId": str(uuid.uuid4()), "role": "user",
               "parts": [{"kind": "text", "text": question}]}
    body = {"jsonrpc": "2.0", "id": "1", "method": "message/send", "params": {"message": message}}
    request = Request(f"http://127.0.0.1:{port}/", json.dumps(body).encode(), {"Content-Type": "application/json"})
    # The empty ProxyHandler keeps a company proxy out of a call to this computer.
    with build_opener(ProxyHandler({})).open(request, timeout=30) as response:
        reply = json.load(response)
    if "error" in reply:
        raise ValueError(reply["error"]["message"])
    return "".join(part["text"] for part in reply["result"]["parts"])


def main():
    parser = argparse.ArgumentParser(description="Ask the advisor's A2A server one question.")
    parser.add_argument("question")
    parser.add_argument("--port", type=int, default=5000)
    options = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        print(ask(options.question, options.port))
    except (URLError, TimeoutError):
        sys.exit(f"No answer on port {options.port}. Is server.py running in another window?")
    except ValueError as error:
        sys.exit(f"The server could not answer: {error}")


if __name__ == "__main__":
    main()
