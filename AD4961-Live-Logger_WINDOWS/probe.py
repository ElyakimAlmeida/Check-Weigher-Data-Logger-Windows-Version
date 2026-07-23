import time, traceback
from pymodbus.client import ModbusTcpClient

CFG = {
    "ip": "192.168.0.1",
    "port": 502,
    "device_id": 1,
    "REG_TOTAL": 44,
    "REG_OVER": 90,
    "REG_UNDER": 92,
    "REG_WEIGHT": 128,
}

while True:
    try:
        client = ModbusTcpClient(CFG["ip"], port=CFG["port"], timeout=5)
        client.connect()
        print("connected=", client.is_socket_open())
        for name in ["REG_TOTAL", "REG_OVER", "REG_UNDER", "REG_WEIGHT"]:
            try:
                rr = client.read_input_registers(address=CFG[name], count=2, device_id=CFG["device_id"])
                print(name, "->", type(rr).__name__, "isError=", getattr(rr, "isError", lambda: False)(), "registers=", getattr(rr, "registers", None))
            except Exception as exc:
                print(name, "ERR", repr(exc))
        client.close()
        break
    except Exception as exc:
        traceback.print_exc()
        time.sleep(1)
