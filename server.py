
import socket, threading, sys, time, json

HOST = sys.argv[1] if len(sys.argv) > 1 else "127.0.0.1"
PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 12345

clients = set()
clients_lock = threading.Lock()

def send_json(sock, obj):
    data = (json.dumps(obj) + "\n").encode("utf-8")
    sock.sendall(data)

def broadcast(obj, exclude=None):
    
    dead = []
    with clients_lock:
        for c in list(clients):
            if exclude is not None and c is exclude:
                continue
            try:
                send_json(c, obj)
            except Exception:
                dead.append(c)
        for d in dead:
            try:
                d.close()
            except:
                pass
            clients.discard(d)

def handle_client(conn, addr):
    conn.settimeout(1.0)
    buf = ""
    try:
        # Announce join
        broadcast({"type": "system", "text": f"{addr} joined."}, exclude=None)
        while True:
            try:
                chunk = conn.recv(4096)
                if not chunk:
                    break
                buf += chunk.decode("utf-8", errors="ignore")
                while "\n" in buf:
                    line, buf = buf.split("\n", 1)
                    if not line.strip():
                        continue
                    try:
                        msg = json.loads(line)
                    except json.JSONDecodeError:
                        continue

                    mtype = msg.get("type")
                    if mtype == "chat":
                        
                        payload = {
                            "type": "chat",
                            "from": msg.get("from", str(addr)),
                            "text": msg.get("text", ""),
                            "client_ts": msg.get("client_ts", 0.0),
                            "server_rcv_ts": time.time(),
                        }
                        broadcast(payload, exclude=None)
                    elif mtype == "sync":
                        
                        send_json(conn, {"type": "sync_reply", "server_time": time.time()})
                    else:
                        
                        pass
            except socket.timeout:
                continue
    finally:
        with clients_lock:
            clients.discard(conn)
        try:
            conn.close()
        except:
            pass
        broadcast({"type": "system", "text": f"{addr} left."}, exclude=None)

def accept_loop():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind((HOST, PORT))
        s.listen()
        print(f"[server] listening on {HOST}:{PORT}")
        while True:
            conn, addr = s.accept()
            with clients_lock:
                clients.add(conn)
            t = threading.Thread(target=handle_client, args=(conn, addr), daemon=True)
            t.start()

if __name__ == "__main__":
    try:
        accept_loop()
    except KeyboardInterrupt:
        print("\n[server] shutting down")
