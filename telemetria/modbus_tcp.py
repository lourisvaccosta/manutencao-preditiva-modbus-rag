"""Cliente e servidor Modbus TCP mínimos (função 03, Read Holding Registers), só com a stdlib.
Compatível com CLPs/gateways reais. Em produção, pode-se trocar por pymodbus sem mudar o resto."""
import socket
import socketserver
import struct


def _recv(sock, n):
    buf = b""
    while len(buf) < n:
        parte = sock.recv(n - len(buf))
        if not parte:
            raise ConnectionError("conexão encerrada")
        buf += parte
    return buf


class ModbusClient:
    def __init__(self, host, porta=502, unit=1, timeout=3.0):
        self.host, self.porta, self.unit, self.timeout = host, porta, unit, timeout
        self.tid, self.sock = 0, None

    def conectar(self):
        self.sock = socket.create_connection((self.host, self.porta), self.timeout)
        self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

    def fechar(self):
        if self.sock:
            self.sock.close(); self.sock = None

    def ler_holding(self, endereco, quantidade):
        self.tid = (self.tid + 1) & 0xFFFF
        pdu = struct.pack(">BHH", 0x03, endereco, quantidade)
        self.sock.sendall(struct.pack(">HHHB", self.tid, 0, len(pdu) + 1, self.unit) + pdu)
        tid, pid, tam, unit = struct.unpack(">HHHB", _recv(self.sock, 7))
        corpo = _recv(self.sock, tam - 1)
        if tid != self.tid:
            raise IOError("transaction id inesperado")
        if corpo[0] & 0x80:
            raise IOError(f"exceção Modbus código {corpo[1]}")
        n = corpo[1]
        return list(struct.unpack(f">{n // 2}H", corpo[2:2 + n]))


class _Handler(socketserver.BaseRequestHandler):
    def handle(self):
        regs, gancho = self.server.regs, self.server.gancho
        try:
            while True:
                tid, pid, tam, unit = struct.unpack(">HHHB", _recv(self.request, 7))
                pdu = _recv(self.request, tam - 1)
                fc = pdu[0]
                if fc != 0x03:
                    resp = bytes([fc | 0x80, 0x01])                    # função ilegal
                else:
                    end, qtd = struct.unpack(">HH", pdu[1:5])
                    if qtd < 1 or qtd > 125 or end + qtd > len(regs):
                        resp = bytes([fc | 0x80, 0x02])                # endereço ilegal
                    else:
                        if gancho: gancho(end)
                        dados = struct.pack(f">{qtd}H", *regs[end:end + qtd])
                        resp = bytes([0x03, len(dados)]) + dados
                self.request.sendall(struct.pack(">HHHB", tid, 0, len(resp) + 1, unit) + resp)
        except (ConnectionError, OSError):
            pass


class ModbusServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, porta, regs, gancho=None):
        super().__init__(("0.0.0.0", porta), _Handler)
        self.regs, self.gancho = regs, gancho
