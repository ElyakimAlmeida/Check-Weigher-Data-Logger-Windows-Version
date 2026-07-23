import time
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


def decode(rr, label):
    if rr is None:
        return f"{label}=None"
    if getattr(rr, "isError", lambda: False)():
        return f"{label}=err:{rr}"
    regs = list(getattr(rr, "registers", []) or [])
    if len(regs) < 2:
        return f"{label}=short:{regs}"
    val = regs[0] + (regs[1] << 16)
    return f"{label}={val}"


def main():
    print("Connecting...")
    while True:
        try:
            client = ModbusTcpClient(CFG["ip"], port=CFG["port"], timeout=5)
            client.connect()
            rr = client.read_input_registers(address=CFG["REG_TOTAL"], count=2, device_id=CFG["device_id"])
            if rr is not None and not getattr(rr, "isError", lambda: False)() and len(getattr(rr, "registers", []) or []) >= 2:
                print(f"Connected to {CFG['ip']}:{CFG['port']}")
                break
        except Exception as exc:
            print(f"Connect failed: {exc}")
        try:
            client.close()
        except Exception:
            pass
        time.sleep(1)
    try:
        while True:
            rr_total = client.read_input_registers(address=CFG["REG_TOTAL"], count=2, device_id=CFG["device_id"])
            rr_over = client.read_input_registers(address=CFG["REG_OVER"], count=2, device_id=CFG["device_id"])
            rr_under = client.read_input_registers(address=CFG["REG_UNDER"], count=2, device_id=CFG["device_id"])
            rr_weight = client.read_input_registers(address=CFG["REG_WEIGHT"], count=2, device_id=CFG["device_id"])

            print(f"RAW| {decode(rr_total, 'TOTAL')} {decode(rr_over, 'OVER')} {decode(rr_under, 'UNDER')} {decode(rr_weight, 'WEIGHT')}")
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        try:
            client.close()
        except Exception:
            pass


if __name__ == "__main__":
    main()
