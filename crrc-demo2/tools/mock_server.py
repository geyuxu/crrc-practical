"""Start the P-101 classroom HTTP monitor and local SMTP inbox."""

import argparse
from contextlib import contextmanager
from datetime import datetime
from errno import EADDRINUSE
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from socketserver import StreamRequestHandler, ThreadingTCPServer
import sys
from threading import Thread
from time import sleep
from urllib.parse import parse_qs, urlsplit


HOST = "127.0.0.1"
ASSET = "P-101"
RECIPIENT = "inspection@lab.invalid"
HTTP_PORT = 8766
SMTP_PORT = 8026


def monitor_snapshot(profile):
    early = profile == "1130"
    cutoff = "11:30" if early else "12:05"
    metrics = (
        ("vibration", 4.0 if early else 4.8, "mm/s"),
        ("temperature", 69, "degC"),
        ("voltage", 389, "V"),
        ("load", 74, "%"),
        ("pressure", 0.31, "MPa"),
        ("speed", 1478, "rpm"),
        ("flow", 238, "m3/h"),
        ("current", 116, "A"),
        ("power", 62.4, "kW"),
        ("runtime", 3.5 if early else 4.08, "h"),
        ("run_state", "运行", ""),
        ("alarm_state", "已恢复" if early else "仍激活", ""),
        ("alarm_id", "A01" if early else "A02", ""),
        ("alarm_started", "08:56" if early else "11:56", ""),
    )
    items = [dict(id=f"T{index:02d}", metric=metric, value=value, unit=unit)
             for index, (metric, value, unit) in enumerate(metrics, 1)]
    return dict(site="F01", asset=ASSET, point="B01", as_of=f"2026-10-13 {cutoff}", items=items)


class Monitor(BaseHTTPRequestHandler):
    def do_GET(self):
        request = urlsplit(self.path)
        query = parse_qs(request.query)
        profile = query.get("profile", ["1205"])[0]
        if request.path == "/health":
            status, response = 200, {"status": "ok"}
        elif (request.path == "/api/live" and profile in ("1130", "1205")
              and query.get("asset") == [ASSET]):
            status, response = 200, monitor_snapshot(profile)
        else:
            status, response = 400, {"error": "use /api/live?asset=P-101&profile=1130 or 1205"}
        body = json.dumps(response, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        if self.server.log_requests:
            super().log_message(format, *args)


class MonitorServer(ThreadingHTTPServer):
    allow_reuse_address = sys.platform != "win32"


class ClassroomSMTP(StreamRequestHandler):
    def reply(self, text):
        self.wfile.write((text + "\r\n").encode("ascii"))

    def handle(self):
        self.connection.settimeout(10)
        self.reply("220 classroom.local SMTP capture")
        recipient = False
        while line := self.rfile.readline(65536):
            command = line.decode("ascii", errors="replace").strip()
            verb = command.split(" ", 1)[0].upper()
            if verb in {"EHLO", "HELO", "MAIL", "RSET"}:
                recipient = False
                self.reply("250 classroom.local")
            elif verb == "RCPT":
                recipient = command.lower().endswith(f"<{RECIPIENT}>")
                self.reply("250 accepted" if recipient else "550 classroom recipient only")
            elif verb == "DATA" and recipient:
                self.reply("354 end with dot")
                content = bytearray()
                while piece := self.rfile.readline(65536):
                    if piece == b".\r\n":
                        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
                        capture = self.server.folder / f"巡检报告-{stamp}.eml"
                        capture.write_bytes(content)
                        self.reply("250 message captured")
                        break
                    content.extend(piece[1:] if piece.startswith(b"..") else piece)
                    if len(content) > 4_000_000:
                        self.reply("552 classroom attachment too large")
                        return
                recipient = False
            elif verb == "QUIT":
                self.reply("221 bye")
                return
            else:
                self.reply("503 sequence not supported")


class SMTPCaptureServer(ThreadingTCPServer):
    allow_reuse_address = sys.platform != "win32"
    daemon_threads = True


@contextmanager
def services(folder, api_port=0, smtp_port=0, *, log_requests=False):
    folder.mkdir(parents=True, exist_ok=True)
    with MonitorServer((HOST, api_port), Monitor) as api:
        api.log_requests = log_requests
        with SMTPCaptureServer((HOST, smtp_port), ClassroomSMTP) as smtp:
            smtp.folder = folder
            threads = [Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
                       for server in (api, smtp)]
            for thread in threads:
                thread.start()
            try:
                yield api.server_port, smtp.server_address[1]
            finally:
                api.shutdown()
                smtp.shutdown()
                for thread in threads:
                    thread.join()


def serve_simulation(out, api_port, smtp_port, *, log_requests=True):
    inbox = (out / "本地收件箱").resolve()
    with services(inbox, api_port, smtp_port, log_requests=log_requests) as (http, smtp):
        base = f"http://{HOST}:{http}"
        print(f"监控检查  {base}/health")
        for profile in ("1130", "1205"):
            print(f"监控快照  {base}/api/live?asset={ASSET}&profile={profile}")
        print(f"模拟 SMTP {HOST}:{smtp}  {RECIPIENT}")
        print(f"收件目录  {inbox}")
        print("服务已启动。按 Ctrl+C 停止。", flush=True)
        try:
            while True:
                sleep(1)
        except KeyboardInterrupt:
            print("\n服务已停止。", flush=True)


def port_number(value):
    port = int(value)
    if not 0 <= port <= 65535:
        raise argparse.ArgumentTypeError("端口范围为 0 至 65535，0 表示自动选择")
    return port


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="启动 P-101 模拟监控 HTTP 和本地 SMTP 收件箱")
    parser.add_argument("--api-port", type=port_number, default=HTTP_PORT, help="HTTP 端口，默认 8766")
    parser.add_argument("--smtp-port", type=port_number, default=SMTP_PORT, help="SMTP 端口，默认 8026")
    parser.add_argument("--out", type=Path, default=Path("输出"), help="输出目录，默认当前目录下的 输出")
    args = parser.parse_args()
    try:
        serve_simulation(args.out, args.api_port, args.smtp_port)
    except OSError as error:
        if error.errno == EADDRINUSE or getattr(error, "winerror", None) == 10048:
            parser.exit(1, f"启动失败，HTTP {args.api_port} 或 SMTP {args.smtp_port} 已被占用。\n"
                           "关闭旧服务，或用 --api-port 和 --smtp-port 指定空闲端口。\n")
        parser.exit(1, f"启动失败：{error}\n")


if __name__ == "__main__":
    main()
