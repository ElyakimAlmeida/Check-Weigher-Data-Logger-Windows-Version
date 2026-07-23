import socket
import struct
HOST='192.168.0.1'
PORT=502
UNIT_ID=1
MBAP=bytes([0,0,0,0,0,6,UNIT_ID])
PDU=bytes([0x04,(44>>8)&0xFF,44&0xFF,0,2])
packet=MBAP+PDU
sock=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
sock.settimeout(3)
sock.connect((HOST,PORT))
print('connected')
sock.sendall(packet)
print('sent',packet.hex())
try:
    data=sock.recv(1024)
    print('received',data.hex() if data else 'None','len=',len(data or b''))
except socket.timeout:
    print('timeout')
except Exception as exc:
    print('ERR',repr(exc))
finally:
    sock.close()
