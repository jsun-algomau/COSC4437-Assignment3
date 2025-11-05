
import socket, threading, sys, time, json, queue, random, select
import tkinter as tk
from tkinter import ttk

HOST = sys.argv[1] if len(sys.argv) > 1 else "127.0.0.1"
PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 12345
USERNAME = sys.argv[3] if len(sys.argv) > 3 else "User" + str(random.randint(1000,9999))

DRIFT_PER_SEC = 0.0  # simulate local clock drift if needed

class Clock:
    def __init__(self, drift_rate=0.0):
        self.base_real = time.time()
        self.base_local = self.base_real
        self.drift = drift_rate
        self.offset = 0.0
    def now(self):
        elapsed = time.time() - self.base_real
        local = self.base_local + elapsed * (1.0 + self.drift)
        return local + self.offset
    def apply_sync(self, server_time, rtt_sec):
        estimate = server_time + rtt_sec / 2.0
        self.offset += (estimate - self.now())

class ClientApp:
    def __init__(self, host, port, username):
        self.host, self.port, self.username = host, port, username
        self.sock = None
        self.recv_queue = queue.Queue()
        self.clock = Clock(drift_rate=DRIFT_PER_SEC)
        self.running = True

        self.root = tk.Tk()
        self.root.title(f"WhatsApp-like Chat - {self.username}")
        self.build_ui()

        self.net_thread = threading.Thread(target=self.net_loop, daemon=True)
        self.net_thread.start()

        self.root.after(200, self.flush_recv_queue)
        self.root.after(500, self.update_clocks)

        self.sync_thread = threading.Thread(target=self.sync_loop, daemon=True)
        self.sync_thread.start()

    def build_ui(self):
        main = ttk.Frame(self.root, padding=10)
        main.pack(fill="both", expand=True)

        self.chat = tk.Text(main, height=18, state="disabled", wrap="word")
        self.chat.grid(row=0, column=0, columnspan=3, sticky="nsew")
        scrollbar = ttk.Scrollbar(main, command=self.chat.yview)
        scrollbar.grid(row=0, column=3, sticky="ns")
        self.chat["yscrollcommand"] = scrollbar.set

        self.entry = ttk.Entry(main)
        self.entry.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(6,0))
        self.entry.bind("<Return>", lambda e: self.send_message())

        send_btn = ttk.Button(main, text="Send", command=self.send_message)
        send_btn.grid(row=1, column=2, sticky="e", padx=(6,0), pady=(6,0))

        self.local_lbl = ttk.Label(main, text="Local: --:--:--")
        self.local_lbl.grid(row=2, column=0, sticky="w", pady=(8,0))
        self.synced_lbl = ttk.Label(main, text="Synced: --:--:--")
        self.synced_lbl.grid(row=2, column=1, sticky="w", pady=(8,0))
        self.status_lbl = ttk.Label(main, text="Status: Connecting...")
        self.status_lbl.grid(row=2, column=2, sticky="e", pady=(8,0))

        main.rowconfigure(0, weight=1)
        for c in range(3):
            main.columnconfigure(c, weight=1)

    def safe_append(self, text):
        self.chat.configure(state="normal")
        self.chat.insert("end", text + "\n")
        self.chat.see("end")
        self.chat.configure(state="disabled")

    def net_loop(self):
        try:
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.sock.connect((self.host, self.port))
            self.sock.settimeout(1.0)
            self.status("Connected")
            buf = ""
            while self.running:
                try:
                    chunk = self.sock.recv(4096)
                    if not chunk:
                        break
                    buf += chunk.decode("utf-8", errors="ignore")
                    while "\n" in buf:
                        line, buf = buf.split("\n", 1)
                        if not line.strip(): 
                            continue
                        try:
                            obj = json.loads(line)
                            self.recv_queue.put(obj)
                        except json.JSONDecodeError:
                            pass
                except socket.timeout:
                    continue
        except Exception as e:
            self.status(f"Disconnected: {e}")
        finally:
            self.running = False
            try:
                if self.sock:
                    self.sock.close()
            except:
                pass

    def flush_recv_queue(self):
        try:
            while True:
                obj = self.recv_queue.get_nowait()
                t = obj.get("type")
                if t == "chat":
                    from_user = obj.get("from", "unknown")
                    text = obj.get("text", "")
                    client_ts = obj.get("client_ts", 0.0)
                    server_rcv_ts = obj.get("server_rcv_ts", 0.0)
                    client_str = time.strftime("%H:%M:%S", time.localtime(client_ts)) if client_ts else "--:--:--"
                    srv_str = time.strftime("%H:%M:%S", time.localtime(server_rcv_ts)) if server_rcv_ts else "--:--:--"
                    self.safe_append(f"[client {client_str} | server {srv_str}] {from_user}: {text}")
                elif t == "system":
                    self.safe_append(f"* {obj.get('text','(system)')}")
        except queue.Empty:
            pass
        if self.running:
            self.root.after(150, self.flush_recv_queue)

    def status(self, text):
        self.status_lbl.config(text=f"Status: {text}")

    def send_json(self, obj):
        try:
            data = (json.dumps(obj) + "\n").encode("utf-8")
            self.sock.sendall(data)
        except Exception as e:
            self.status(f"Send failed: {e}")

    def send_message(self):
        msg = self.entry.get().strip()
        if not msg:
            return
        self.entry.delete(0, "end")
        payload = {
            "type": "chat",
            "from": self.username,
            "text": msg,
            "client_ts": self.clock.now(),
        }
        self.send_json(payload)

    def update_clocks(self):
        local_time = time.strftime("%H:%M:%S", time.localtime(self.clock.now()))
        synced_time = time.strftime("%H:%M:%S", time.localtime(self.clock.now()))
        self.local_lbl.config(text=f"Local:  {local_time}")
        self.synced_lbl.config(text=f"Synced: {synced_time}")
        if self.running:
            self.root.after(500, self.update_clocks)

    def sync_loop(self):
        while self.running:
            time.sleep(5.0)
            try:
                t0 = time.time()
                self.send_json({"type": "sync"})
                server_time = None
                deadline = time.time() + 2.0
                partial_buf = ""
                while time.time() < deadline:
                    rlist, _, _ = select.select([self.sock], [], [], 0.05)
                    if not rlist:
                        continue
                    try:
                        chunk = self.sock.recv(4096)
                        if not chunk:
                            break
                        partial_buf += chunk.decode("utf-8", errors="ignore")
                        while "\n" in partial_buf:
                            line, partial_buf = partial_buf.split("\n", 1)
                            if not line.strip():
                                continue
                            try:
                                obj = json.loads(line)
                            except json.JSONDecodeError:
                                continue
                            if obj.get("type") == "sync_reply":
                                server_time = obj.get("server_time")
                            else:
                                self.recv_queue.put(obj)
                        if server_time is not None:
                            break
                    except BlockingIOError:
                        pass
                if server_time is not None:
                    t1 = time.time()
                    rtt = t1 - t0
                    self.clock.apply_sync(server_time, rtt)
                    self.status(f"Synced (RTT={rtt*1000:.1f} ms)")
                else:
                    self.status("Sync timeout")
            except Exception as e:
                self.status(f"Sync error: {e}")

    def run(self):
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.mainloop()

    def on_close(self):
        self.running = False
        try:
            if self.sock:
                self.sock.close()
        except:
            pass
        self.root.destroy()

if __name__ == "__main__":
    app = ClientApp(HOST, PORT, USERNAME)
    app.run()

